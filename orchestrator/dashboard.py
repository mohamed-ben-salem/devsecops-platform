"""Ticket dashboard. `factory.py dashboard` serves a live board on 127.0.0.1; every factory command that changes a
ticket also rewrites board/dashboard.html, a standalone snapshot you can open by double-click (no server needed)."""
import hashlib
import json
import pathlib
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gitx
import tickets as tk
from tools import ROOT

TEMPLATE = pathlib.Path(__file__).with_name("dashboard.html")
SNAPSHOT = ROOT / "board" / "dashboard.html"
DCFG = tk.CFG.get("dashboard", {})


def render(board: dict) -> str:
    blob = json.dumps(board, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.read_text().replace("/*__BOOT__*/null", blob, 1)


def write_snapshot(me: str | None) -> pathlib.Path:
    SNAPSHOT.write_text(render(tk.build_board(me)))
    return SNAPSHOT


class Cache:
    """Rebuilds the board every 2 s and `git fetch`es every N s, so browsers only read memory."""
    def __init__(self, me):
        self.me, self.lock, self.sync = me, threading.Lock(), {"last_fetch": None, "error": ""}
        self.board, self.etag = {}, ""
        self.refresh()

    def refresh(self):
        b = tk.build_board(self.me)
        b.update(live=True, poll=DCFG.get("poll_seconds", 3))
        key = hashlib.sha1(json.dumps({k: v for k, v in b.items() if k != "generated_at"}, sort_keys=True).encode()).hexdigest()[:16]
        with self.lock:
            b["sync"] = dict(self.sync)
            self.board, self.etag = b, f'"{key}"'

    def fetch(self):
        if not gitx.has_git() or gitx.git("remote", "get-url", tk.REMOTE)[0] != 0:
            return
        code, _, err = gitx.git("fetch", "--quiet", "--prune", tk.REMOTE, timeout=60)
        if code == 0:  # PR heads -> refs/remotes/<remote>/pr/<n>, so open PRs get their exact /pull/N link
            gitx.git("fetch", "--quiet", tk.REMOTE, f"+refs/pull/*/head:refs/remotes/{tk.REMOTE}/pr/*", timeout=60)
        self.sync = {"last_fetch": tk.now() if code == 0 else self.sync["last_fetch"], "error": "" if code == 0 else err.strip()[:200]}

    def loop(self):
        n, every = 0, DCFG.get("fetch_seconds", 20)
        while True:
            if n % max(1, every // 2) == 0:
                self.fetch()
            self.refresh()
            n += 1
            time.sleep(2)


def handler(cache: Cache):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body: bytes, ctype: str, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            with cache.lock:
                board, etag = cache.board, cache.etag
            if path == "/api/board":
                if self.headers.get("If-None-Match") == etag:
                    return self.send(304, b"", "application/json", {"ETag": etag})
                return self.send(200, json.dumps(board).encode(), "application/json", {"ETag": etag})
            if path in ("/", "/index.html"):
                return self.send(200, render(board).encode(), "text/html; charset=utf-8")
            self.send(404, b"not found", "text/plain")
    return H


def main(a, me):
    if a.build:
        print("snapshot written:", write_snapshot(me))
        return
    port = a.port or DCFG.get("port", 8765)
    cache = Cache(me)
    threading.Thread(target=cache.loop, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler(cache))  # local only, read-only
    url = f"http://127.0.0.1:{port}"
    who = me or "not set (no My tickets filter)"
    print(f"Ticket dashboard live at {url}  identity: {who}  Ctrl+C to stop")
    if not a.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
