#!/usr/bin/env python3
"""Local read-only system monitor server.

Zero third-party dependencies. Uses collect.ps1 (WMI/CIM) for real-time data.
Binds to 127.0.0.1 only; never modifies system settings.
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
PS_SCRIPT = os.path.join(BASE, "collect.ps1")
INDEX = os.path.join(BASE, "index.html")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
INTERVAL = 2.0
HISTORY_MAX = 90

_lock = threading.Lock()
_state = {"snapshot": None, "history": [], "error": None, "last_ok": 0}


def collect():
    """Run the PowerShell collector and return a parsed dict."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS_SCRIPT],
        capture_output=True,
        timeout=20,
        creationflags=flags,
    )
    raw = proc.stdout.decode("utf-8-sig", errors="replace").strip()
    if proc.returncode != 0 or not raw:
        err = proc.stderr.decode("utf-8-sig", errors="replace").strip()[:500]
        raise RuntimeError(err or "empty collector output")
    return json.loads(raw)


def record(data):
    disk = data["disks"][0] if data.get("disks") else {}
    net = data["network"][0] if data.get("network") else {}
    point = {
        "ts": data.get("ts"),
        "cpu": data.get("cpu", {}).get("total", 0),
        "mem": data.get("memory", {}).get("usedPct", 0),
        "gpu3d": data.get("gpu", {}).get("total3D", 0),
        "disk": disk.get("activePct", 0),
        "netRx": net.get("rxMBps", 0),
        "netTx": net.get("txMBps", 0),
    }
    with _lock:
        _state["snapshot"] = data
        _state["error"] = None
        _state["last_ok"] = time.time()
        _state["history"].append(point)
        if len(_state["history"]) > HISTORY_MAX:
            _state["history"] = _state["history"][-HISTORY_MAX:]


def worker():
    while True:
        try:
            record(collect())
        except Exception as exc:
            with _lock:
                _state["error"] = str(exc)
        time.sleep(INTERVAL)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(INDEX, "r", encoding="utf-8") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/api/snapshot":
            with _lock:
                payload = {
                    "snapshot": _state["snapshot"],
                    "history": _state["history"],
                    "error": _state["error"],
                    "interval": INTERVAL,
                }
            return self._send(200, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")
        if path == "/api/refresh":
            try:
                record(collect())
            except Exception as exc:
                with _lock:
                    _state["error"] = str(exc)
            with _lock:
                payload = {
                    "snapshot": _state["snapshot"],
                    "history": _state["history"],
                    "error": _state["error"],
                    "interval": INTERVAL,
                }
            return self._send(200, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")
        return self._send(404, "Not found", "text/plain; charset=utf-8")


def main():
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    # Wait for first sample before serving
    for _ in range(30):
        if _state["snapshot"] is not None:
            break
        time.sleep(0.2)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"System monitor ready: http://127.0.0.1:{PORT}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
