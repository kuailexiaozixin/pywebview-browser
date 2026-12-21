"""端到端冒烟：验证「文档起始注入 → 工具栏渲染 → js_api 回传」整条真实链路。

为避免离线环境下外网首页挂起，把 home 临时设为 data: 页，确保 loaded 必定触发。
结果写入 _smoke_result.txt（stdout 被 pywebview 无障碍告警噪声污染，故用文件）。
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

DATA = ROOT / "data" / "data.json"
RESULT = ROOT / "_smoke_result.txt"
DATA_URL = "data:text/html,<title>Smoke</title><body><h1>smoke</h1></body>"


def finish(app):
    ctl = app["ctl"]
    for _ in range(15):
        time.sleep(1)
        if ctl.last_injection:
            break
    RESULT.write_text(
        f"[smoke] injection report: {ctl.last_injection}\n"
        f"[smoke] tab state: {ctl.get_state()['tabs']}\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps({"settings": {"home": DATA_URL}}), encoding="utf-8")
    RESULT.unlink(missing_ok=True)

    import webview
    from pwbrowser.app import create_app

    webview.settings["ALLOW_DOWNLOADS"] = True
    app = create_app()
    webview.start(func=finish, args=(app,))
