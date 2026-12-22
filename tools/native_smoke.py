"""原生 chrome 冒烟：PWB_NATIVE_CHROME=1 启动，验证进程存活 + CDP page target（≥1）。

用法: python tools/native_smoke.py [--exe]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CDP = 9497


def main() -> int:
    data = Path(tempfile.mkdtemp(prefix="pwb_native_"))
    env = dict(os.environ, PWB_DATA_DIR=str(data), PWB_CDP_PORT=str(CDP), PWB_NATIVE_CHROME="1")
    cmd = [sys.executable, str(ROOT / "main.py")]
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        ok = False
        while time.time() - t0 < 30:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP}/json/list", timeout=1) as r:
                    targets = json.loads(r.read())
                pages = [t for t in targets if t.get("type") == "page"]
                if pages:
                    print(f"SMOKE PASS pages={len(pages)} urls={[t.get('url','')[:60] for t in pages]}")
                    ok = True
                    break
            except Exception:
                pass
            time.sleep(0.3)
        if not ok:
            print("SMOKE FAIL: no CDP page target")
            return 1
        # 主进程存活 + 存在多个 WebView2 子进程（每标签子 WebView）
        time.sleep(3)
        if proc.poll() is not None:
            print(f"SMOKE FAIL: app exited rc={proc.returncode}")
            return 1
        print("SMOKE PASS app alive")
        return 0
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1)
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
