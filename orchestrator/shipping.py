"""Branch + ship automation. The factory creates branches and moves tickets by itself,
but a commit and a push ONLY happen after a human types "yes". After the push, `ship` asks a
second yes/no: on yes it opens the pull request (global-changes summary + auto-filled checklist),
otherwise it prints the GitHub compare link so the PR stays manual."""
import re
import sys

import gitx
import pullrequest
import tickets as tk
from tools import ROOT

STATE_REL = "board/tickets-state"


def find(key: str) -> dict:
    key = key.upper() if key[:1].isalpha() else f"PDS-{int(key):03d}"
    _, ts = tk.load()
    t = next((x for x in ts if x["key"] == key), None)
    return t or sys.exit(f"unknown ticket {key}")


def own(t: dict, me: str, what: str):
    if t["assignee"] != me and me not in (t.get("helpers") or []):
        sys.exit(f"{t['key']} is assigned to {t['assignee']}, not {me}. Only the assignee or a declared helper can {what} it.")


def _set_yaml_scalar(path, key_field: str, key_val: str, field: str, new: str):
    """Replace one scalar (`owner:` / `assignee:`) inside a YAML list block without reformatting the file."""
    raw = path.read_bytes().decode("utf-8")
    lines = raw.splitlines(keepends=True)
    head = re.compile(rf"^\s*-\s*{key_field}:\s*{re.escape(key_val)}\s*$")
    field_re = re.compile(rf"^(\s*{field}:\s*)(\S+)(\s*)$")
    inside = done = False
    for i, ln in enumerate(lines):
        body = ln.rstrip("\r\n")
        if head.match(body):
            inside = True
            continue
        if inside and re.match(r"^-\s+\w+:", body):
            break
        if inside and not done:
            m = field_re.match(body)
            if m:
                lines[i] = f"{m.group(1)}{new}{m.group(3)}{ln[len(body):]}"
                done = True
                break
    if not done:
        sys.exit(f"could not find '{field}' in {path.name} block {key_field}: {key_val}")
    path.write_bytes("".join(lines).encode("utf-8"))


def claim(keys: list[str], me: str, force: bool, validate) -> None:
    """Transfer tickets (+ their backlog tasks) to `me` on a claim/... branch, validated before keeping.
    The human still commits + pushes the small claim PR; a teammate review is the approval."""
    targets = []
    for k in keys:
        t = find(k)
        if t["assignee"] == me:
            continue
        cur = tk.current(t)
        if cur.get("status") == "done":
            sys.exit(f"{t['key']} is already Done")
        if cur.get("status") in ("in_progress", "in_review") and not force:
            who = cur.get("by") or t["assignee"]
            sys.exit(f"{t['key']} is already {cur['status'].replace('_', ' ')} by {who}. "
                     f"Agree with them first, then retry with --force.")
        targets.append(t)
    if not targets:
        sys.exit(f"already assigned to {me}: " + ", ".join(x.upper() for x in keys))
    first = targets[0]["key"]
    br = f"claim/{first}-{me}" + (f"-and-{len(targets) - 1}-more" if len(targets) > 1 else "")
    prev, switched, created = None, False, False
    if gitx.has_git():
        prev = gitx.current_branch()
        if prev != br:
            if gitx.porcelain():
                sys.exit("you have uncommitted changes. Commit or stash them first, then claim again.")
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
                created = code == 0
            if code != 0:
                sys.exit(f"git switch failed: {err.strip()}")
            switched = True
    saved = {f: (ROOT / f).read_bytes() for f in ("board/tickets.yaml", "board/backlog.yaml")}
    old = {t["key"]: t["assignee"] for t in targets}

    def rollback(msg):
        for f, b in saved.items():
            (ROOT / f).write_bytes(b)
        if switched:
            gitx.git("switch", prev)
        if created:
            gitx.git("branch", "-D", br)
        sys.exit(msg)

    try:
        for t in targets:
            _set_yaml_scalar(ROOT / "board/tickets.yaml", "key", t["key"], "assignee", me)
            if t.get("task"):
                _set_yaml_scalar(ROOT / "board/backlog.yaml", "id", t["task"], "owner", me)
    except SystemExit as e:
        rollback(str(e))
    errs = validate()
    if errs:
        hint = ("\nhint: tasks of the same owner often share output globs; claim those tickets together "
                "in one command, or add yourself as helper in board/backlog.yaml.") if any("OWNERSHIP CONFLICT" in e for e in errs) else ""
        rollback("claim rolled back:\n  " + "\n  ".join(errs) + hint)
    print(f"\nclaimed by {me}: " + ", ".join(f"{t['key']} (was {old[t['key']]})" for t in targets))
    print(f"branch   {br}" if gitx.has_git() else "no git repo: edits are local only")
    print("changed  board/tickets.yaml" + (", board/backlog.yaml" if any(t.get("task") for t in targets) else ""))
    print(f"\nNext: commit + push this claim branch and open a PR into {tk.BASE} (a teammate reviews = approval):")
    print("  git add board/tickets.yaml board/backlog.yaml")
    print(f"  git commit -m \"chore(claim): transfer {' '.join(t['key'] for t in targets)} to {me}\"")
    print(f"  git push -u origin {br}")
    print(f"After the PR is merged: git switch {tk.BASE} && git pull --rebase && factory.py start {first}")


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


def _ask(prompt: str, confirm) -> bool:
    ask = confirm or input
    try:
        return ask(prompt).strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


def ship(key: str | None, me: str, scope, violations, task_status, message: str | None = None, confirm=None,
         pr_creator=None) -> bool:
    """Preview -> human approval -> commit -> push -> ticket In Review -> optional human-approved PR. Returns True when pushed."""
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
    bad, warns = violations([p for _, p in changes])
    remote_has = gitx.ref_exists(f"{tk.REMOTE}/{br}")
    ahead = gitx.out("rev-list", "--count", f"{tk.REMOTE}/{br}..HEAD" if remote_has else f"{tk.REMOTE}/{tk.BASE}..HEAD" if gitx.ref_exists(f"{tk.REMOTE}/{tk.BASE}") else "HEAD")
    unpushed = int(ahead or 0) if gitx.git("remote", "get-url", tk.REMOTE)[0] == 0 else 0
    for p in warns:
        print(f"warning  {p} is a new file in another teammate's area (guard: allowed, coordinate in review)")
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
    print(f"\nAfter the push: {t['key']} moves to In Review. You will then be asked whether to open the pull request into '{tk.BASE}' now.")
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
    fallback = gitx.compare_url(tk.REMOTE, tk.BASE, br)
    if pr_creator is not None or pullrequest.is_github(tk.REMOTE):
        prompt = (f"\nOpen the pull request into '{tk.BASE}' now (summary of global changes + auto-filled checklist)? "
                  "Type yes to create, no to open it yourself on GitHub: ")
        if _ask(prompt, confirm):
            summary = pullrequest.branch_summary(br, tk.BASE)
            title = f"{t['key']}: {t['title']}"
            body = pullrequest.build_body(t, me, br, summary, paths, warns, st)
            url, err = (pr_creator or pullrequest.create_pr)(br, tk.BASE, title, body)
            if url:
                print(f"Pull request opened: {url}")
                return True
            print(f"Could not create the pull request automatically: {err}")
        else:
            print("Pull request not created automatically.")
    if fallback:
        print(f"Open the pull request into {tk.BASE}: {fallback}")
    else:
        print(f"Open a pull request from {br} into {tk.BASE}.")
    return True


def _revert(t, before, me):
    tk.set_status(t, before.get("status", "in_progress"), me, "push failed, status restored")
