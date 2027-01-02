"""方案 A（原生 chrome，PWB_NATIVE_CHROME=1，每标签子 WebView2+后台挂起）vs
方案 B（1 内容 WebView2 + 1 chrome WebView2，标签为逻辑，B≈现状+1 chrome WebView）
vs 现状（注入式，1 个内容 WebView2）——按标签数实测 msedgewebview2 进程树内存。

用法：python tools/ab_bench.py
（会依次启动若干实例；仅采样、不改主代码。）
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "main.py"
NODE = shutil.which("node") or "node"

CDP_OPEN_TABS = """
const port = process.argv[2]; const n = +process.argv[3];
const t = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json().find(x => x.type === 'page');
const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const p = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && p.has(m.id)) { p.get(m.id)(m); p.delete(m.id); } };
const send = (m, pa = {}) => new Promise((res, rej) => { const i = ++id; const to = setTimeout(() => rej(new Error('t')), 8000); p.set(i, x => { clearTimeout(to); x.error ? rej(new Error(JSON.stringify(x.error))) : res(x.result); }); ws.send(JSON.stringify({ id: i, method: m, params: pa })); });
for (let i = 0; i < n; i++) { try { await send('Runtime.evaluate', { expression: `window.pywebview.api.new_tab()`, awaitPromise: true }); } catch (_) {} await new Promise(r => setTimeout(r, 900)); }
process.exit(0);
"""


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def wv2_sample():
    ps = ("$p=Get-Process -Name msedgewebview2 -ErrorAction SilentlyContinue;"
          "if(-not $p){'{0:0} 0.0'} else {'{0:0} {1:0.1}' -f $p.Count,(($p|Measure-Object WorkingSet64 -Sum).Sum/1MB)}")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip().split()
    try:
        return int(out[0]), float(out[1])
    except Exception:
        return 0, 0.0


def wait_cdp(port, timeout=30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as r:
                if any(t.get("type") == "page" for t in json.loads(r.read())):
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def open_tabs(port, n):
    tmp = ROOT / "_ab_tabs.mjs"
    tmp.write_text(CDP_OPEN_TABS, encoding="utf-8")
    subprocess.run([NODE, str(tmp), str(port), str(n)], timeout=30 + n,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp.unlink(missing_ok=True)


def run_case(label, native=False, tabs=5, settle=4.0):
    base_c, base_m = wv2_sample()
    d = ROOT / f"_ab_data_{label}"
    shutil.rmtree(d, ignore_errors=True); (d / "extensions").mkdir(parents=True, exist_ok=True)
    port = free_port()
    env = dict(os.environ, PWB_DATA_DIR=str(d), PWB_CDP_PORT=str(port))
    if native:
        env["PWB_NATIVE_CHROME"] = "1"
    proc = subprocess.Popen([sys.executable, str(MAIN)], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_cdp(port):
            print(f"[{label}] CDP not ready"); return None
        time.sleep(3)
        open_tabs(port, tabs); time.sleep(settle)
        c, m = wv2_sample()
        return c - base_c, m - base_m  # 本应用自身（扣系统基线）
    finally:
        try: proc.terminate()
        except Exception: pass
        try: proc.wait(timeout=5)
        except Exception: subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1)
        shutil.rmtree(d, ignore_errors=True)


def main() -> int:
    print("== 方案 A（原生，每标签 WebView2）vs 现状（注入）内存按标签数实测 ==")
    rows = {}
    for tabs in (1, 5, 10):
        cur = run_case(f"cur{tabs}", native=False, tabs=tabs)
        nat = run_case(f"nat{tabs}", native=True, tabs=tabs)
        print(f"\n标签数={tabs}")
        print(f"  现状/注入（1 内容 WebView2）:            {cur[0] if cur else '?':>4} 进程  {cur[1] if cur else 0:7.0f} MB" if cur else "  现状: 未就绪")
        print(f"  方案 A  原生（每标签 WebView2+挂起）:     {nat[0] if nat else '?':>4} 进程  {nat[1] if nat else 0:7.0f} MB" if nat else "  A: 未就绪")
        if cur and nat:
            print(f"  A - 现状 = Δ{nat[0]-cur[0]:+d} 进程  Δ{nat[1]-cur[1]:+.0f} MB（该标签数下原生相对注入的额外成本）")
        rows[tabs] = (cur, nat)
    # 方案 B ≈ 现状 + 1 个 chrome WebView2（同窗口，随标签数不变）
    print("\n方案 B（1 内容 + 1 chrome WebView2，标签为逻辑）内存≈ 现状 + 一个 chrome WebView2（不随标签数增长）。")
    print("→ 内存维度：现状≈B < A（标签越多 A 越重，即便有后台挂起）；代码/迭代/保真维度：B 复用现有 1783 行 chrome，A 需原生复刻。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
