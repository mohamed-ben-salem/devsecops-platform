"""Cross-platform tests for flexible ownership: helpers, claim, smart guard (no pty, no network, 0 tokens).
Run: python tests/test_flex.py"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

import yaml

SRC = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SRC / "orchestrator"))
import factory  # noqa: E402


def sh(cwd, *cmd, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(f"{cmd} failed:\n{r.stdout}{r.stderr}")
    return r


def fx(cwd, me, *args):
    r = subprocess.run([sys.executable, "orchestrator/factory.py", "--me", me, *args], cwd=cwd,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def clone_tree(dst):
    skip = shutil.ignore_patterns(".git", ".venv", "__pycache__", "tickets-state", "ledger-*", "status.md", "_tmp")
    shutil.copytree(SRC, dst, ignore=lambda d, names: set(skip(d, names)) | ({"dashboard.html"} if d.endswith("board") else set()))


def unit():
    ts = [{"id": "A", "owner": "mohamed", "outputs": ["docs/*"]},
          {"id": "B", "owner": "marouani", "outputs": ["product/ai/*"]},
          {"id": "C", "owner": "mariem", "outputs": ["product/policies/*"], "helpers": ["mohamed"]}]
    assert factory.classify(["docs/x"], "yassine", ts, mode="strict") == (["docs/x"], [])
    assert factory.classify(["docs/x"], "yassine", ts, is_new=lambda p: True, mode="smart") == ([], ["docs/x"])
    assert factory.classify(["docs/x"], "yassine", ts, is_new=lambda p: False, mode="smart") == (["docs/x"], [])
    assert factory.classify(["docs/x"], "yassine", ts, mode="warn") == ([], ["docs/x"])
    assert factory.classify(["product/policies/x"], "mohamed", ts) == ([], [])  # helper may edit
    assert factory.classify(["docs/x"], "mariem", ts) == (["docs/x"], [])      # not owner/helper
    base = dict(agent="architect", deps=[], deliverables=[], gate=["true"])
    ta = dict(base, id="TA", owner="mohamed", helpers=["marouani"], outputs=["docs/*"])
    tb = dict(base, id="TB", owner="marouani", outputs=["docs/*"])
    tc = dict(base, id="TC", owner="mariem", outputs=["docs/*"])
    assert not factory.graph_errors([ta, tb])[0], "shared task overlap must be allowed"
    assert any("OWNERSHIP CONFLICT" in e for e in factory.graph_errors([ta, tc])[0]), "non-shared overlap must fail"
    bad = dict(base, id="TD", owner="mohamed", helpers=["ghost"], outputs=["other/*"])
    assert any("helper 'ghost'" in e for e in factory.graph_errors([bad])[0])


def git_case():
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        remote, a, b = tmp / "remote.git", tmp / "mohamed", tmp / "yassine"
        sh(tmp, "git", "init", "-q", "--bare", "-b", "develop", str(remote))
        clone_tree(a)
        for c in ("init -q -b develop", "config user.email t@t", "config user.name t", "add -A", "commit -q -m init",
                  f"remote add origin {remote}", "push -q -u origin develop"):
            sh(a, "git", *c.split())
        sh(tmp, "git", "clone", "-q", str(remote), str(b))
        sh(b, "git", "config", "user.email", "y@t")
        sh(b, "git", "config", "user.name", "y")

        # 1) claiming one task of a group whose outputs overlap other tasks of the same owner -> rollback, clean tree
        code, out = fx(a, "mohamed", "claim", "PDS-009")
        assert code != 0 and "claim rolled back" in out and "OWNERSHIP CONFLICT" in out, out
        assert sh(a, "git", "status", "--porcelain").stdout.strip() == "", "rollback left changes"
        assert sh(a, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "develop"
        assert not sh(a, "git", "branch", "--list", "claim/PDS-009-mohamed").stdout.strip()

        # 2) claiming the whole overlapping group works on a claim/... branch and passes factory.py check
        code, out = fx(a, "mohamed", "claim", "PDS-009", "PDS-010", "PDS-011")
        assert code == 0 and "claimed by mohamed" in out, out
        br = "claim/PDS-009-mohamed-and-2-more"
        assert sh(a, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == br
        bl = {t["id"]: t for t in yaml.safe_load((a / "board/backlog.yaml").read_text())["tasks"]}
        tk = {t["key"]: t for t in yaml.safe_load((a / "board/tickets.yaml").read_text())["tickets"]}
        assert all(bl[t]["owner"] == "mohamed" for t in ("T08", "T09", "T10"))
        assert all(tk[k]["assignee"] == "mohamed" for k in ("PDS-009", "PDS-010", "PDS-011"))
        assert fx(a, "mohamed", "check")[0] == 0
        # 3) the claim branch is committed, pushed and merged like a reviewed PR; Yassine's board sees the transfer
        sh(a, "git", "add", "board/tickets.yaml", "board/backlog.yaml")
        sh(a, "git", "commit", "-q", "-m", "chore(claim): transfer PDS-009 PDS-010 PDS-011 to mohamed")
        sh(a, "git", "push", "-q", "-u", "origin", br)
        sh(a, "git", "switch", "-q", "develop")
        sh(a, "git", "merge", "-q", "--no-ff", br, "-m", "Merge pull request: claim transfer")
        sh(a, "git", "push", "-q", "origin", "develop")
        sh(b, "git", "pull", "-q", "origin", "develop")
        mine = fx(b, "mohamed", "tickets", "--mine")[1]
        assert "PDS-009" in mine and "PDS-011" in mine, mine
        assert "PDS-009" not in fx(b, "yassine", "tickets", "--mine")[1]

        # 4) smart guard: modifying an existing teammate file fails; a new file in a teammate area only warns
        sh(b, "git", "switch", "-q", "-c", "feature/test-smart-guard")
        (b / "docs/project-brief.md").write_text("edited\n")                       # existing, T00 (mohamed)
        (b / "product/policies/ci-gate").mkdir(parents=True, exist_ok=True)
        (b / "product/policies/ci-gate/new.rego").write_text("package new\n")       # new, T15 (mariem)
        sh(b, "git", "add", "-A")
        sh(b, "git", "commit", "-q", "-m", "test: smart guard")
        code, out = fx(b, "yassine", "guard", "--base", "origin/develop")
        assert code != 0 and "mode=smart" in out, out
        assert "VIOLATION: docs/project-brief.md" in out, out
        assert "WARN: product/policies/ci-gate/new.rego" in out, out
        assert "VIOLATION: product/policies" not in out, out

        # 5) helpers: a declared helper may start the ticket; somebody else is still refused
        path = a / "board/backlog.yaml"
        txt = path.read_text()
        i = txt.index("- id: T07")
        k = txt.index("  owner: mohamed", i)
        path.write_text(txt[:k] + "  owner: mohamed\n  helpers: [marouani]" + txt[k + len("  owner: mohamed"):])
        assert fx(a, "mohamed", "check")[0] == 0
        sh(a, "git", "add", "board/backlog.yaml")
        sh(a, "git", "commit", "-q", "-m", "chore: share T07 with helper")
        sh(a, "git", "push", "-q", "origin", "develop")
        code, out = fx(a, "yassine", "start", "PDS-008", "--force")
        assert code == 0 and "In Progress" in out, out
        code, out = fx(a, "mariem", "start", "PDS-008", "--force")
        assert code != 0 and "declared helper" in out, out
        code, out = fx(a, "mohamed", "plan")
        assert code == 0 and "helper on: T07" in out, out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    unit()
    git_case()
    print("flex ownership tests ok")


if __name__ == "__main__":
    main()
