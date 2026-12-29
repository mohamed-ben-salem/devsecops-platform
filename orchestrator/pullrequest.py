"""Create a GitHub pull request (stdlib only) with a review-ready description.

`factory.py ship` calls this only after the human approved commit+push AND answered yes to the separate
"create the pull request?" prompt. The PR body shows the global changes (commits, changed files, diff
stats) and an auto-filled checklist. Token: GITHUB_TOKEN / GH_TOKEN env var, else `git credential fill`
(never printed or stored)."""
import json
import os
import subprocess
import urllib.error
import urllib.request

import gitx
import tickets as tk

STATUS = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed", "C": "copied"}


def is_github(remote: str = tk.REMOTE) -> bool:
    p = gitx.parse_remote(gitx.remote_url(remote))
    return bool(p and p[0].lower() == "github.com")


def _token(host: str = "github.com") -> str | None:
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(name, "").strip()
        if val:
            return val
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", str(gitx.ROOT), "credential", "fill"],
                           input=f"protocol=https\nhost={host}\n\n",
                           capture_output=True, text=True, timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    kv = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    return (kv.get("password") or "").strip() or None


def branch_summary(br: str, base: str = tk.BASE) -> dict:
    """Global view of what the PR contains: commits + per-file diff stat against the base branch."""
    base_ref = next((r for r in (f"{tk.REMOTE}/{base}", base) if gitx.ref_exists(r)), None)
    commits = [ln for ln in gitx.out("log", "--format=%h %s", f"{base_ref}..{br}").splitlines() if ln] if base_ref else []
    status = {}
    if base_ref:
        for ln in gitx.out("diff", "--name-status", f"{base_ref}...{br}").splitlines():
            parts = ln.split("\t")
            if len(parts) >= 2 and parts[-1]:
                status[parts[-1]] = parts[0][:1]
    files = []
    for ln in (gitx.out("diff", "--numstat", f"{base_ref}...{br}") if base_ref else "").splitlines():
        parts = ln.split("\t")
        if len(parts) < 3:
            continue
        add, dele, path = parts[0], parts[1], "\t".join(parts[2:])
        files.append({"path": path, "add": int(add) if add.isdigit() else 0,
                      "del": int(dele) if dele.isdigit() else 0,
                      "status": status.get(path, "M"), "binary": add == "-"})
    return {"commits": commits, "files": files,
            "add": sum(f["add"] for f in files), "del": sum(f["del"] for f in files)}


def in_scope(path: str, scope_paths: list | None) -> bool:
    if scope_paths is None or path.startswith("board/tickets-state/"):
        return True
    return any(path == s or path.startswith(s.rstrip("/") + "/") for s in scope_paths)


def build_body(ticket: dict, me: str, br: str, summary: dict, scope_paths: list | None,
               guard_warnings: list | None = None, task_status: str | None = None) -> str:
    """PR description: global changes at a glance + checkboxes auto-filled from verified facts."""
    key, files, commits = ticket["key"], summary.get("files", []), summary.get("commits", [])
    warnings = guard_warnings or []
    bad_scope = [f["path"] for f in files if not in_scope(f["path"], scope_paths)]
    lines = [
        f"## {key} — {ticket['title']}",
        "",
        f"**Branch:** `{br}` -> `{tk.BASE}`  ",
        f"**Author:** {me}  ",
        f"**Global diff:** {len(files)} file(s) changed, +{summary.get('add', 0)} / -{summary.get('del', 0)} lines, "
        f"{len(commits)} commit(s)",
        "",
        "### Global changes",
        "",
        "| File | Change | Diff |",
        "|---|---|---|",
    ]
    for f in files:
        diff = "binary" if f.get("binary") else f"+{f['add']} / -{f['del']}"
        lines.append(f"| `{f['path']}` | {STATUS.get(f['status'], 'modified')} | {diff} |")
    if not files:
        lines.append("| _no file changes_ | — | — |")
    if commits:
        lines += ["", "<details><summary>Commits</summary>", ""] + [f"- `{c}`" for c in commits] + ["", "</details>"]
    desc = (ticket.get("description") or "").strip()
    if desc:
        lines += ["", "<details><summary>Ticket context</summary>", "", desc, "", "</details>"]
    lines += ["", "### Checklist (auto-filled by `factory.py ship`)", ""]
    if bad_scope:
        lines.append(f"- [ ] All changed files are inside the `{key}` scope — out of scope: "
                     + ", ".join(f"`{p}`" for p in bad_scope))
    else:
        lines.append(f"- [x] All changed files are inside the `{key}` scope")
    warn_note = ("; " + str(len(warnings)) + " warning(s) for new file(s) in another area: "
                 + ", ".join(f"`{w}`" for w in warnings)) if warnings else ""
    lines.append(f"- [x] Ownership guard passed (0 violations{warn_note})")
    refs = "x" if any(key in c for c in commits) else " "
    lines.append(f"- [{refs}] Commits reference `{key}`")
    lines.append(f"- [x] Branch `{br}` pushed and ticket moved to **In Review**")
    if task_status is None:
        lines.append("- [x] Manual ticket (no factory task)")
    elif task_status in ("done", "needs_approval"):
        lines.append(f"- [x] Factory task finished (`{task_status}`)")
    else:
        lines.append(f"- [ ] Factory task finished — current status: `{task_status}`")
    lines += ["- [ ] Reviewed by a teammate", f"- [ ] Merged into `{tk.BASE}`", ""]
    return "\n".join(lines)


def create_pr(head: str, base: str, title: str, body: str) -> tuple[str | None, str | None]:
    """POST /repos/{owner}/{repo}/pulls -> (html_url, error). Never logs the token."""
    p = gitx.parse_remote(gitx.remote_url(tk.REMOTE))
    if not p:
        return None, "remote is not a GitHub URL"
    host, slug = p
    if host.lower() != "github.com":
        return None, f"unsupported host {host} (only github.com is supported)"
    tok = _token(host)
    if not tok:
        return None, "no GitHub token (set GITHUB_TOKEN or log in through the git credential helper)"
    req = urllib.request.Request(
        f"https://api.github.com/repos/{slug}/pulls",
        data=json.dumps({"title": title, "head": head, "base": base, "body": body}).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
                 "User-Agent": "pds015-factory"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r).get("html_url"), None
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode()).get("message") or e.reason
        except Exception:
            detail = str(e.reason)
        return None, f"GitHub API {e.code}: {detail}"
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"
