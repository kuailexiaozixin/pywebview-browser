"""性能基准：启动应用（dev 或冻结 exe，全新隔离数据目录）→ CDP 计时 → 输出指标。

用法:
    python tools/perf.py            # 测开发模式 (python main.py)
    python tools/perf.py --exe      # 测冻结产物 dist/.../PyWebView Browser.exe
    python tools/perf.py --json out.json
"""
import argparse
import functools
import http.server
import json
import os
import shutil
import socketserver
import ctypes
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "tools" / "site"
DATA = ROOT / "_perf_data"
CDP_PORT = 9481


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class QuietServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        pass


def start_site():
    handler = functools.partial(Quiet, directory=str(SITE))
    srv = QuietServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://localhost:{srv.server_address[1]}/index.html"


def wait_cdp(timeout=30.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=1) as r:
                if any(t.get("type") == "page" for t in json.loads(r.read())):
                    return time.time()
        except Exception:
            pass
        time.sleep(0.05)
    return None


def tree_rss_mb(root_pid: int) -> float:
    """应用进程树（exe/python + WebView2 子进程）Working Set 合计（MB）。"""
    ps = (
        "$all = Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,WorkingSetSize;"
        "$set = New-Object 'System.Collections.Generic.HashSet[int]';"
        "[void]$set.Add(" + str(root_pid) + ");"
        "$changed = $true;"
        "while ($changed) { $changed = $false; foreach ($p in $all) { "
        "if ($set.Contains([int]$p.ParentProcessId) -and -not $set.Contains([int]$p.ProcessId)) { "
        "[void]$set.Add([int]$p.ProcessId); $changed = $true } } };"
        "$sum = 0; foreach ($p in $all) { if ($set.Contains([int]$p.ProcessId)) { $sum += $p.WorkingSetSize } };"
        "[math]::Round($sum / 1MB, 1)"
    )
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=25)
        return float(out.stdout.strip().splitlines()[-1])
    except Exception:
        return -1.0


def _find_hwnd(pid: int):
    user32 = ctypes.windll.user32
    found = []
    from ctypes import wintypes

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0:
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def measure_minimized_mb(root_pid: int) -> float:
    hwnd = _find_hwnd(root_pid)
    if not hwnd:
        return -1.0
    try:
        ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        vals = []
        for _ in range(4):  # 挂起后内存逐步释放，采样 4 秒取最小值
            time.sleep(1.0)
            vals.append(tree_rss_mb(root_pid))
        vals = [v for v in vals if v > 0]
        return min(vals) if vals else -1.0
    finally:
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        time.sleep(0.4)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", action="store_true")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    shutil.rmtree(DATA, ignore_errors=True)
    DATA.mkdir()
    srv, page_url = start_site()
    env = dict(os.environ, PWB_DATA_DIR=str(DATA), PWB_CDP_PORT=str(CDP_PORT))
    if args.exe:
        cmd = [str(ROOT / "dist" / "PyWebView Browser" / "PyWebView Browser.exe")]
    else:
        cmd = [sys.executable, str(ROOT / "main.py")]
    t_launch = time.time()
    launch_ms = int(t_launch * 1000)
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t_cdp = wait_cdp()
        if t_cdp is None:
            print("[perf] CDP endpoint not ready")
            return 2
        cdp_ms = round((t_cdp - t_launch) * 1000)
        node = shutil.which("node") or "node"
        r = subprocess.run([node, str(ROOT / "tools" / "perf.mjs"), str(CDP_PORT), str(launch_ms), page_url],
                           capture_output=True, text=True, timeout=90)
        line = next((l for l in r.stdout.splitlines() if l.startswith("PERF ")), "")
        if not line:
            print("[perf] probe failed:", r.stdout[-300:], r.stderr[-300:])
            return 3
        m = json.loads(line[5:])
        m["cdp_ms"] = cdp_ms
        m["mem_mb"] = tree_rss_mb(proc.pid)
        m["mem_min_mb"] = measure_minimized_mb(proc.pid)
        order = ["cdp_ms", "ready_ms", "page_load_ms", "back_ms", "new_tab_ms", "menu_ms", "panel_ms",
                 "api_ms", "mem_mb", "mem_min_mb"]
        print(f"[perf] {'mode':<6} " + "  ".join(f"{k}={m.get(k)}" for k in order))
        if args.json:
            Path(args.json).write_text(json.dumps(m, indent=2), encoding="utf-8")
        return 0
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(0.8)
        shutil.rmtree(DATA, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
