"""Branch + ship automation. The factory creates branches and moves tickets by itself,
but a commit and a push ONLY happen after a human types "yes". Pull requests to develop stay manual."""
import re
import sys

import gitx
import tickets as tk
from tools import ROOT

STATE_REL = "board/tickets-state"


def find(key: str) -> dict:
    key = key.upper() if key[:1].isalpha() else f"PDS-{int(key):03d}"
    _, ts = tk.load()
    t = next((x for x in ts if x["key"] == key), None)
    return t or sys.exit(f"unknown ticket {key}")


def own(t: dict, me: str, what: str):
    if t["assignee"] != me:
        sys.exit(f"{t['key']} is assigned to {t['assignee']}, not {me}. Only the assignee can {what} it.")


def start(key: str, me: str, force: bool = False) -> str:
    """Create (or switch to) the ticket branch from origin/develop and move the ticket to In Progress."""
    t = find(key)
    own(t, me, "start")
    if not gitx.has_git():
        sys.exit("not a git repository: run `git init` and add the remote first")
    board = {v["key"]: v for v in tk.build_board(me)["tickets"]}
    if board[t["key"]]["status"] == "done":
        sys.exit(f"{t['key']} is already Done")
    if board[t["key"]]["waiting_on"] and not force:
        w = ", ".join(f"{d['key']} ({d['assignee']})" for d in board[t["key"]]["waiting_on"])
        sys.exit(f"{t['key']} waits on {w}. Use --force to start anyway (fixtures can stand in).")
    br = board[t["key"]]["branch"] if board[t["key"]]["has_branch"] else tk.branch_for(t)
    if gitx.current_branch() != br:
        if gitx.porcelain():
            sys.exit("you have uncommitted changes. Ship or stash them first, so the new branch starts clean.")
        gitx.git("fetch", "--quiet", tk.REMOTE)
        if gitx.ref_exists(f"refs/heads/{br}"):
            code, _, err = gitx.git("switch", br)
        elif gitx.ref_exists(f"{tk.REMOTE}/{br}"):
            code, _, err = gitx.git("switch", "-c", br, "--track", f"{tk.REMOTE}/{br}")
        else:
            base = next((r for r in (f"{tk.REMOTE}/{tk.BASE}", tk.BASE) if gitx.ref_exists(r)), None)
            if not base:
                sys.exit(f"base branch '{tk.BASE}' not found. Create it first (ticket PDS-026).")
            code, _, err = gitx.git("switch", "-c", br, "--no-track", base)
        if code != 0:
            sys.exit(f"git switch failed: {err.strip()}")
    tk.set_status(t, "in_progress", me, "work started", branch=br, blocked=False)
    print(f"{t['key']} -> In Progress   branch {br}")
    return br


def mark_blocked(key: str, me: str, note: str):
    t = find(key)
    tk.set_status(t, "in_progress", me, note, blocked=True)


def done(key: str, me: str):
    """Reviewer confirms that the PR was merged into develop (normally detected automatically from git)."""
    t = find(key)
    if t["assignee"] == me:
        sys.exit("another teammate closes a ticket after reviewing and merging the PR")
    tk.set_status(t, "done", me, f"merged into {tk.BASE}, confirmed by {me}")
    print(f"{t['key']} -> Done")


def _stat(xy: str) -> str:
    return "?" if xy == "??" else (xy.strip() or "M")[0]


def ship(key: str | None, me: str, scope, violations, task_status, message: str | None = None, confirm=None) -> bool:
    """Preview -> human approval -> commit -> push -> ticket In Review. Returns True when pushed."""
    br = gitx.current_branch()
    if not key:
        m = re.search(rf"{tk.PREFIX}/(PDS-\d{{3}})-", br)
        key = m.group(1) if m else sys.exit("not on a ticket branch; pass the ticket key")
    t = find(key)
    own(t, me, "ship")
    if not br.startswith(f"{tk.PREFIX}/{t['key']}-"):
        sys.exit(f"you are on '{br}', not on the branch of {t['key']}. Run: factory.py start {t['key']}")
    changes = gitx.porcelain()
    paths = scope(t)  # None = manual ticket: everything changed is in scope
    inside = [(x, p) for x, p in changes if paths is None or any(p == s or p.startswith(s.rstrip("/") + "/") for s in paths)]
    outside = [p for x, p in changes if (x, p) not in inside]
    bad = violations([p for _, p in changes])
    remote_has = gitx.ref_exists(f"{tk.REMOTE}/{br}")
    ahead = gitx.out("rev-list", "--count", f"{tk.REMOTE}/{br}..HEAD" if remote_has else f"{tk.REMOTE}/{tk.BASE}..HEAD" if gitx.ref_exists(f"{tk.REMOTE}/{tk.BASE}") else "HEAD")
    unpushed = int(ahead or 0) if gitx.git("remote", "get-url", tk.REMOTE)[0] == 0 else 0
    if bad:
        sys.exit("refused: these files belong to another teammate:\n  " + "\n  ".join(bad))
    if not inside and not unpushed:
        sys.exit("nothing to ship: no changes inside this ticket's scope")
    msg = message or f"{t['key']}: {t['title'][:60]} [factory:{me}]"
    print(f"\n{t['key']}  {t['title']}\nbranch   {br}  ->  {tk.REMOTE}/{br}\ncommit   {msg}")
    st = task_status(t)
    if st and st not in ("done", "needs_approval"):
        print(f"warning  factory task is '{st}', not finished")
    print(f"\nWill be committed ({len(inside)}):")
    for x, p in inside:
        print(f"  {_stat(x)}  {p}")
    if unpushed:
        print(f"  + {unpushed} commit(s) already made locally, will be pushed")
    if outside:
        print(f"\nNOT included (outside this ticket's scope, stays local): {len(outside)}")
        for p in outside[:8]:
            print(f"  -  {p}")
    print(f"\nAfter the push: {t['key']} moves to In Review. You then open the pull request into '{tk.BASE}' yourself.")
    if confirm is None:
        if not sys.stdin.isatty():
            sys.exit("\nApproval needed: run this command yourself in a terminal (agents cannot approve for you).")
        confirm = input
    if confirm("\nCommit and push? Type yes to approve: ").strip().lower() not in ("y", "yes"):
        print("Not approved. Nothing was changed.")
        return False
    before = tk.current(t)
    tk.set_status(t, "in_review", me, "committed and pushed", branch=br, blocked=False)
    add = [p for p in (paths if paths is not None else ["."]) + [f"{STATE_REL}/{t['key']}.json"] if (ROOT / p).exists()]
    gitx.git("add", "-A", "--", *add)
    if gitx.porcelain():
        code, _, err = gitx.git("commit", "-q", "-m", msg)
        if code != 0:
            _revert(t, before, me)
            sys.exit(f"commit failed: {err.strip()}")
    code, _, err = gitx.git("push", "-u", tk.REMOTE, br, timeout=120)
    if code != 0:
        _revert(t, before, me)
        sys.exit(f"push failed: {err.strip()}\nYour work is committed locally. Fix the remote and run ship again (it will only push).")
    print(f"\npushed. {t['key']} -> In Review")
    url = gitx.compare_url(tk.REMOTE, tk.BASE, br)
    print(f"Open the pull request into {tk.BASE}: {url}" if url else f"Open a pull request from {br} into {tk.BASE}.")
    return True


def _revert(t, before, me):
    tk.set_status(t, before.get("status", "in_progress"), me, "push failed, status restored")
