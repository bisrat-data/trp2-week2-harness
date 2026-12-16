"""The harness's own GitHub identity: a GitHub App installed on the products organization.

Construction picture: the company stamp. Repos, issues and commits made with it show
"bisrat-delivery-harness-bot[bot]", not Bisrat's personal account (a grading rule).

How it signs in (no password anywhere):
  1. Sign a short-lived JWT (10 min) with the App's private key   -> proves "I am App 6237444"
  2. Trade it for an installation token (1 hour) for the org     -> "and I may act in this org"
  3. Use that token for the REST API and for git push.
A GitHub App cannot create repos in a personal account, so products live in an organization.

Settings (in ~/.trp2-secrets.env, never in the repo):
  GITHUB_APP_ID, GITHUB_APP_KEY_PATH (default ~/.trp2-keys/harness-app.pem), GITHUB_APP_ORG

Try it:  python -m harness.github_app --check            (who am I, which repos)
         python -m harness.github_app --smoke-test        (makes repo harness-smoke-test + issue + commit)
"""

import base64
import json
import logging
import os
import subprocess
import sys
import tempfile
import time

import httpx2 as httpx
import jwt

log = logging.getLogger("github_app")
API = "https://api.github.com"

APP_ID = os.environ.get("GITHUB_APP_ID", "")
KEY_PATH = os.path.expanduser(os.environ.get("GITHUB_APP_KEY_PATH", "~/.trp2-keys/harness-app.pem"))
ORG = os.environ.get("GITHUB_APP_ORG", "bisrat-trp2-products")
# Graders open the repos from the submitted links, so product repos are PUBLIC (tutor, Slack 16 Dec).
PRIVATE_REPOS = os.environ.get("PRODUCT_REPOS_PRIVATE", "false").lower() == "true"


def _retry(fn, what: str, tries: int = 4):
    """GitHub from this laptop sometimes times out on the TLS handshake (16 Dec). Try again."""
    last = None
    for attempt in range(tries):
        try:
            return fn()
        except Exception as exc:
            last = exc
            log.warning("%s failed (%s); try %d of %d", what, type(exc).__name__, attempt + 1, tries)
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"{what} failed {tries} times: {last}")


def make_jwt(app_id: str, private_key_pem: str, now: float | None = None) -> str:
    """Step 1: a JWT signed with the App key. GitHub allows at most 10 minutes; we back-date 60 s
    in case the laptop clock is a little ahead."""
    now = int(now if now is not None else time.time())
    return jwt.encode({"iat": now - 60, "exp": now + 540, "iss": str(app_id)}, private_key_pem, algorithm="RS256")


class GitHubApp:
    def __init__(self, app_id: str = APP_ID, key_path: str = KEY_PATH, org: str = ORG):
        if not app_id:
            raise SystemExit("GITHUB_APP_ID is not set (source ~/.trp2-secrets.env).")
        with open(key_path) as f:
            self._key = f.read()
        self.app_id, self.org = app_id, org
        self._token, self._token_expires = "", 0.0
        self.installation_id = os.environ.get("GITHUB_APP_INSTALLATION_ID", "")

    # ---------- sign in ----------
    def _app_headers(self) -> dict:
        return {"Authorization": f"Bearer {make_jwt(self.app_id, self._key)}",
                "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

    def token(self) -> str:
        """Step 2: installation token, reused until 5 minutes before it expires."""
        if self._token and time.time() < self._token_expires - 300:
            return self._token
        if not self.installation_id:
            def find():
                r = httpx.get(f"{API}/orgs/{self.org}/installation", headers=self._app_headers(), timeout=15)
                r.raise_for_status()
                return str(r.json()["id"])
            self.installation_id = _retry(find, "find installation")

        def fetch():
            r = httpx.post(f"{API}/app/installations/{self.installation_id}/access_tokens",
                           headers=self._app_headers(), timeout=15)
            r.raise_for_status()
            return r.json()
        data = _retry(fetch, "installation token")
        self._token = data["token"]
        self._token_expires = time.time() + 3600  # GitHub gives 1 hour
        return self._token

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token()}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def api(self, method: str, path: str, body: dict | None = None) -> dict:
        """One REST call. A network hiccup (16 Dec: 'SSL handshake timed out') or a GitHub 5xx is
        tried 3 times, 15 s each; a 4xx is a real answer and is not retried."""
        last = None
        for attempt in range(3):
            try:
                r = httpx.request(method, f"{API}{path}", headers=self._headers(), json=body, timeout=15)
            except Exception as exc:
                last = exc
                time.sleep(1 + attempt * 2)
                continue
            if r.status_code >= 500:
                last = RuntimeError(f"GitHub {r.status_code}")
                time.sleep(1 + attempt * 2)
                continue
            break
        else:
            raise RuntimeError(f"GitHub {method} {path} failed 3 times: {last}")
        if r.status_code >= 400:
            raise RuntimeError(f"GitHub {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else {}

    # ---------- what the harness does ----------
    def app_info(self) -> dict:
        def get():
            r = httpx.get(f"{API}/app", headers=self._app_headers(), timeout=15)
            r.raise_for_status()
            return r.json()
        return _retry(get, "app info")

    def bot_identity(self) -> tuple[str, str]:
        """Name and email that make commits show as the App's bot user."""
        slug = self.app_info()["slug"]
        user = _retry(lambda: httpx.get(f"{API}/users/{slug}[bot]", timeout=15).json(), "bot user")
        return f"{slug}[bot]", f"{user['id']}+{slug}[bot]@users.noreply.github.com"

    def list_repos(self) -> list[str]:
        return [r["full_name"] for r in self.api("GET", "/installation/repositories?per_page=100")["repositories"]]

    def create_repo(self, name: str, description: str) -> dict:
        """Create <org>/<name>, or return it if it already exists (safe to repeat)."""
        try:
            return self.api("POST", f"/orgs/{self.org}/repos",
                            {"name": name, "description": description, "private": PRIVATE_REPOS,
                             "has_issues": True, "auto_init": False})
        except RuntimeError as exc:
            if "422" in str(exc) and "already exists" in str(exc):
                return self.api("GET", f"/repos/{self.org}/{name}")
            raise

    def create_issue(self, repo: str, title: str, body: str) -> int:
        return self.api("POST", f"/repos/{self.org}/{repo}/issues", {"title": title, "body": body})["number"]

    def git(self, workdir: str, *args: str) -> str:
        """Run git with the installation token passed as a header for this one command only,
        so the token is never stored in .git/config or printed."""
        basic = base64.b64encode(f"x-access-token:{self.token()}".encode()).decode()
        cmd = ["git", "-C", workdir, "-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}", *args]
        done = subprocess.run(cmd, capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"git {args[0]} failed: {done.stderr.replace(basic, '<token>')[:300]}")
        return done.stdout.strip()


def smoke_test(app: GitHubApp) -> None:
    repo = app.create_repo("harness-smoke-test", "Smoke test: repo, issue and commit made by the harness App")
    print("repo:", repo["html_url"])
    number = app.create_issue("harness-smoke-test", "Smoke test issue", "Created by the harness to prove its identity.")
    print("issue: #", number)
    name, email = app.bot_identity()
    with tempfile.TemporaryDirectory() as tmp:
        app.git(tmp, "init", "-q", "-b", "main")
        with open(os.path.join(tmp, "README.md"), "w") as f:
            f.write("# harness-smoke-test\n\nMade by the harness GitHub App, not by a person.\n")
        app.git(tmp, "add", "README.md")
        app.git(tmp, "-c", f"user.name={name}", "-c", f"user.email={email}",
                "commit", "-q", "-m", f"Smoke test commit (issue #{number}, run: none)")
        app.git(tmp, "push", "-q", f"https://github.com/{app.org}/harness-smoke-test.git", "HEAD:main")
        print("commit:", app.git(tmp, "rev-parse", "HEAD"), "by", name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app = GitHubApp()
    if "--smoke-test" in sys.argv:
        smoke_test(app)
    else:
        info = app.app_info()
        print("App:", info["slug"], "| id", info["id"], "| owner", info["owner"]["login"])
        print("Installation repos:", app.list_repos())
        print("Installation id:", app.installation_id)
