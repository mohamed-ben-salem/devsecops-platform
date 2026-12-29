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
import gitx  # noqa: E402
import pullrequest  # noqa: E402
import tickets as tk  # noqa: E402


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
    # PR / review links (pure URL helpers + merge-commit parsing)
    assert gitx.parse_remote("git@github.com:acme/demo.git") == ("github.com", "acme/demo")
    assert gitx.repo_url("https://github.com/acme/demo.git") == "https://github.com/acme/demo"
    u = "https://github.com/acme/demo"
    assert gitx.pr_link(u, 12) == u + "/pull/12"
    assert gitx.pulls_link(u, "feature/PDS-028-x") == u + "/pulls?q=is:pr%20head:feature/PDS-028-x"
    assert gitx.compare_link(u, "develop", "feature/PDS-028-x") == u + "/compare/develop...feature/PDS-028-x?expand=1"
    assert tk.parse_pr_commit("Merge pull request #3 from mohamed-ben-salem/feature/PDS-001-architecture-adrs") == (
        "feature/PDS-001-architecture-adrs", ["PDS-001"], 3)
    assert tk.parse_pr_commit("PDS-002: demo app (#12)") == (None, ["PDS-002"], 12)
    assert tk.parse_pr_commit("chore: no pr here") == (None, [], None)
    # auto-created PR body: global changes + auto-filled checklist
    body = pullrequest.build_body(
        {"key": "PDS-009", "title": "Scoring", "description": "Ticket context"},
        "marouani", "feature/PDS-009-scoring",
        {"commits": ["abc1234 PDS-009: scoring [factory:marouani]"],
         "files": [{"path": "product/ai/score.py", "add": 10, "del": 2, "status": "A"}], "add": 10, "del": 2},
        ["product/ai"], ["product/other/new.py"], "done")
    assert "**Global diff:** 1 file(s) changed, +10 / -2 lines, 1 commit(s)" in body, body
    assert "| `product/ai/score.py` | added | +10 / -2 |" in body, body
    assert "- [x] All changed files are inside the `PDS-009` scope" in body, body
    assert "- [x] Ownership guard passed (0 violations" in body and "product/other/new.py" in body, body
    assert "- [x] Commits reference `PDS-009`" in body and "- [x] Factory task finished (`done`)" in body, body
    assert "- [ ] Reviewed by a teammate" in body and "- [ ] Merged into `develop`" in body, body
    bad = pullrequest.build_body({"key": "PDS-009", "title": "Scoring"}, "marouani", "feature/PDS-009-x",
                                  {"commits": ["abc other"], "files": [{"path": "secret/x", "add": 1, "del": 0,
                                                                           "status": "M"}], "add": 1, "del": 0},
                                  ["product/ai"], [], "in_progress")
    assert "- [ ] All changed files are inside the `PDS-009` scope" in bad, bad
    assert "- [ ] Commits reference `PDS-009`" in bad, bad
    assert "- [ ] Factory task finished" in bad, bad
    # one approval from any listed approver is enough; merging the ticket PR also auto-approves
    ap = pathlib.Path(tempfile.mkdtemp())
    old_ap, old_t, old_m, old_tk = factory.APPR, dict(factory._T), factory._MERGED, factory.ticket_of
    try:
        factory.APPR = ap
        factory._MERGED = {}
        factory.ticket_of = lambda tid: {"key": "PDS-999"} if tid == "TA" else None
        factory._T.clear(); factory._T["TA"] = {"approvers": ["mohamed", "marouani", "mariem"]}
        assert not factory.approved("TA")
        (ap / "TA.mariem").write_text("ok\n")
        assert factory.approved("TA"), "one approval should be enough"
        (ap / "TA.mariem").unlink()
        assert not factory.approved("TA"), "no approval yet -> not approved"
        factory._MERGED = {"PDS-999": "2026-01-01T00:00:00Z"}
        assert factory.approved("TA"), "merged ticket PR should auto-approve"
    finally:
        factory.APPR, factory._T, factory._MERGED, factory.ticket_of = old_ap, old_t, old_m, old_tk
        shutil.rmtree(ap, ignore_errors=True)


def pr_case():
    """ship: second human prompt yes -> PR created with global summary + auto-filled checklist; no -> manual link."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        remote, a = tmp / "remote.git", tmp / "mohamed"
        sh(tmp, "git", "init", "-q", "--bare", "-b", "develop", str(remote))
        clone_tree(a)
        for c in ("init -q -b develop", "config user.email t@t", "config user.name t", "add -A",
                  "commit -q -m init", f"remote add origin {remote}", "push -q -u origin develop"):
            sh(a, "git", *c.split())
        assert fx(a, "mohamed", "start", "PDS-026")[0] == 0
        (a / "docs").mkdir(exist_ok=True)
        (a / "docs/setup.md").write_text("proof\n")
        snippet = r'''
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, "orchestrator")
import shipping
calls = []
def fake(head, base, title, body):
    calls.append((head, base, title, body))
    return ("https://github.com/acme/demo/pull/99", None)
answers = iter(ANSWER)
ok = shipping.ship("PDS-026", "mohamed", lambda t: ["docs"], lambda files: ([], ["product/new.txt"]),
                   lambda t: "done", confirm=lambda p: next(answers), pr_creator=fake)
print("RESULT", ok, len(calls))
for c in calls:
    print("CALL", c[0], c[1], c[2])
    print(c[3])
'''
        script = snippet.replace("ANSWER", '["yes", "yes"]')
        r = subprocess.run([sys.executable, "-c", script], cwd=a, capture_output=True, encoding="utf-8", errors="replace")
        out = r.stdout + r.stderr
        assert r.returncode == 0 and "Pull request opened: https://github.com/acme/demo/pull/99" in out, out
        assert "CALL feature/PDS-026-bootstrap" in out and " develop PDS-026: Bootstrap" in out, out
        assert "**Global diff:** 2 file(s) changed" in out and "docs/setup.md" in out, out
        assert "- [x] All changed files are inside the `PDS-026` scope" in out, out
        assert "- [x] Ownership guard passed (0 violations; 1 warning(s)" in out, out
        assert "- [ ] Reviewed by a teammate" in out, out
        # second question answered no -> no PR call, fallback link printed
        (a / "docs/setup2.md").write_text("manual\n")
        script = snippet.replace("ANSWER", '["yes", "no"]')
        r = subprocess.run([sys.executable, "-c", script], cwd=a, capture_output=True, encoding="utf-8", errors="replace")
        out = r.stdout + r.stderr
        assert r.returncode == 0 and "Pull request not created automatically" in out, out
        assert "RESULT True 0" in out and "CALL " not in out, out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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

        # 4b) PR link on the ticket: an open PR head ref yields the exact /pull/N URL and a compare link
        assert fx(b, "yassine", "start", "PDS-028", "--force")[0] == 0
        sh(b, "git", "commit", "-q", "--allow-empty", "-m", "test: PR link branch")
        sh(b, "git", "push", "-q", "-u", "origin", "HEAD")
        sh(b, "git", "update-ref", "refs/remotes/origin/pr/12", "HEAD")
        sh(b, "git", "remote", "set-url", "origin", "https://github.com/acme/demo.git")
        code, out = fx(b, "yassine", "dashboard", "--build")
        assert code == 0, out
        html = (b / "board/dashboard.html").read_text(encoding="utf-8")
        assert '"pr_num": 12' in html and '"pr_url": "https://github.com/acme/demo/pull/12"' in html, "PR link missing"
        assert "https://github.com/acme/demo/compare/develop...feature/PDS-028-" in html

        # 4c) approval: one team member approving T00 is enough -> task DONE
        code, out = fx(b, "mariem", "approve", "T00")
        assert code == 0 and "task DONE" in out, out
        assert fx(b, "mohamed", "status", "--mine")[1].count("[x] T00") == 1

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
    pr_case()
    git_case()
    print("flex ownership tests ok")


if __name__ == "__main__":
    main()
