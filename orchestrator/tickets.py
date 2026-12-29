"""Tickets = Jira-like layer on top of backlog tasks.
Definitions: board/tickets.yaml (shared, changed by PR). Status: board/tickets-state/<KEY>.json (one file per ticket,
written only by the factory, so git never merges teammates' edits). The board view merges the local files with the
states found on every local/remote branch, so a teammate's `ship` shows up as soon as the branch is fetched."""
import datetime as dt
import json
import re

import yaml

import gitx
from tools import ROOT

CFG = yaml.safe_load((ROOT / "factory.yaml").read_text())
BOARD = ROOT / "board"
STATE_D = BOARD / "tickets-state"
STATUSES = [("todo", "To Do"), ("in_progress", "In Progress"), ("in_review", "In Review"), ("done", "Done")]
PRIORITIES = ["Highest", "High", "Medium", "Low"]
G = CFG.get("git", {})
REMOTE, BASE, PREFIX = G.get("remote", "origin"), G.get("base", "develop"), G.get("branch_prefix", "feature")
KEY_RE = re.compile(r"^PDS-\d{3}$")
_BLOBS: dict = {}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_user(name: str | None) -> str | None:
    if not name:
        return None
    n = name.strip().lower()
    for uid, v in CFG["team"].items():
        if n == uid or n in [a.lower() for a in v.get("aliases", [])] or n == v.get("display", "").lower():
            return uid
    return None


def load() -> tuple[dict, list[dict]]:
    """-> (epics, tickets). Each ticket gets `deps` = tickets of its task's deps + explicit `depends`."""
    raw = yaml.safe_load((BOARD / "tickets.yaml").read_text())
    backlog = {t["id"]: t for t in yaml.safe_load((BOARD / "backlog.yaml").read_text())["tasks"]}
    key_of = {t["task"]: t["key"] for t in raw["tickets"] if t.get("task")}
    for t in raw["tickets"]:
        bt = backlog.get(t.get("task"))
        deps = [key_of[d] for d in (bt or {}).get("deps", []) if d in key_of] + list(t.get("depends", []))
        t["deps"] = sorted(set(deps))
        t["agent"] = bt["agent"] if bt else None
        t["deliverables"] = bt["deliverables"] if bt else []
        h = (bt or {}).get("helpers") or []
        t["helpers"] = h if isinstance(h, list) else []
    return raw["epics"], raw["tickets"]


def slug(title: str, n: int = 5) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    return "-".join(words[:n]) or "work"


def branch_for(t: dict) -> str:
    return f"{PREFIX}/{t['key']}-{slug(t['title'])}"


# ---------- state files ----------
def read_local() -> dict:
    out = {}
    for f in sorted(STATE_D.glob("*.json")) if STATE_D.exists() else []:
        try:
            out[f.stem] = json.loads(f.read_text())
        except ValueError:
            pass
    return out


def write_state(rec: dict):
    STATE_D.mkdir(parents=True, exist_ok=True)
    (STATE_D / f"{rec['key']}.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")


def current(t: dict) -> dict:
    """Newest known state of a ticket (local files + all branches)."""
    return effective_states().get(t["key"]) or {"key": t["key"], "status": "todo", "history": [], "updated_at": ""}


def set_status(t: dict, to: str, by: str, note: str = "", **extra) -> dict:
    cur = effective_states().get(t["key"]) or {"key": t["key"], "history": []}
    ts = now()
    rec = {k: v for k, v in cur.items() if k != "source"}
    rec["history"] = list(cur.get("history", [])) + [{"at": ts, "by": by, "from": cur.get("status", "todo"), "to": to, "note": note}]
    rec.update(extra, key=t["key"], status=to, updated_at=ts, by=by, assignee=t["assignee"], note=note)
    rec.setdefault("branch", branch_for(t))
    write_state(rec)
    return rec


def remote_states() -> dict:
    """Ticket states stored on every local and remote branch (cached per blob)."""
    best: dict = {}
    if not gitx.has_git():
        return best
    refs = [r for r in gitx.out("for-each-ref", "--format=%(refname:short)", "refs/heads", f"refs/remotes/{REMOTE}").split()
            if not r.endswith("/HEAD") and not r.startswith(f"{REMOTE}/pr/")]
    for ref in refs:
        for line in gitx.out("ls-tree", "-r", ref, "--", "board/tickets-state").splitlines():
            meta, _, path = line.partition("\t")
            sha = meta.split()[-1]
            if sha not in _BLOBS:
                try:
                    _BLOBS[sha] = json.loads(gitx.git("cat-file", "blob", sha)[1])
                except ValueError:
                    _BLOBS[sha] = None
            rec = _BLOBS[sha]
            if rec and rec.get("key") and rec.get("updated_at", "") > best.get(rec["key"], ({}, ""))[0].get("updated_at", ""):
                best[rec["key"]] = (rec, ref)
    return best


def _base_ref() -> str | None:
    return f"{REMOTE}/{BASE}" if gitx.ref_exists(f"{REMOTE}/{BASE}") else (BASE if gitx.ref_exists(BASE) else None)


def merged_keys() -> dict:
    """Tickets whose work already landed on origin/<base> (merge commit or squash). key -> merge date."""
    ref = _base_ref()
    found: dict = {}
    if not ref:
        return found
    for rec in gitx.out("log", ref, "-n", "400", "--format=%cI%x1f%s%x1f%b%x1e").split("\x1e"):
        parts = rec.strip("\n").split("\x1f")  # not .strip(): Python treats \x1f as whitespace
        if len(parts) < 3:
            continue
        text = parts[1] + "\n" + parts[2]
        keys = set(re.findall(r"^[*\s-]*(PDS-\d{3}):", text, re.M)) | set(re.findall(rf"{re.escape(PREFIX)}/(PDS-\d{{3}})-", text))
        for k in keys:
            found.setdefault(k, parts[0])
    return found


def parse_pr_commit(subject: str, body: str = "") -> tuple[str | None, list[str], int | None]:
    """Merge/squash commit on base -> (head branch, ticket keys, PR number)."""
    m = re.match(r"Merge pull request #(\d+) from \S+?/(.+?)\s*$", subject)
    if m:
        br = m.group(2).strip()
        keys = sorted(set(re.findall(r"PDS-\d{3}", subject + "\n" + body)))
        return br, keys, int(m.group(1))
    m = re.search(r"\(#(\d+)\)\s*$", subject)
    if m:
        return None, sorted(set(re.findall(r"PDS-\d{3}", subject))), int(m.group(1))
    return None, [], None


def merged_prs() -> dict:
    """PR numbers found in merge/squash commits on origin/<base>: {'branch': {br: n}, 'key': {KEY: n}}."""
    out: dict = {"branch": {}, "key": {}}
    ref = _base_ref()
    if not ref:
        return out
    for rec in gitx.out("log", ref, "-n", "400", "--format=%s%x1f%b%x1e").split("\x1e"):
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 2:
            continue
        br, keys, num = parse_pr_commit(parts[0], parts[1])
        if not num:
            continue
        if br:
            out["branch"].setdefault(br, num)
        for k in keys:
            out["key"].setdefault(k, num)
    return out


def pr_refs() -> dict:
    """commit sha -> PR number from refs/remotes/<remote>/pr/* (fetched by the live dashboard)."""
    found: dict = {}
    if not gitx.has_git():
        return found
    for line in gitx.out("for-each-ref", "--format=%(refname:short) %(objectname)", f"refs/remotes/{REMOTE}/pr").splitlines():
        name, _, sha = line.partition(" ")
        m = re.search(r"/pr/(\d+)$", name)
        if m and sha:
            n = int(m.group(1))
            if sha not in found or n < found[sha]:
                found[sha] = n
    return found


def effective_states() -> dict:
    best = {k: dict(v, source="local") for k, v in read_local().items()}
    for k, (rec, ref) in remote_states().items():
        if rec.get("updated_at", "") > best.get(k, {}).get("updated_at", ""):
            best[k] = dict(rec, source=ref)
    return best


# ---------- board view (what the dashboard shows) ----------
def build_board(me: str | None = None) -> dict:
    epics, tickets = load()
    states, merged = effective_states(), merged_keys()
    prs, pr_by_sha = merged_prs(), pr_refs()
    base_url = gitx.repo_url(gitx.remote_url(REMOTE))
    ledger = _ledger()
    by_key, view, events = {t["key"]: t for t in tickets}, [], []
    for t in tickets:
        s = states.get(t["key"], {})
        status, hist = s.get("status", "todo"), list(s.get("history", []))
        if status == "in_review" and t["key"] in merged:
            status = "done"
            hist.append({"at": merged[t["key"]], "by": "git", "from": "in_review", "to": "done", "note": f"merged into {BASE}"})
        branch, has_branch = s.get("branch") or branch_for(t), bool(s.get("status"))
        pr_num = prs["branch"].get(branch) or prs["key"].get(t["key"])
        if not pr_num and has_branch and pr_by_sha:
            sha = gitx.out("rev-parse", "--verify", "--quiet", f"{REMOTE}/{branch}")
            pr_num = pr_by_sha.get(sha) if sha else None
        view.append({**{k: t[k] for k in ("key", "title", "description", "assignee", "priority", "points", "labels", "phase", "task", "agent", "deliverables", "deps")},
                     "acceptance": t.get("acceptance", []), "epic": epics.get(t["phase"], t["phase"]), "status": status,
                     "blocked": bool(s.get("blocked")) and status == "in_progress", "note": s.get("note", ""),
                     "branch": branch, "has_branch": has_branch, "updated_at": s.get("updated_at", ""),
                     "source": s.get("source", ""), "history": hist, "tokens": ledger.get(t.get("task"), 0),
                     "pr_num": pr_num,
                     "pr_url": gitx.pr_link(base_url, pr_num) if base_url and pr_num else None,
                     "pulls_url": gitx.pulls_link(base_url, branch) if base_url and has_branch else None,
                     "compare_url": gitx.compare_link(base_url, BASE, branch) if base_url and has_branch else None})
        events += [dict(e, key=t["key"]) for e in hist]
    st = {v["key"]: v["status"] for v in view}
    for v in view:
        v["waiting_on"] = [{"key": d, "assignee": by_key[d]["assignee"]} for d in v["deps"] if st[d] != "done"]
    team = {u: {"name": c["name"], "display": c.get("display", u), "color": c.get("color", "#2f5bff"),
                "initials": "".join(w[0] for w in c.get("display", u).split()[:2]).upper()} for u, c in CFG["team"].items()}
    ep = [{"id": k, "label": lab, "total": sum(v["phase"] == k for v in view), "done": sum(v["phase"] == k and v["status"] == "done" for v in view)} for k, lab in epics.items()]
    return {"project": CFG.get("project", ""), "generated_at": now(), "me": me, "base": BASE,
            "team": team, "statuses": [{"id": i, "label": l} for i, l in STATUSES], "epics": ep, "tickets": view,
            "activity": sorted(events, key=lambda e: e["at"], reverse=True)[:80],
            "tokens": sum(ledger.values())}


def _ledger() -> dict:
    out: dict = {}
    for f in BOARD.glob("ledger-*.jsonl"):
        for ln in f.read_text().splitlines():
            try:
                r = json.loads(ln)
                out[r["task"]] = out.get(r["task"], 0) + r.get("weighted", 0)
            except (ValueError, KeyError):
                pass
    return out


def validate(backlog: list[dict]) -> list[str]:
    """Errors for `factory.py check`."""
    errs, (epics, ts) = [], load()
    bt = {t["id"]: t for t in backlog}
    keys = [t["key"] for t in ts]
    if len(keys) != len(set(keys)):
        errs.append("tickets: duplicate keys")
    linked = [t["task"] for t in ts if t.get("task")]
    for i in set(bt) - set(linked):
        errs.append(f"tickets: backlog task {i} has no ticket")
    for i in {x for x in linked if linked.count(x) > 1}:
        errs.append(f"tickets: task {i} has more than one ticket")
    for t in ts:
        k = t["key"]
        if not KEY_RE.match(k):
            errs.append(f"{k}: key must look like PDS-001")
        if t.get("task") and t["task"] not in bt:
            errs.append(f"{k}: unknown task {t['task']}")
        elif t.get("task") and bt[t["task"]]["owner"] != t["assignee"]:
            errs.append(f"{k}: assignee {t['assignee']} differs from owner of {t['task']} ({bt[t['task']]['owner']})")
        if t["assignee"] not in CFG["team"]:
            errs.append(f"{k}: unknown assignee {t['assignee']}")
        if t["priority"] not in PRIORITIES:
            errs.append(f"{k}: priority must be one of {PRIORITIES}")
        if t["phase"] not in epics:
            errs.append(f"{k}: unknown phase {t['phase']}")
        errs += [f"{k}: unknown dependency {d}" for d in t["deps"] if d not in keys]
        for f in ("title", "description", "acceptance"):
            if not t.get(f):
                errs.append(f"{k}: missing {f}")
    return errs
