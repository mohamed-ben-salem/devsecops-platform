#!/usr/bin/env python3
"""PDS-015 agent factory orchestrator (multi-person team, configured in factory.yaml).

Identity: --me NAME | env FACTORY_USER | file .factory-user  (names: see `team:` in factory.yaml)
  factory.py status [--mine]        board with owners; WAIT:<x> = blocked by another owner
  factory.py plan                   per-person workload + cross-person dependencies
  factory.py check                  validate backlog: owners, ownership overlaps, deps, cycles (CI runs this)
  factory.py run --dry-run          what would run + context size, 0 tokens
  factory.py run [--task T01 | --limit N]   run MY tasks only; one git branch per task
  factory.py guard [--base origin/main] [--actor GITHUB_LOGIN]   ownership check of a PR (mode: factory.yaml guard.mode)
  factory.py approve T00 | reset T01 | report

Tickets + branches (Jira-like board, see board/tickets.yaml):
  factory.py tickets [--mine | --user mariem] [--status in_review]   list tickets
  factory.py start PDS-009          create branch feature/PDS-009-... from origin/develop, ticket -> In Progress
  factory.py claim PDS-009 [PDS-010 ...] [--force]  transfer ticket(s) + task(s) to me on a claim/... branch (small PR)
  factory.py ship [PDS-009] [-m MSG]  show the changes, ASK YOU, then commit + push, ticket -> In Review;
                                    then ASK YOU whether to open the PR (auto global-changes summary + checklist)
  factory.py done PDS-009           another teammate confirms a merged ticket (normally detected from git)
  factory.py dashboard [--build]    live board at http://127.0.0.1:8765 (or write a standalone HTML file)
"""
import argparse
import json
import pathlib
import re
import sys
import time

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import gitx  # noqa: E402
import shipping  # noqa: E402
import tickets as tk  # noqa: E402
from budget import Budget  # noqa: E402
from tools import ROOT, TOOLS, can_run, can_write, clip, run_cmd, safe_path  # noqa: E402

CFG = yaml.safe_load((ROOT / "factory.yaml").read_text())
BOARD = ROOT / "board"
STATE_D, APPR, STATUS_F, HAND = BOARD / "state", BOARD / "approvals", BOARD / "status.md", BOARD / "handoffs"
ME = None  # set in main()
_T: dict = {}
_MERGED: dict | None = None
GUARD_MODE = (CFG.get("guard") or {}).get("mode", "smart")  # strict | smart | warn



# ---------- loading ----------
def tasks() -> list[dict]:
    ts = yaml.safe_load((BOARD / "backlog.yaml").read_text())["tasks"]
    _T.clear(); _T.update({t["id"]: t for t in ts})
    return ts


def state() -> dict:
    """One JSON file per task (each task has ONE owner) -> git never sees concurrent edits of the same file."""
    return {f.stem: json.loads(f.read_text()) for f in sorted(STATE_D.glob("*.json"))} if STATE_D.exists() else {}


def save_state(s: dict):
    STATE_D.mkdir(parents=True, exist_ok=True)
    for tid, v in s.items():
        txt = json.dumps(v, indent=1, sort_keys=True) + "\n"
        f = STATE_D / f"{tid}.json"
        if not f.exists() or f.read_text() != txt:
            f.write_text(txt)


def approved(tid) -> bool:
    """One approval from any listed approver, or the task's ticket PR already merged into base."""
    ap = _T.get(tid, {}).get("approvers", [])
    if not ap:
        return False
    if any((APPR / f"{tid}.{u}").exists() for u in ap):
        return True
    global _MERGED
    if _MERGED is None:
        _MERGED = tk.merged_keys()
    t = ticket_of(tid)
    return bool(t and t["key"] in _MERGED)


def st(s, tid):
    v = s.get(tid, {}).get("status", "todo")
    return "done" if v == "needs_approval" and approved(tid) else v


def owner(tid) -> str:
    return _T[tid].get("owner", "?")


def ready(ts, s):
    done = lambda d: st(s, d) == "done"
    return [t for t in ts if st(s, t["id"]) == "todo" and all(done(d) for d in t["deps"])]


AGENT_TIER = {
    "architect": "strong",
    "planner": "cheap", "doc-writer": "cheap", "evaluator": "cheap", "reviewer": "cheap",
    "app-builder": "default", "ml-engineer": "default", "pipeline-engineer": "default",
    "remediation-engineer": "default", "policy-engineer": "default", "dashboard-dev": "default",
}


def agent_def(name: str) -> tuple[str, str]:
    raw = (ROOT / ".opencode" / "agents" / f"{name}.md").read_text()
    m = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
    meta = yaml.safe_load(m.group(1))
    return AGENT_TIER.get(meta.get("model"), AGENT_TIER.get(name, "default")), m.group(2).strip()


def model_for(task) -> str:
    tier = task.get("model") or agent_def(task["agent"])[0]
    return CFG["models"][tier]


# ---------- context pack (the main token lever) ----------
def read_input(rel: str) -> str:
    p = safe_path(rel)
    if not p.exists():
        return f"[missing: {rel}]"
    return clip(p.read_text(errors="replace"), CFG["context"]["max_chars_per_file"])


def system_blocks(task):
    """Static prefix: identical across all tasks of an agent -> prompt-cache hit."""
    text = (ROOT / "AGENTS.md").read_text() + "\n\n# ROLE\n" + agent_def(task["agent"])[1]
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def task_message(task, s, feedback: str | None = None) -> str:
    parts = [f"TASK {task['id']}: {task['title']}",
             f"WRITE ONLY: {task['outputs']}", f"MUST EXIST: {task['deliverables']}",
             f"GATE (run by factory after you finish): {task.get('gate') or 'none'}"]
    for d in task["deps"]:  # dependencies contribute their <=120-word handoff, not their files
        hp = HAND / f"{d}.md"
        if hp.exists():
            parts.append(f"HANDOFF {d}: {hp.read_text().strip()}")
    for rel in task["inputs"]:
        parts.append(f"=== {rel} ===\n{read_input(rel)}")
    if feedback:
        parts.append(f"PREVIOUS ATTEMPT FAILED GATE. Fix only this:\n{feedback}")
    return "\n\n".join(parts)


def prune(messages, keep: int):
    """Replace old tool results with a stub so history does not grow quadratically."""
    idx = [i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], list)]
    for i in idx[:-keep] if keep else idx:
        for blk in messages[i]["content"]:
            if blk.get("type") == "tool_result" and len(str(blk["content"])) > 120:
                blk["content"] = "[pruned]"


# ---------- agent loop ----------
def run_attempt(client, task, model, budget: Budget, s, feedback=None):
    system, msgs = system_blocks(task), [{"role": "user", "content": task_message(task, s, feedback)}]
    outcome = {"status": "blocked", "handoff": "no finish call"}
    for _ in range(CFG["budgets"]["max_turns"]):
        if budget.task_exceeded or budget.run_exceeded:
            outcome["handoff"] = "token budget exhausted"
            break
        r = client.messages.create(model=model, max_tokens=CFG["budgets"]["max_output_per_turn"],
                                   system=system, tools=TOOLS, messages=msgs)
        budget.add(r.usage)
        msgs.append({"role": "assistant", "content": r.content})
        uses = [b for b in r.content if b.type == "tool_use"]
        if not uses:
            break
        results, finished = [], False
        for u in uses:
            out = handle_tool(u, task)
            if u.name == "finish":
                outcome, finished = {"status": u.input.get("status", "blocked"),
                                     "handoff": u.input.get("handoff", "")}, True
            results.append({"type": "tool_result", "tool_use_id": u.id, "content": out})
        msgs.append({"role": "user", "content": results})
        prune(msgs, CFG["context"]["keep_recent_turns"])
        if finished:
            break
    return outcome


def handle_tool(u, task) -> str:
    a, lim = u.input, CFG["context"]["tool_result_chars"]
    try:
        if u.name == "read_file":
            return clip(safe_path(a["path"]).read_text(errors="replace"), lim)
        if u.name == "write_file":
            if not can_write(a["path"], task["outputs"]):
                return f"DENIED: {a['path']} not in outputs {task['outputs']}"
            p = safe_path(a["path"]); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(a["content"])
            return f"ok {len(a['content'])}B"
        if u.name == "run":
            if not can_run(a["cmd"], CFG["agent_allowed_commands"]):
                return "DENIED: command not allowlisted"
            code, out = run_cmd(a["cmd"])
            return clip(f"exit={code}\n{out}", lim)
        if u.name == "finish":
            return "ok"
    except Exception as e:  # keep the loop alive, cheaply
        return f"ERROR: {e}"
    return "unknown tool"


# ---------- deterministic gates (zero tokens) ----------
def run_gates(task) -> tuple[str, str]:
    """-> (ok|fail|unverified, log). Missing tool = unverified, not a retry (retries cost tokens)."""
    miss = [d for d in task["deliverables"] if not safe_path(d).exists()]
    if miss:
        return "fail", f"missing deliverables: {miss}"
    unverified = False
    for g in task.get("gate") or []:
        code, out = run_cmd(g, CFG["gate_timeout_s"])
        if code == 127:
            unverified = True
        elif code != 0:
            return "fail", clip(f"$ {g}\n{out}", 1500)
    return ("unverified" if unverified else "ok"), ""


# ---------- git: one branch per ticket, never touch develop/main. Commit + push = human decision (`ship`) ----------
def use_git(a=None) -> bool:
    return (ROOT / ".git").exists() and not getattr(a, "no_git", False)


def pathspecs(task) -> list[str]:
    ps = {"board"}
    for g in task["outputs"] + task["deliverables"]:
        ps.add(g.split("*")[0].rstrip("/") or ".")
    return sorted(ps)


def ticket_of(tid):
    return next((t for t in tk.load()[1] if t.get("task") == tid), None)


def git_begin(task):
    t = ticket_of(task["id"])
    if t:
        shipping.start(t["key"], ME, force=True)  # dependencies were already checked on the task level


def git_end(task, status):
    t = ticket_of(task["id"])
    if t:
        print(f"  work stays UNCOMMITTED on its branch. Review it, then: python orchestrator/factory.py ship {t['key']}")


def snapshot():
    try:
        import dashboard
        dashboard.write_snapshot(ME)
    except Exception as e:  # the dashboard must never break a factory command
        print(f"  (dashboard snapshot skipped: {e})")


# ---------- one task ----------
def execute(client, task, s, budget: Budget, git=False):
    budget.reset_task(task.get("budget", CFG["budgets"]["default_task"]))
    if git:
        git_begin(task)
    first = model_for(task)
    plan = [first] * (1 + CFG["retries"]["same_model"])
    if first != CFG["models"]["strong"]:
        plan += [CFG["models"]["strong"]] * CFG["retries"]["escalate"]
    feedback, gate, outcome = None, "fail", {"handoff": ""}
    for n, model in enumerate(plan, 1):
        outcome = run_attempt(client, task, model, budget, s, feedback)
        if outcome["status"] == "blocked" or budget.run_exceeded:
            break
        gate, feedback = run_gates(task)
        if gate != "fail" or budget.task_exceeded:
            break
    status = "done" if outcome["status"] == "done" and gate in ("ok", "unverified") else "blocked"
    if status == "done" and task.get("approvers"):
        status = "needs_approval"
    HAND.mkdir(parents=True, exist_ok=True)
    (HAND / f"{task['id']}.md").write_text(clip(outcome["handoff"], 900))
    entry = {"task": task["id"], "by": ME, "status": status, "gate": gate, "attempts": n, "model": model,
             "weighted": round(budget.task_spent), "raw": budget.raw, "ts": int(time.time())}
    with (BOARD / f"ledger-{ME}.jsonl").open("a") as f:
        f.write(json.dumps(entry) + "\n")
    s[task["id"]] = {"status": status, "gate": gate, "weighted": entry["weighted"], "attempts": n, "owner": ME}
    save_state(s)
    if git:
        t = ticket_of(task["id"])
        if status == "blocked" and t:
            shipping.mark_blocked(t["key"], ME, "factory run blocked: " + outcome["handoff"][:160])
        elif status != "blocked":
            git_end(task, status)
    return status


# ---------- views ----------
def wait_on(t, s):
    unmet = [d for d in t["deps"] if st(s, d) != "done"]
    others = sorted({owner(d) for d in unmet if owner(d) != t["owner"]})
    return ("WAIT:" + "+".join(others)) if others else "TODO"


def render_status(ts, s, mine=False):
    rd = {t["id"] for t in ready(ts, s)}
    lines = ["# Factory status (generated, untracked; run `git pull` first)", ""]
    for t in ts:
        if mine and not can_edit(t, ME):
            continue
        v = st(s, t["id"])
        tag = "READY" if t["id"] in rd else (wait_on(t, s) if v == "todo" else v.upper())
        mark = {"done": "x", "needs_approval": "?", "blocked": "!"}.get(v, " ")
        lines.append(f"- [{mark}] {t['id']} {t['owner'][:4]:<4} {t['agent']:<22} {tag:<14} {t['title'][:70]}")
    spent = sum(v.get("weighted", 0) for v in s.values())
    lines += ["", f"Weighted tokens spent (team): {spent:,}"]
    out = "\n".join(lines)
    STATUS_F.write_text(out + "\n")
    return out


def graph_errors(ts) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    ids = [t["id"] for t in ts]
    if len(ids) != len(set(ids)):
        errs.append("duplicate task ids")
    team = set(CFG["team"])
    pre = lambda g: g.split("*")[0]
    for t in ts:
        i = t["id"]
        if t.get("owner") not in team:
            errs.append(f"{i}: owner must be one of {sorted(team)}")
        if t.get("helpers") is not None and not isinstance(t["helpers"], list):
            errs.append(f"{i}: helpers must be a list of team ids")
        for h in helpers_of(t):
            if h not in team:
                errs.append(f"{i}: helper '{h}' must be one of {sorted(team)}")
            elif h == t.get("owner"):
                errs.append(f"{i}: helper '{h}' is already the owner")
        for d in t["deps"]:
            if d not in ids:
                errs.append(f"{i}: unknown dep {d}")
        if not (ROOT / ".opencode" / "agents" / f"{t['agent']}.md").exists():
            errs.append(f"{i}: unknown agent {t['agent']}")
        for d in t["deliverables"]:
            if not can_write(d, t["outputs"]):
                errs.append(f"{i}: deliverable {d} not covered by outputs")
        for u in t.get("approvers", []):
            if u not in team:
                errs.append(f"{i}: unknown approver {u}")
        if not t.get("gate"):
            warns.append(f"{i}: no gate (output unverified)")
    people = {t["id"]: {t["owner"], *helpers_of(t)} for t in ts}
    for a in ts:  # different owners may overlap only on shared tasks (same owner, or a helper links them)
        for b in ts:
            if a["id"] < b["id"] and a["owner"] != b["owner"] and not (people[a["id"]] & people[b["id"]]):
                for ga in a["outputs"]:
                    for gb in b["outputs"]:
                        if pre(ga).startswith(pre(gb)) or pre(gb).startswith(pre(ga)):
                            errs.append(f"OWNERSHIP CONFLICT {a['id']}({a['owner']}) {ga}  <->  {b['id']}({b['owner']}) {gb}")
    seen, stack = set(), set()
    by = {t["id"]: t for t in ts}

    def dfs(n):
        if n in stack:
            errs.append(f"dependency cycle at {n}"); return
        if n in seen or n not in by:
            return
        seen.add(n); stack.add(n)
        for d in by[n]["deps"]:
            dfs(d)
        stack.discard(n)
    for i in ids:
        dfs(i)
    return errs, warns


def cmd_check(ts):
    errs, warns = graph_errors(ts)
    errs += tk.validate(ts)
    for w in warns:
        print("warn:", w)
    for e in errs:
        print("ERROR:", e)
    print("backlog OK" if not errs else f"{len(errs)} error(s)")
    sys.exit(1 if errs else 0)


def cmd_plan(ts, s):
    for who in CFG["team"]:
        mine = [t for t in ts if t["owner"] == who]
        helping = [t["id"] for t in ts if who in helpers_of(t)]
        print(f"\n{who} ({CFG['team'][who]['name']}): {len(mine)} tasks, budget {sum(t.get('budget', 0) for t in mine):,} wtok")
        for t in mine:
            print(f"  {t['id']} {t['phase']:<16} {t['title'][:64]}")
        if helping:
            print(f"  helper on: {', '.join(helping)}")
    print("\nCross-person dependencies (sync points):")
    for t in ts:
        for d in t["deps"]:
            if owner(d) != t["owner"]:
                print(f"  {d}({owner(d)}) -> {t['id']}({t['owner']})")


# ---------- run ----------
def cmd_run(a, ts, s):
    by = {t["id"]: t for t in ts}
    if a.task:
        t = by.get(a.task) or sys.exit(f"unknown task {a.task}")
        if not can_edit(t, ME):
            sys.exit(f"{a.task} belongs to {t['owner']}, not {ME}. Ask them to run it, or claim the ticket "
                     f"(factory.py claim) / add yourself as helper in board/backlog.yaml.")
        if st(s, a.task) == "done":
            sys.exit("already done (use reset)")
        unmet = [d for d in t["deps"] if st(s, d) != "done"]
        if unmet:
            sys.exit(f"dependencies not done: {unmet}. `git pull` to fetch your teammates' state, or wait.")
        todo = [t]
    else:
        todo = [t for t in ready(ts, s) if can_edit(t, ME)][: a.limit]
    if todo and use_git(a) and len(todo) > 1 and not a.dry_run:
        print("git automation: one ticket per run (ship it before the next one). Running only", todo[0]["id"])
        todo = todo[:1]
    if not todo:
        print("nothing ready for you"); print(render_status(ts, s, mine=True)); return
    if a.dry_run:
        for t in todo:
            ctx = len(system_blocks(t)[0]["text"]) + len(task_message(t, s))
            print(f"{t['id']} {t['agent']:<20} model={model_for(t):<18} ctx~{ctx // 4:>6} tok  budget={t.get('budget')}")
        return
    from anthropic import Anthropic
    client, git = Anthropic(), use_git(a)
    budget = Budget(task_cap=0, run_cap=CFG["budgets"]["run_total"])
    for t in todo:
        if budget.run_exceeded:
            print("run budget reached"); break
        res = execute(client, t, s, budget, git)
        print(f"{t['id']} -> {res}  ({round(budget.task_spent):,} wtok)")
        if res != "done":
            if res == "needs_approval":
                print(f"any one of {t['approvers']} can review and run: factory.py approve {t['id']}")
            break  # stop the chain on anything but success
    render_status(ts, s, mine=True)


def helpers_of(t) -> list:
    h = t.get("helpers") or []
    return h if isinstance(h, list) else []


def can_edit(t, me) -> bool:
    """True if `me` is the task owner or one of its declared helpers."""
    return me == t["owner"] or me in helpers_of(t)


def violations(files, me, ts) -> list[str]:
    """Files covered by another teammate's outputs and not editable by me (strict ownership check)."""
    import fnmatch
    hit = lambda f, ok: any(fnmatch.fnmatch(f, g) for t in ts if ok(t) for g in t["outputs"])
    return [f for f in files if not hit(f, lambda t: can_edit(t, me)) and hit(f, lambda t: not can_edit(t, me))]


def classify(files, me, ts, is_new=lambda p: False, mode=None) -> tuple[list[str], list[str]]:
    """-> (violations, warnings). strict: any other-owner file fails. smart: only existing other-owner files fail,
    new files warn. warn: everything is a warning, nothing fails."""
    other = violations(files, me, ts)
    mode = mode or GUARD_MODE
    if mode == "strict":
        return other, []
    if mode == "warn":
        return [], other
    return [f for f in other if not is_new(f)], [f for f in other if is_new(f)]


def cmd_tickets(a):
    who = tk.resolve_user(a.user) if a.user else (ME if a.mine else None)
    if (a.user or a.mine) and not who:
        sys.exit(f"who? use --user {'|'.join(CFG['team'])}, or set your identity for --mine")
    lab = dict(tk.STATUSES)
    for v in tk.build_board(ME)["tickets"]:
        if (who and v["assignee"] != who) or (a.status and v["status"] != a.status):
            continue
        wait = "  waits on " + ",".join(w["key"] for w in v["waiting_on"]) if v["waiting_on"] and v["status"] == "todo" else ""
        print(f"{v['key']}  {CFG['team'][v['assignee']]['display']:<8} {lab[v['status']]:<12} {v['priority']:<8} {v['title'][:62]}{wait}")


def cmd_guard(a, ts):
    """PR guard: files covered by another teammate's task outputs. strict: all fail. smart: new files only warn."""
    me = ME or next((k for k, v in CFG["team"].items() if a.actor and v.get("github") == a.actor), None)
    if not me:
        print(f"guard: actor '{a.actor}' not in team.github, skipping"); return
    code, out = run_cmd(f"git diff --name-status {a.base}...HEAD")
    if code != 0:
        sys.exit(f"git diff failed: {out.strip()[:200]}")
    status = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[-1]:
            status[parts[-1]] = parts[0][:1]  # A=added, M=modified, D=deleted, R=renamed (new path)
    files = list(status)
    new = {f for f, s in status.items() if s == "A"}
    bad, warns = classify(files, me, ts, is_new=lambda p: p in new)
    if any(f.startswith("contracts/") for f in files):
        print("note: contracts/ changed -> needs approval from ALL team members")
    for f in warns:
        print(f"WARN: {f} is a new file in another teammate's area (guard mode={GUARD_MODE}: allowed, coordinate in review)")
    for f in bad:
        print(f"VIOLATION: {f} belongs to another teammate")
    print(f"guard({me}, mode={GUARD_MODE}): {len(files)} files, {len(bad)} violation(s), {len(warns)} warning(s)")
    sys.exit(1 if bad else 0)


def cmd_report():
    rows = [json.loads(x) for f in sorted(BOARD.glob("ledger-*.jsonl")) for x in f.read_text().splitlines()]
    if not rows:
        print("no runs yet"); return
    for who in sorted({r["by"] for r in rows}):
        w = [r for r in rows if r["by"] == who]
        print(f"{who}: runs={len(w)} weighted={sum(r['weighted'] for r in w):,}")
    for r in sorted(rows, key=lambda r: -r["weighted"])[:8]:
        print(f"  {r['task']} {r['by']:<9} {r['status']:<14} attempts={r['attempts']} {r['weighted']:>8,} wtok {r['model']}")


def who_am_i(a) -> str | None:
    f = ROOT / ".factory-user"
    me = a.me or __import__("os").environ.get("FACTORY_USER") or (f.read_text().strip() if f.exists() else None)
    if me and not tk.resolve_user(me):
        sys.exit(f"unknown user '{me}'. Valid: {[v.get('display') for v in CFG['team'].values()]}")
    return tk.resolve_user(me)


def main():
    global ME
    p = argparse.ArgumentParser()
    p.add_argument("--me")
    sp = p.add_subparsers(dest="c", required=True)
    sp.add_parser("report"); sp.add_parser("check"); sp.add_parser("plan")
    g = sp.add_parser("guard"); g.add_argument("--base", default=f"{tk.REMOTE}/{tk.BASE}"); g.add_argument("--actor")
    sp.add_parser("status").add_argument("--mine", action="store_true")
    r = sp.add_parser("run"); r.add_argument("--task"); r.add_argument("--limit", type=int, default=1)
    r.add_argument("--all", action="store_true"); r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-git", action="store_true")
    tl = sp.add_parser("tickets"); tl.add_argument("--mine", action="store_true"); tl.add_argument("--user"); tl.add_argument("--status")
    stt = sp.add_parser("start"); stt.add_argument("key"); stt.add_argument("--force", action="store_true")
    cl = sp.add_parser("claim"); cl.add_argument("keys", nargs="+"); cl.add_argument("--force", action="store_true")
    sh = sp.add_parser("ship"); sh.add_argument("key", nargs="?"); sh.add_argument("-m", "--message")
    sp.add_parser("done").add_argument("key")
    d = sp.add_parser("dashboard"); d.add_argument("--port", type=int); d.add_argument("--no-open", action="store_true")
    d.add_argument("--build", action="store_true", help="write board/dashboard.html (standalone snapshot) and exit")
    for n in ("approve", "reset"):
        sp.add_parser(n).add_argument("id")
    a = p.parse_args()
    ME = who_am_i(a)
    ts, s = tasks(), state()
    if a.c in ("run", "approve", "reset", "start", "claim", "ship", "done") and not ME:
        sys.exit(f"who are you? use --me {'|'.join(CFG['team'])}, export FACTORY_USER, or `echo {next(iter(CFG['team']))} > .factory-user`")
    if a.c == "status":
        print(render_status(ts, s, mine=a.mine and bool(ME)))
    elif a.c == "check":
        cmd_check(ts)
    elif a.c == "plan":
        cmd_plan(ts, s)
    elif a.c == "guard":
        cmd_guard(a, ts)
    elif a.c == "report":
        cmd_report()
    elif a.c == "run":
        if a.all:
            a.limit = len(ts)
        cmd_run(a, ts, s)
    elif a.c == "tickets":
        cmd_tickets(a)
    elif a.c == "start":
        shipping.start(a.key, ME, a.force); snapshot()
    elif a.c == "claim":
        shipping.claim(a.keys, ME, a.force, lambda: graph_errors(tasks())[0] + tk.validate(tasks())); snapshot()
    elif a.c == "ship":
        def ship_check(files):
            xy = {p: x for x, p in gitx.porcelain()}
            return classify(files, ME, ts, is_new=lambda p: xy.get(p) == "??")
        if shipping.ship(a.key, ME, lambda t: pathspecs(_T[t["task"]]) if t.get("task") else None,
                         ship_check, lambda t: st(s, t["task"]) if t.get("task") else None, a.message):
            snapshot()
    elif a.c == "done":
        shipping.done(a.key, ME); snapshot()
    elif a.c == "dashboard":
        import dashboard
        dashboard.main(a, ME)
    elif a.c == "approve":
        t = _T.get(a.id) or sys.exit("unknown task")
        if ME not in t.get("approvers", []):
            sys.exit(f"{ME} is not an approver of {a.id}")
        if st(s, a.id) not in ("needs_approval", "done"):
            sys.exit("task is not waiting for approval")
        APPR.mkdir(parents=True, exist_ok=True); (APPR / f"{a.id}.{ME}").write_text("ok\n")
        print(f"approved by {ME}; task DONE (one approval is enough)")
        t_ = ticket_of(a.id)
        if t_ and approved(a.id):
            tk.set_status(t_, "done", ME, "approved by " + ME); snapshot()
        print(render_status(ts, s))
    elif a.c == "reset":
        if not can_edit(_T[a.id], ME):
            sys.exit("only the owner or a helper can reset a task")
        (STATE_D / f"{a.id}.json").unlink(missing_ok=True)
        for f in APPR.glob(f"{a.id}.*"):
            f.unlink()
        t_ = ticket_of(a.id)
        if t_ and tk.current(t_).get("status"):
            tk.set_status(t_, "todo", ME, "task reset", blocked=False); snapshot()
        print(render_status(ts, state()))


if __name__ == "__main__":
    main()
