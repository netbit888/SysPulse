# -*- coding: utf-8 -*-
"""SysPulse 数据采集与诊断层（纯标准库，复用 collect.ps1）。"""
import json
import os
import sys
import subprocess
import threading
import time
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PS_SCRIPT = os.path.join(BASE, "collect.ps1")
INDEX_HTML = os.path.join(BASE, "index.html")
HISTORY_MAX = 90


def collect_once():
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS_SCRIPT],
        capture_output=True,
        timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    raw = proc.stdout.decode("utf-8-sig", errors="replace").strip()
    if proc.returncode != 0 or not raw:
        raise RuntimeError(proc.stderr.decode("utf-8-sig", errors="replace").strip()[:300] or "empty output")
    return json.loads(raw)


class Collector:
    def __init__(self, interval=2.0, on_update=None):
        self.interval = interval
        self.on_update = on_update
        self.snapshot = None
        self.history = []
        self.error = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def refresh(self):
        try:
            data = collect_once()
            self._record(data)
        except Exception as exc:
            self.error = str(exc)

    def _record(self, data):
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
        self.snapshot = data
        self.history.append(point)
        if len(self.history) > HISTORY_MAX:
            self.history = self.history[-HISTORY_MAX:]
        self.error = None
        if self.on_update:
            self.on_update()

    def _run(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(self.interval)

    def payload(self):
        return {"snapshot": self.snapshot, "history": self.history, "error": self.error, "interval": self.interval}


def diagnose(d):
    """返回 [(level, title, detail), ...]，level in ('ok','mid','hot')。"""
    if not d:
        return [("ok", "正在采集", "等待首个系统快照…")]
    out = []
    cpu = d["cpu"]["total"]
    cores = d["cpu"]["cores"] or [{"pct": 0}]
    max_core = max(c["pct"] for c in cores)
    ram = d["memory"]["usedPct"]
    commit = d["memory"]["commitPct"]
    gpu = d["gpu"]["total3D"]
    disk = d["disks"][0] if d.get("disks") else {}
    net = d["network"][0] if d.get("network") else {}
    bw = net.get("bandwidthMBps", 0) or 0
    net_pct = ((net.get("rxMBps", 0) + net.get("txMBps", 0)) / bw) * 100 if bw else 0

    if gpu >= 85:
        out.append(("hot", "GPU 渲染瓶颈", "3D 引擎 %.0f%%。核显无独立显存，先降分辨率到 1920×1080 或降画质档。" % gpu))
    if max_core >= 90 and cpu < 65:
        out.append(("hot", "CPU 单核瓶颈", "最高单核 %.0f%% 但总占用仅 %.0f%%。游戏主线程吃单核，关后台比加线程有效。" % (max_core, cpu)))
    elif cpu >= 85:
        out.append(("hot", "CPU 全核瓶颈", "总占用 %.0f%%，检查编译、索引、杀毒或直播编码是否抢 CPU。" % cpu))
    if ram >= 85 or commit >= 90:
        out.append(("hot", "内存 / 提交压力", "物理内存 %.0f%%，提交率 %.0f%%。核显共享内存，页面交换会导致帧率抖动。" % (ram, commit)))
    if (disk.get("activePct", 0) or 0) >= 90 or (disk.get("queue", 0) or 0) >= 3:
        out.append(("mid", "磁盘 I/O 等待", "活动 %.0f%%，队列 %.1f。检查后台下载或索引服务。" % (disk.get("activePct", 0), disk.get("queue", 0))))
    if net_pct >= 70:
        out.append(("mid", "网络吞吐偏高", "占协商带宽 %.0f%%，联机时留意丢包抖动。" % net_pct))

    if not out:
        out.append(("ok", "当前无显著瓶颈", "CPU %.0f%% / 内存 %.0f%% / GPU 3D %.0f%% / 磁盘 %.0f%%。打开游戏后观察哪一项先顶到 85%%。" % (cpu, ram, gpu, disk.get("activePct", 0) or 0)))
        out.append(("mid", "结构性约束", "Radeon 核显与 CPU 共享内存，2560×1600 下上限主要由核显算力与内存带宽决定。"))
    return out


def start_detail_server(collector):
    """在 127.0.0.1 随机端口提供详细 HTML 面板。"""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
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
            p = self.path.split("?")[0]
            if p in ("/", "/index.html"):
                with open(INDEX_HTML, "r", encoding="utf-8") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if p == "/api/snapshot":
                return self._send(200, json.dumps(collector.payload(), ensure_ascii=False), "application/json; charset=utf-8")
            return self._send(404, "Not found", "text/plain; charset=utf-8")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]
