"""The factory floor: mold -> product repo -> gate -> deploy -> switch, for one order.

Construction picture:
  mold     = the design basis signed off with the client (every number has a source)
  repo     = the project file; every change is an issue (the work order) + a bot commit naming it
  gate     = the inspector: hidden checks run on the build; fail -> nothing goes live
  deploy   = build the new bridge deck beside the old one; switch = turn the traffic sign

Every step writes to the ledger (runs/ledger/<run_id>.jsonl): what was done, by whom (which tool
or person), in how long, and the evidence file. RESULTS/CLAIMS numbers are read from it later.
"""

import json
import logging
import os
import re
import shutil
import sys
import tempfile
import time

from harness import live

log = logging.getLogger("factory")
HARNESS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(HARNESS_ROOT, "product_template")
WORKDIR = os.environ.get("SIMHOURS_WORKDIR", os.path.join(HARNESS_ROOT, "runs"))
sys.path.insert(0, os.path.join(HARNESS_ROOT, "checks"))


# ---------------------------------------------------------------- ledger
def ledger(run_id: str, stage: str, **fields) -> None:
    folder = os.path.join(WORKDIR, "ledger")
    os.makedirs(folder, exist_ok=True)
    entry = {"at": time.time(), "run_id": run_id, "stage": stage, **fields}
    log.info("STAGE %s %s", stage, json.dumps(fields, default=str)[:400])
    with open(os.path.join(folder, f"{run_id or 'no-run'}.jsonl"), "a") as f:
        f.write(json.dumps(entry, default=str) + "\n")


# ---------------------------------------------------------------- mold
POLICY_WORDS = {  # mold key -> how the value is said in a conversation answer
    "refund_window_days": lambda v: [f"{v} days", f"{v}-day", f"day {v}"],
    "late_window_days": lambda v: [f"day {v}", f"{v} days"],
    "label_fee_cents": lambda v: [f"${v // 100}", f"{v // 100} dollar"],
    "incomplete_deduction_pct": lambda v: [f"{v}%", f"{v} percent"],
    "approval_limit_cents": lambda v: [f"${v // 100}", f"${v // 100:,}"],
    "handoff_returns_over": lambda v: [f"more than {v}", f"{v} returns"],
    "approval_channel": lambda v: [v],
    "signature": lambda v: [v],
}


def conversation_lines(product_id: str, order_id: str) -> list[dict]:
    path = os.path.join(os.environ.get("CONVERSATIONS_DIR", os.path.join(HARNESS_ROOT, "conversations")), product_id, f"{order_id}.jsonl")
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except OSError:
        return []


def write_mold(product_id: str, order_id: str, out_path: str) -> dict:
    """Start from the template mold; for each value, cite the conversation answer that confirms it.
    A value nobody confirmed keeps its policy-page source and is listed under 'not_confirmed_in_conversation'."""
    with open(os.path.join(TEMPLATE, "refund_desk", "mold.json")) as f:
        mold = json.load(f)
    talk = conversation_lines(product_id, order_id)
    unconfirmed = []
    for key, entry in mold["policy"].items():
        phrases = POLICY_WORDS.get(key, lambda v: [])(entry["value"])
        hit = next(((i, t) for i, t in enumerate(talk, 1)
                    if any(p.lower() in json.dumps(t.get("answer", "")).lower() for p in phrases)), None)
        if hit:
            i, t = hit
            entry["source"] = f"conversations/{product_id}/{order_id}.jsonl line {i} ({t.get('persona_id')})"
        else:
            unconfirmed.append(key)
    mold["not_confirmed_in_conversation"] = unconfirmed
    mold["questions_asked"] = len(talk)
    with open(out_path, "w") as f:
        json.dump(mold, f, indent=2)
    return mold


MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}


def parse_change(text: str) -> dict:
    """Read a change order into mold edits. Plain patterns, no model: every edit is shown in the
    change's issue and must pass the gate. Anything we cannot read is reported, not guessed."""
    t = text.lower().replace(",", "")
    edits, unread = {}, []
    m = re.search(r"(\d+) days for a full refund", t)
    if m:
        edits["holiday_window_days"] = int(m.group(1))
    d = re.search(r"from (\w+) (\d+) to (\w+) (\d+)", t)
    if d and d.group(1) in MONTHS and d.group(3) in MONTHS:
        edits["holiday_from"] = f"{MONTHS[d.group(1)]:02d}-{int(d.group(2)):02d}"
        edits["holiday_to"] = f"{MONTHS[d.group(3)]:02d}-{int(d.group(4)):02d}"
    elif "holiday_window_days" in edits:
        unread.append("which deliveries get the longer window")
    b = re.search(r"(\d+)% bonus", t)
    if b:
        edits["late_credit_bonus_pct"] = int(b.group(1))
    a = re.search(r"approval limit (?:drops|goes|changes|falls|rises)? ?to \$(\d+)", t)
    if a:
        edits["approval_limit_cents"] = int(a.group(1)) * 100
    n = re.search(r"post (?:every|each|all) refunds? (?:in|to) #?([a-z0-9_-]+)", t)
    if n:
        edits["refund_notify_channel"] = n.group(1)
    if not edits:
        unread.append("no known policy change found")
    return {"edits": edits, "unread": unread}


def change_mold(mold_path: str, version: str, edits: dict, order_id: str, text: str) -> dict:
    with open(mold_path) as f:
        mold = json.load(f)
    mold["version"] = version
    for key, value in edits.items():
        mold["policy"][key] = {"value": value, "source": f"change order {order_id}: \"{text[:200]}\"",
                               "default": False}
    with open(mold_path, "w") as f:
        json.dump(mold, f, indent=2)
    return mold


# ---------------------------------------------------------------- product repo
def repo_name(client_name: str, run_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (client_name or "client").lower()).strip("-")
    return f"{slug}-refund-desk-{re.sub(r'[^a-z0-9]', '', run_id.lower())[:8] or 'norun'}"


def releases_text(rows: list[dict]) -> str:
    out = ["# Releases", "", "Every commit below exists in this repo and was made by the harness bot during the named run.", "",
           "| Version | Date (UTC) | Run | Order | Commit | Gate | Note |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['version']} | {r['date']} | {r['run_id']} | {r['order_id']} | {r.get('commit', 'pending')} "
                   f"| {r['gate']} | {r['note']} |")
    return "\n".join(out) + "\n"


class ProductRepo:
    """A working copy of the product repo, written and pushed by the GitHub App bot."""

    def __init__(self, gh, name: str, run_id: str):
        self.gh, self.name, self.run_id = gh, name, run_id
        self.dir = os.path.join(WORKDIR, "product-repos", name)
        self.url = f"https://github.com/{gh.org}/{name}"

    def create(self, description: str) -> None:
        self.gh.create_repo(self.name, description)
        if not os.path.isdir(os.path.join(self.dir, ".git")):
            os.makedirs(self.dir, exist_ok=True)
            self.gh.git(self.dir, "init", "-q", "-b", "main")
        self.who = self.gh.bot_identity()

    def issue(self, title: str, body: str) -> int:
        return self.gh.create_issue(self.name, title, body)

    def commit(self, message: str) -> str:
        """A LOCAL bot commit (no network needed). Every product commit message names its issue
        AND its run (grading rule, Slack 16 Dec)."""
        name, email = self.who
        local_git(self.dir, "add", "-A")
        local_git(self.dir, "-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-q",
                  "--allow-empty", "-m", message)
        return local_git(self.dir, "rev-parse", "HEAD")

    def push(self, tries: int = 3) -> None:
        last = None
        for attempt in range(tries):
            try:
                self.gh.git(self.dir, "push", "-q", f"{self.url}.git", "HEAD:main")
                return
            except Exception as exc:
                last = exc
                time.sleep(2 + attempt * 3)
        raise RuntimeError(f"push failed {tries} times: {last}")

    def commit_and_push(self, message: str) -> str:
        sha = self.commit(message)
        self.push()
        return sha


class SandboxRepo:
    """Final 2 (Sim Hours sandbox): no GitHub App there. The product repo is plain git, pushed to
    SIMHOURS_GIT_REMOTE. Issues are files in issues/ (numbered), committed with the code, so every
    commit can still name its issue and run. The remote URL may hold a password, so it is never logged.
    ASSUMPTION (format not documented): a URL ending in "/" or containing {repo} is a base for one repo
    per product; anything else is ONE repo and the product goes to its main branch."""

    def __init__(self, name: str, run_id: str, remote: str | None = None):
        self.name, self.run_id = name, run_id
        remote = remote or os.environ.get("SIMHOURS_GIT_REMOTE", "")
        if "{repo}" in remote:
            remote = remote.replace("{repo}", name)
        elif remote.endswith("/"):
            remote = f"{remote}{name}.git"
        self.remote = remote
        self.dir = os.path.join(WORKDIR, "product-repos", name)
        self.url = re.sub(r"//[^/@]*@", "//", remote)   # without any user:password part
        self.who = ("delivery-harness-bot", "delivery-harness-bot@users.noreply.simhours")

    def create(self, description: str) -> None:
        os.makedirs(self.dir, exist_ok=True)
        if not os.path.isdir(os.path.join(self.dir, ".git")):
            local_git(self.dir, "init", "-q", "-b", "main")
        with open(os.path.join(self.dir, "DESCRIPTION.md"), "w") as f:
            f.write(f"{description}\n")

    def issue(self, title: str, body: str) -> int:
        folder = os.path.join(self.dir, "issues")
        os.makedirs(folder, exist_ok=True)
        number = len([n for n in os.listdir(folder) if n.endswith(".md")]) + 1
        with open(os.path.join(folder, f"{number:03d}.md"), "w") as f:
            f.write(f"# #{number} {title}\n\nRun `{self.run_id}`.\n\n{body}\n")
        return number

    def commit(self, message: str) -> str:
        name, email = self.who
        local_git(self.dir, "add", "-A")
        local_git(self.dir, "-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-q",
                  "--allow-empty", "-m", message)
        return local_git(self.dir, "rev-parse", "HEAD")

    def push(self, tries: int = 3) -> None:
        last = ""
        for attempt in range(tries):
            try:
                local_git(self.dir, "push", "-q", self.remote, "HEAD:main")
                return
            except Exception as exc:
                last = str(exc).replace(self.remote, self.url)
                time.sleep(2 + attempt * 3)
        raise RuntimeError(f"push failed {tries} times: {last}")

    def commit_and_push(self, message: str) -> str:
        sha = self.commit(message)
        self.push()
        return sha


def make_repo(name: str, run_id: str):
    """Sandbox (SIMHOURS_GIT_REMOTE set) -> plain git; otherwise the GitHub App bot repo."""
    if os.environ.get("SIMHOURS_GIT_REMOTE"):
        return SandboxRepo(name, run_id)
    from harness.github_app import GitHubApp
    return ProductRepo(GitHubApp(), name, run_id)


def local_git(workdir: str, *args: str) -> str:
    import subprocess
    done = subprocess.run(["git", "-C", workdir, *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {args[-1] if args else ''} failed: {done.stderr[:300]}")
    return done.stdout.strip()


def copy_template(target: str) -> None:
    src = os.path.join(TEMPLATE, "refund_desk")
    dst = os.path.join(target, "refund_desk")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))


def gate(product_dir: str, version: str, run_id: str) -> dict:
    from gate import run_gate  # checks/gate.py, in the harness repo only
    out = os.path.join(WORKDIR, "gates", f"{run_id or 'no-run'}-{version}.json")
    verdict = run_gate(product_dir, version, out)
    verdict["file"] = out
    verdict["total"] = verdict["passed"] + verdict["failed"]
    return verdict


def git_safe_copy(product_dir: str) -> str:
    """A clean copy of the product (no .git) for deployment."""
    tmp = tempfile.mkdtemp(prefix="build-")
    shutil.copytree(product_dir, os.path.join(tmp, "p"), ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return os.path.join(tmp, "p")


def deploy_and_switch(product_id: str, version: str, product_dir: str) -> str | None:
    build = git_safe_copy(product_dir)
    live.deploy(product_id, version, build)
    live.load_version(product_id, version)   # warm the new deck before the sign turns
    return live.switch(product_id, version)
