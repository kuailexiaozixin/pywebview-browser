"""真实输入端到端编排：起本地站点 + 隔离数据目录(含 demo 扩展) + 启动应用(开 CDP) + 运行 e2e_real.mjs。

用法: python tools/e2e_real.py [--exe]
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
DATA = ROOT / "_real_data"
CDP_PORT = 9484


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
    return srv, srv.server_address[1]


def wait_cdp(timeout=30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=1) as r:
                if any(t.get("type") == "page" for t in json.loads(r.read())):
                    return True
        except Exception:
            pass
        time.sleep(0.1)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", action="store_true")
    args = ap.parse_args()

    shutil.rmtree(DATA, ignore_errors=True)
    (DATA / "extensions").mkdir(parents=True)
    shutil.copytree(DEMO_EXT, DATA / "extensions" / "demo")
    srv, port = start_site()
    page_url = f"http://localhost:{port}/index.html"
    (DATA / "data.json").write_text(json.dumps({"settings": {"home": page_url}}), encoding="utf-8")
    env = dict(os.environ, PWB_DATA_DIR=str(DATA), PWB_CDP_PORT=str(CDP_PORT))
    cmd = [str(ROOT / "dist" / "PyWebView Browser" / "PyWebView Browser.exe")] if args.exe else [sys.executable, str(ROOT / "main.py")]
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_cdp():
            print("[real] CDP endpoint not ready")
            return 2
        node = shutil.which("node") or "node"
        r = subprocess.run([node, str(ROOT / "tools" / "e2e_real.mjs"), str(CDP_PORT), page_url])
        return r.returncode
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1.0)
        shutil.rmtree(DATA, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
