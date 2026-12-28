"""Thin git helpers (no shell). Every function is safe to call when there is no git repo or no remote."""
import re
import subprocess

from tools import ROOT


def git(*args, timeout=60) -> tuple[int, str, str]:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", "git not installed"
    except subprocess.TimeoutExpired:
        return 124, "", "git timeout"


def out(*args) -> str:
    code, o, _ = git(*args)
    return o.strip() if code == 0 else ""


def has_git() -> bool:
    return (ROOT / ".git").exists() and git("rev-parse", "--git-dir")[0] == 0


def current_branch() -> str:
    return out("rev-parse", "--abbrev-ref", "HEAD")


def ref_exists(ref: str) -> bool:
    return git("rev-parse", "--verify", "--quiet", ref + "^{commit}")[0] == 0


def porcelain() -> list[tuple[str, str]]:
    """Working-tree changes as (XY, path). Untracked files are listed one by one."""
    code, o, _ = git("status", "--porcelain=v1", "-z", "-uall")
    if code != 0:
        return []
    items, parts, i = [], o.split("\0"), 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        xy, path = e[:2], e[3:]
        if "R" in xy or "C" in xy:
            i += 1  # skip the "from" path of a rename/copy
        items.append((xy, path))
    return items


def remote_url(remote: str) -> str:
    return out("remote", "get-url", remote)


def compare_url(remote: str, base: str, branch: str) -> str | None:
    """Link that opens the 'new pull request' page (the PR itself is always created by a human)."""
    m = re.match(r"(?:git@|ssh://git@|https?://)(?:[^/:@]+@)?([^/:]+)[/:](.+?)(?:\.git)?/?$", remote_url(remote))
    return f"https://{m.group(1)}/{m.group(2)}/compare/{base}...{branch}?expand=1" if m else None
