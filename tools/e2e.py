"""端到端验证编排：起本地站点 + 隔离数据目录 + 启动应用(开 CDP) + 运行 tools/e2e.mjs。

用法: python tools/e2e.py [--shots docs/images]
产出: 各界面截图 <shots>/*.png 与 report.json
"""
import argparse
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "tools" / "site"
DEMO_EXT = ROOT / "tools" / "demo_ext"
E2E_DATA = ROOT / "_e2e_data"
CDP_PORT = 9333


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_site():
    """随机端口起本地站点（固定端口易被其他进程占用）。"""
    handler = functools.partial(Quiet, directory=str(SITE))
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def prepare_data(page_url):
    if E2E_DATA.exists():
        shutil.rmtree(E2E_DATA)
    (E2E_DATA / "extensions").mkdir(parents=True)
    shutil.copytree(DEMO_EXT, E2E_DATA / "extensions" / "demo")
    (E2E_DATA / "data.json").write_text(
        json.dumps({"settings": {"home": page_url}}), encoding="utf-8"
    )


def wait_cdp(timeout=30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://localhost:{CDP_PORT}/json/list", timeout=1) as r:
                if any(t.get("type") == "page" for t in json.loads(r.read())):
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default=str(ROOT / "docs" / "images"))
    args = ap.parse_args()
    srv = start_site()
    page_url = f"http://localhost:{srv.server_address[1]}/index.html"
    prepare_data(page_url)
    env = dict(os.environ, PWB_DATA_DIR=str(E2E_DATA), PWB_CDP_PORT=str(CDP_PORT),
               PWB_E2E_URL=page_url)
    proc = subprocess.Popen([sys.executable, str(ROOT / "main.py")], cwd=str(ROOT), env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_cdp():
            print("[e2e] CDP endpoint not ready")
            return 2
        node = shutil.which("node") or "node"
        r = subprocess.run([node, str(ROOT / "tools" / "e2e.mjs"), str(CDP_PORT), args.shots])
        return r.returncode
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1)
        shutil.rmtree(E2E_DATA, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
