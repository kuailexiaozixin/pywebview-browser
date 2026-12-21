"""未打包 Chrome/Edge 扩展（MV3/MV2）发现与校验（纯逻辑，无 GUI/CLR 依赖）。

目录约定：<data_dir>/extensions/<name>/manifest.json
由 app.py 在 WebView2 就绪后交给 CoreWebView2Profile.AddBrowserExtensionAsync 加载
（需环境选项 AreBrowserExtensionsEnabled=True 且 private_mode=False）。
"""
import json
from pathlib import Path


def extensions_dir(data_dir) -> Path:
    return Path(data_dir) / "extensions"


def read_manifest(path: Path) -> dict | None:
    try:
        m = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(m, dict) or "name" not in m or "version" not in m:
        return None
    if "manifest_version" not in m:
        return None
    return m


def scan_extensions(ext_dir) -> list[dict]:
    """返回 [{dir, name, version, manifest_version}]；按目录名排序，坏 manifest 跳过。"""
    ext_dir = Path(ext_dir)
    if not ext_dir.is_dir():
        return []
    out = []
    for d in sorted(p for p in ext_dir.iterdir() if p.is_dir()):
        m = read_manifest(d / "manifest.json")
        if m is None:
            continue
        out.append(
            {
                "dir": str(d),
                "name": str(m.get("name", d.name)),
                "version": str(m.get("version", "")),
                "manifest_version": m.get("manifest_version"),
            }
        )
    return out
