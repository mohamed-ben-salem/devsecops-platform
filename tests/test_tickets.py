"""End-to-end test of the ticket workflow with three simulated people and a bare 'remote' (no network, 0 tokens).
Run: python tests/test_tickets.py"""
import os, pathlib, pty, shutil, subprocess, sys, tempfile, time

SRC = pathlib.Path(__file__).resolve().parent.parent


def sh(cwd, *cmd, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(f"{cmd} failed:\n{r.stdout}{r.stderr}")
    return r


def fx(cwd, me, *args, answer=None):
    """Run factory.py. With `answer`, run it on a real pseudo-terminal and type the answer (a human at a keyboard)."""
    cmd = [sys.executable, "orchestrator/factory.py", "--me", me, *args]
    if answer is None:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr
    m, s = pty.openpty()
    p = subprocess.Popen(cmd, cwd=cwd, stdin=s, stdout=s, stderr=s, close_fds=True)
    os.close(s)
    time.sleep(1.2)
    os.write(m, (answer + "\n").encode())
    out = b""
    while True:
        try:
            chunk = os.read(m, 4096)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
    return p.wait(), out.decode(errors="replace")


def clone_tree(dst):
    skip = shutil.ignore_patterns(".git", ".venv", "__pycache__", "tickets-state", "ledger-*", "status.md", "_tmp")
    shutil.copytree(SRC, dst, ignore=lambda d, names: set(skip(d, names)) | ({"dashboard.html"} if d.endswith("board") else set()))


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        remote, a, b, c3 = tmp / "remote.git", tmp / "mohamed", tmp / "yassine", tmp / "mariem"
        sh(tmp, "git", "init", "-q", "--bare", "-b", "develop", str(remote))
        clone_tree(a)
        for c in ("init -q -b develop", "config user.email t@t", "config user.name t", "add -A", "commit -q -m init", f"remote add origin {remote}", "push -q -u origin develop"):
            sh(a, "git", *c.split())
        for dst, name, email in ((b, "yassine", "y@t"), (c3, "mariem", "m@t")):
            sh(tmp, "git", "clone", "-q", str(remote), str(dst))
            for c in (f"config user.email {email}", f"config user.name {name}"):
                sh(dst, "git", *c.split())
        # 0. third member (mariem) has her own tickets; another member cannot start them
        assert "PDS-016" in fx(c3, "mariem", "tickets", "--mine")[1]
        assert fx(c3, "mariem", "start", "PDS-016", "--force")[0] == 0
        assert fx(b, "yassine", "start", "PDS-016", "--force")[0] != 0

        # 1. start creates the branch from develop and moves the ticket to In Progress
        code, out = fx(a, "mohamed", "start", "PDS-026")
        assert code == 0 and "feature/PDS-026-" in out, out
        br = sh(a, "git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        assert br.startswith("feature/PDS-026-"), br
        assert "In Progress" in fx(a, "mohamed", "tickets", "--mine")[1].split("PDS-026")[1].splitlines()[0]
        # another member cannot start my ticket
        assert fx(b, "yassine", "start", "PDS-026")[0] != 0
        # waiting tickets are refused without --force
        code, out = fx(b, "yassine", "start", "PDS-010")
        assert code != 0 and "waits on" in out, out

        # 2. an agent (or me) changes files: ship without a human at the keyboard is refused, nothing is committed
        (a / "docs").mkdir(exist_ok=True); (a / "docs/branch-protection.md").write_text("rules\n")
        code, out = fx(a, "mohamed", "ship")
        assert code != 0 and "Approval needed" in out, out
        assert sh(a, "git", "log", "--oneline").stdout.count("\n") == 1, "ship committed without approval"
        # typing "no" changes nothing
        code, out = fx(a, "mohamed", "ship", answer="no")
        assert "Not approved" in out and sh(a, "git", "log", "--oneline").stdout.count("\n") == 1, out
        assert not sh(remote, "git", "branch", "--list", "feature/*").stdout.strip(), "pushed without approval"

        # 3. typing "yes" commits, pushes the branch, and the ticket becomes In Review
        code, out = fx(a, "mohamed", "ship", answer="yes")
        assert code == 0 and "In Review" in out, out
        assert br in sh(remote, "git", "branch", "--list").stdout, "branch not pushed"
        assert sh(a, "git", "log", "-1", "--format=%s").stdout.startswith("PDS-026:")
        assert "In Review" in fx(a, "mohamed", "tickets", "--user", "mohamed")[1].split("PDS-026")[1].splitlines()[0]

        # 4. a teammate's dashboard data sees it after a fetch (state travels with the branch)
        sh(b, "git", "fetch", "-q")
        out = fx(b, "yassine", "tickets", "--user", "mohamed")[1]
        assert "In Review" in out.split("PDS-026")[1].splitlines()[0], out

        # 5. after the PR is merged into develop (by a human), the ticket is Done by itself
        sh(a, "git", "switch", "-q", "develop")
        sh(a, "git", "merge", "-q", "--no-ff", br, "-m", f"Merge pull request #1 from mohamed/{br}")
        sh(a, "git", "push", "-q", "origin", "develop")
        sh(b, "git", "fetch", "-q")
        assert "Done" in fx(b, "yassine", "tickets", "--user", "mohamed")[1].split("PDS-026")[1].splitlines()[0]

        # 6. smart guard on ship: editing Mohamed's EXISTING doc is refused; a NEW file in Mariem's area only warns
        sh(b, "git", "pull", "-q", "origin", "develop")
        assert fx(b, "yassine", "start", "PDS-028")[0] == 0
        (b / "docs/project-brief.md").write_text("oops\n")
        (b / "product/policies/ci-gate").mkdir(parents=True, exist_ok=True)
        (b / "product/policies/ci-gate/gate.rego").write_text("package oops\n")
        code, out = fx(b, "yassine", "ship", answer="yes")
        assert code != 0 and "belong to another teammate" in out, out
        assert "warning" in out and "ci-gate/gate.rego" in out, out
        print("ticket workflow tests ok")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
