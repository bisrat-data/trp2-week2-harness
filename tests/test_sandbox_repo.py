"""Final 2: product repo pushed with plain git to SIMHOURS_GIT_REMOTE (here a local bare repo)."""
import subprocess

from harness import factory


def test_sandbox_repo_push_and_issue_files(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path / "w"))
    remote = tmp_path / "remote"
    subprocess.run(["git", "init", "-q", "--bare", str(remote / "desk-x.git")], check=True)
    monkeypatch.setenv("SIMHOURS_GIT_REMOTE", f"{remote}/")
    repo = factory.make_repo("desk-x", "run9")
    assert isinstance(repo, factory.SandboxRepo)
    repo.create("Desk for a test client")
    n = repo.issue("Build desk 1.0.0", "rules ...")
    sha = repo.commit_and_push(f"Desk 1.0.0 (issue #{n}; run run9)")
    log = subprocess.run(["git", "-C", str(remote / "desk-x.git"), "log", "--format=%H %an %s", "main"],
                         capture_output=True, text=True, check=True).stdout
    assert sha in log and "delivery-harness-bot" in log and "issue #1" in log


def test_url_hides_password():
    r = factory.SandboxRepo("d", "r", remote="https://user:secret@git.example/{repo}.git")
    assert r.remote.endswith("/d.git") and "secret" not in r.url
