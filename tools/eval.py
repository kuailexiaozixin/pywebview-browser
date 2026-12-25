"""自建评测套件（对应 docs/浏览器评价维度与开源测试集... 第 20 章建议）。

用法: python tools/eval.py [--exe]
产出: 终端 PASS/FAIL 表 + docs/evaluation_report.json
维度: 依赖/体积、对比度(WCAG AA)、CDP 能力域、引擎版本、注入 UI a11y、隐私行为、虚拟标签内存增量。
"""
import argparse
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from colorutil import PALETTE, contrast_ratio  # noqa: E402
import perf as perf_mod  # noqa: E402

SITE = ROOT / "tools" / "site"
DATA = ROOT / "_eval_data"
CDP_PORT = 9485
REPORT = ROOT / "docs" / "evaluation_report.json"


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
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        print(f"{'PASS' if ok else 'FAIL'} {name} {detail}")

    # --- 静态维度 ---
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8")).get("project", {}).get("dependencies", [])
    check("E1-single-dependency", deps == ["pywebview"], f"deps={deps}")

    dist = ROOT / "dist" / "PyWebView Browser"
    if dist.is_dir():
        # 分发包体积：排除运行时生成目录（data/ 为 EXE 同级首次运行产生的 WebView2 用户数据 + 应用数据，非随包）
        size_mb = sum(p.stat().st_size for p in dist.rglob("*") if p.is_file()
                      and dist.name == "PyWebView Browser" and p.relative_to(dist).parts[0] != "data") / 1048576
        check("E2-bundle-size", size_mb <= 40, f"{size_mb:.2f} MB (<=40, 排除运行时 data/)")

    text_pairs = [("light", "fg", "bg"), ("light", "fg", "chrome"), ("light", "mut", "bg"), ("light", "mut", "chrome"),
                  ("dark", "fg", "bg"), ("dark", "fg", "chrome"), ("dark", "mut", "bg"), ("dark", "mut", "chrome")]
    worst = min((contrast_ratio(PALETTE[t][a], PALETTE[t][b]), f"{t}.{a}/{b}") for t, a, b in text_pairs)
    check("E3-contrast-AA", worst[0] >= 4.5, f"min={worst[0]:.2f}:1 ({worst[1]})")

    # --- 运行时维度 ---
    shutil.rmtree(DATA, ignore_errors=True)
    DATA.mkdir()
    srv, port = start_site()
    page_url = f"http://localhost:{port}/index.html"
    (DATA / "data.json").write_text(json.dumps({"settings": {"home": page_url}}), encoding="utf-8")
    env = dict(os.environ, PWB_DATA_DIR=str(DATA), PWB_CDP_PORT=str(CDP_PORT))
    cmd = [str(ROOT / "dist" / "PyWebView Browser" / "PyWebView Browser.exe")] if args.exe else [sys.executable, str(ROOT / "main.py")]
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        if not wait_cdp():
            print("[eval] CDP not ready")
            return 2
        startup_ms = (time.time() - t0) * 1000
        checks.append({"name": "E24-startup-ms", "ok": startup_ms <= 5000, "detail": f"{startup_ms:.0f}ms"})
        print(f"{'PASS' if startup_ms <= 5000 else 'FAIL'} E24-startup-ms {startup_ms:.0f}ms (<=5000)")
        time.sleep(1.5)
        node = shutil.which("node") or "node"

        def run_probe(mode, extra=None):
            args = [node, str(ROOT / "tools" / "eval.mjs"), str(CDP_PORT), page_url, mode]
            if extra is not None:
                args.append(str(extra))
            rr = subprocess.run(args, capture_output=True, text=True, timeout=120)
            ln = next((l for l in rr.stdout.splitlines() if l.startswith("EVAL ")), "")
            if not ln:
                raise RuntimeError("probe failed: " + rr.stdout[-200:] + rr.stderr[-200:])
            return json.loads(ln[5:])

        def sample_median(n=7):
            """取 N 次进程树 RSS 样本（中位数），更稳健抗噪声。"""
            vals = [v for v in (perf_mod.tree_rss_mb(proc.pid) for _ in range(n)) if v > 0]
            if not vals:
                return 0.0
            vals.sort()
            return vals[len(vals) // 2]

        out = run_probe("audit")
        time.sleep(0.8)
        mem1 = sample_median()                           # 1 标签（起始页，取中位数）
        t5 = run_probe("tabs", 4)
        out["tabs_after_5"] = t5.get("tabs_after")
        time.sleep(0.8)
        mem5 = sample_median()                           # 5 标签
        t20 = run_probe("tabs", 16)
        out["tabs_after_20"] = t20.get("tabs_after")
        out.update({k: v for k, v in t20.items() if k.startswith("tab_scroll")})
        time.sleep(0.8)
        mem20 = sample_median()                          # 21 标签
        cmd = run_probe("command")
        out.update({k: v for k, v in cmd.items() if k.startswith("command_")})
        pm = run_probe("pinmute")
        out.update({k: v for k, v in pm.items() if k.startswith("pinmute_")})
        dup = run_probe("duplicate")
        out.update({k: v for k, v in dup.items() if k.startswith("duplicate_")})
        sc = run_probe("shortcuts")
        out.update({k: v for k, v in sc.items() if k.startswith("shortcuts_")})
        hm = run_probe("home")
        out.update({k: v for k, v in hm.items() if k.startswith("home_")})

        check("E4-engine-version", "Edg/" in str(out.get("engine")), out.get("engine"))
        check("E5-cdp-domains", not out.get("domains_missing"),
              f"count={out.get('domains_count')} missing={out.get('domains_missing')}")
        check("E11-cdp-protocol-endpoint", bool(out.get("protocol_ok")),
              f"protocol_ok={out.get('protocol_ok')} domains={out.get('protocol_domains')}")
        check("E12-page-load-ms", out.get("page_load_ms") is not None and out.get("page_load_ms", 9999) <= 5000,
              f"page_load_ms={out.get('page_load_ms')} err={out.get('page_load_err')}")
        check("E14-api-latency-ms", out.get("api_ms") is not None and out.get("api_ms", 9999) <= 1000,
              f"api_ms={out.get('api_ms')} err={out.get('api_err')}")
        check("E15-cdp-target-page", out.get("target_page", 0) >= 1,
              f"target_page={out.get('target_page')} err={out.get('target_err')}")
        check("E16-ntp-local-page", bool(out.get("ntp_ok")),
              f"ntp_ok={out.get('ntp_ok')} err={out.get('ntp_err')}")
        check("E17-native-screenshot", bool(out.get("screenshot_ok")),
              f"screenshot_ok={out.get('screenshot_ok')} err={out.get('screenshot_err')}")
        check("E18-a11y-tab-roles", out.get("tab_roles", 0) >= 1 and bool(out.get("tab_selected")),
              f"tab_roles={out.get('tab_roles')} selected={out.get('tab_selected')}")
        check("E19-autocomplete-hides-on-blur", bool(out.get("sugg_hidden_on_blur")),
              f"sugg_hidden_on_blur={out.get('sugg_hidden_on_blur')} err={out.get('sugg_err')}")
        a11y = out.get("a11y") or {}
        check("E6-a11y-accessible-names", a11y.get("missing") == [],
              f"total={a11y.get('total')} missing={a11y.get('missing')}")
        focus = out.get("focus") or {}
        check("E7-a11y-focus-visible", bool(focus.get("ok")), f"{focus.get('act')} disabled={focus.get('disabled')} {focus.get('style')} {focus.get('width')}")
        check("E8-privacy-no-history", bool(out.get("privacy_history_unchanged")))
        check("E9-clear-browsing-data", bool(out.get("clear_data_ok")))
        check("E13-private-hides-favorites", bool(out.get("private_fav_hidden")))
        delta = round(mem20 - mem1, 1)
        check("E10-virtual-tabs-memory", out.get("tabs_after_5", 0) >= 5
              and out.get("tabs_after_20", 0) >= 21 and delta <= 60,
              f"tabs5={out.get('tabs_after_5')} tabs20={out.get('tabs_after_20')} delta={delta}MB ({mem1}->{mem20})")
        tsb = out.get("tab_scroll") or {}
        check("E26-tab-scroll-native", tsb.get("overflow") is True,
              f"overflow={tsb.get('overflow')}（原生细滚动条）")
        check("E20-command-bar-real-keys", out.get("command_ok"),
              f"opened={out.get('command_opened')} rows={out.get('command_rows')} "
              f"active={out.get('command_active')} err={out.get('command_err')}")
        check("E21-tab-pin-mute", out.get("pinmute_ok"),
              f"err={out.get('pinmute_err')}")
        check("E22-tab-duplicate", out.get("duplicate_ok"),
              f"err={out.get('duplicate_err')}")
        check("E23-shortcuts-fullscreen-private", out.get("shortcuts_ok"),
              f"err={out.get('shortcuts_err')}")
        check("E25-alt-home-navigates", out.get("home_ok"),
              f"err={out.get('home_err')}")
        report = {
            "date": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "exe" if args.exe else "dev",
            "checks": checks,
            "failed": sum(1 for c in checks if not c["ok"]),
            "metrics": {
                "contrast_min": round(worst[0], 2),
                "cdp_domains": out.get("domains_count"),
                "engine": out.get("engine"),
                "mem_before_mb": mem1, "mem_after_mb": mem20,
                "mem_tabs_delta_mb": delta,
                "tabs_after_5": out.get("tabs_after_5"),
                "tabs_after_20": out.get("tabs_after_20"),
                "tabs5": out.get("tabs_after_5"),
                "tabs20": out.get("tabs_after_20"),
                "adblock": "not implemented (0% tracker blocking by design)",
            },
            "a11y": a11y,
        }
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        failed = report["failed"]
        print(f"SUMMARY pass={len(checks) - failed} fail={failed} -> {REPORT.relative_to(ROOT)}")
        return 0 if failed == 0 else 1
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1.0)
        shutil.rmtree(DATA, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
