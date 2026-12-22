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
                "description": str(m.get("description", "") or ""),
                "manifest_version": m.get("manifest_version"),
            }
        )
    return out


CRX_MAGIC = b"Cr24\x03\x00\x00\x00"  # CRX3


def unpack_crx(crx_path, dest_dir) -> bool:
    """解包 CRX3（Cr24 魔数 + header 长度 + zip 载荷）到 dest_dir；成功且含 manifest 返回 True。

    纯标准库实现（对标 SimpleBrowser install_extension_crx）；坏文件/非 CRX3 返回 False。
    """
    import io
    import zipfile

    dest = Path(dest_dir)
    try:
        with open(crx_path, "rb") as f:
            if f.read(8) != CRX_MAGIC:
                return False
            header_len = int.from_bytes(f.read(4), "little")
            f.seek(header_len, 1)
            with zipfile.ZipFile(io.BytesIO(f.read()), "r") as z:
                z.extractall(dest)
    except (OSError, ValueError, zipfile.BadZipFile):
        return False
    return read_manifest(dest / "manifest.json") is not None


_EXT_ID_RE = None


def valid_store_id(ext_id: str) -> bool:
    """Chrome/Edge 商店扩展 ID：32 位小写 a-p。"""
    import re

    return bool(re.fullmatch(r"[a-p]{32}", ext_id or ""))


def store_crx_url(ext_id: str, store: str, browser_version: str = "120.0.0.0") -> str:
    """官方 CRX 下载端点（Chrome Web Store / Edge 加载项）。"""
    if store == "edge":
        return ("https://edge.microsoft.com/extensionwebstorebase/v1/crx"
                f"?response=redirect&x=id%3D{ext_id}%26installsource%3Dondemand%26uc")
    return ("https://clients2.google.com/service/update2/crx"
            f"?response=redirect&prod=chromium&prodversion={browser_version}"
            f"&lang=en-US&acceptformat=crx3&x=id%3D{ext_id}%26installsource%3Dondemand%26uc")
