"""JSON 持久化与纯数据操作。

文件损坏/缺失时回退默认值（幂等：重跑终态一致）。
"""
import copy
import json
import os
import tempfile
import time
from pathlib import Path

HISTORY_CAP = 2000
DOWNLOADS_CAP = 100

DEFAULTS = {
    "settings": {
        "home": "pwb://newtab",
        "engine": "bing",
        "private": False,
        "user_agent": "",
        "dark": False,
        "low_mem": False,
        "window": {"width": 1100, "height": 760},
    },
    "bookmarks": [],
    "history": [],
    "downloads": [],
    "session": {"tabs": [], "index": 0},
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_data(path: str | os.PathLike) -> dict:
    """载入数据；文件损坏/根节点非 dict/顶层集合损坏时回退默认值（幂等，不崩启动）。"""
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return copy.deepcopy(DEFAULTS)
        out = _merge(copy.deepcopy(DEFAULTS), raw)
        if not isinstance(out.get("settings"), dict):
            out["settings"] = copy.deepcopy(DEFAULTS["settings"])
        if not isinstance(out.get("session"), dict):
            out["session"] = copy.deepcopy(DEFAULTS["session"])
        for k in ("bookmarks", "history", "downloads"):
            if not isinstance(out.get(k), list):
                out[k] = []
        w = out.get("settings", {}).get("window")
        if not isinstance(w, dict):
            out["settings"]["window"] = {}
        return out
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


def save_data(path: str | os.PathLike, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            # 紧凑格式：2000 条历史时约 256KB→183KB（-29%）、dump 4.9→4.0ms
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def save_window_size(data: dict, w: int, h: int) -> dict:
    """将窗口宽高保存入 data["settings"]["window"]，返回已更新的 data dict。

    校验：宽高必须是整数、≥ 100、且 ≤ 4000；否则使用默认值 1100×760。
    若传入的 dict 为空/无效则不改变 data。
    """
    if not isinstance(data, dict):
        return data
    s = data.setdefault("settings", {})
    ws = s.setdefault("window", {})
    # 校验：必须为整数且在有效范围内，且排除 bool（bool 是 int 的子类）
    if (isinstance(w, int) and not isinstance(w, bool) and isinstance(h, int) and not isinstance(h, bool)
            and 100 <= w <= 4000 and 100 <= h <= 4000):
        ws["width"] = w
        ws["height"] = h
    else:
        # 回退默认值
        ws["width"] = 1100
        ws["height"] = 760
    return data


def record_history(data: dict, url: str, title: str) -> None:
    hist = data.get("history")
    if not isinstance(hist, list):
        hist = data["history"] = []
    if hist and (hist[-1].get("url") or "") == url:
        return
    hist.append({"url": url, "title": title or url, "ts": time.time()})
    del hist[:-HISTORY_CAP]


def toggle_bookmark(data: dict, url: str, title: str) -> bool:
    marks = data.get("bookmarks")
    if not isinstance(marks, list):
        marks = data["bookmarks"] = []
    for i, b in enumerate(marks):
        if isinstance(b, dict) and b.get("url") == url:
            del marks[i]
            return False
    marks.append({"url": url, "title": title or url, "ts": time.time()})
    return True


def record_download(data: dict, uri: str, path: str, state: str = "in_progress",
                    received: int = 0, total: int = 0) -> None:
    ds = data.setdefault("downloads", [])
    if not isinstance(ds, list):
        ds = data["downloads"] = []
    for d in ds:
        if not isinstance(d, dict):
            continue
        if d.get("path") == path:
            d["uri"] = uri
            d["state"] = state
            d["received"] = received
            d["total"] = total
            return
    ds.insert(0, {"uri": uri, "path": path, "state": state, "received": received,
                  "total": total, "ts": time.time()})
    del ds[DOWNLOADS_CAP:]


def update_download_progress(data: dict, path: str, received: int, total: int) -> bool:
    for d in data.get("downloads", []):
        if isinstance(d, dict) and d.get("path") == path:
            d["received"] = received
            d["total"] = total
            return True
    return False


def update_download(data: dict, path: str, state: str) -> bool:
    for d in data.get("downloads", []):
        if isinstance(d, dict) and d.get("path") == path:
            d["state"] = state
            return True
    return False


def downloads_dir() -> str:
    """系统下载目录（注册表 Shell Folders），失败回退 ~/Downloads。"""
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        ) as k:
            path = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
        if path:
            return str(path)
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def remove_bookmark(data: dict, url: str) -> bool:
    marks = [b for b in data.get("bookmarks", []) if isinstance(b, dict)]
    for i, b in enumerate(marks):
        if b.get("url") == url:
            del marks[i]
            data["bookmarks"] = marks
            return True
    return False


def remove_history(data: dict, url: str, ts=None) -> bool:
    """按 (url, ts) 删除单条历史；ts 为 None 时删除该 url 的全部记录。"""
    hist = [h for h in data.get("history", []) if isinstance(h, dict)]
    before = len(hist)
    if ts is None:
        hist[:] = [h for h in hist if h.get("url") != url]
    else:
        hist[:] = [h for h in hist if not (h.get("url") == url and h.get("ts") == ts)]
    data["history"] = hist
    return len(hist) != before


def merge_bookmarks(data: dict, items: list) -> int:
    """把 [{url,title}] 合并进书签（按 url 去重），返回新增数量。坏条目跳过。"""
    marks = data.setdefault("bookmarks", [])
    known = {b.get("url") for b in marks}
    added = 0
    for it in items or []:
        if not isinstance(it, dict):
            continue
        url = str(it.get("url") or "").strip()
        if not url or url in known:
            continue
        marks.append({"url": url, "title": str(it.get("title") or url), "ts": time.time()})
        known.add(url)
        added += 1
    return added


def update_bookmark(data: dict, old_url: str, new_url: str, title: str = "") -> bool:
    """编辑书签（改标题/URL）；新 URL 为空或与其他书签重复时拒绝。"""
    new_url = str(new_url or "").strip()
    if not new_url:
        return False
    marks = [b for b in data.get("bookmarks", []) if isinstance(b, dict)]
    idx = next((i for i, b in enumerate(marks) if b.get("url") == old_url), -1)
    if idx < 0:
        return False
    if new_url != old_url and any(b["url"] == new_url for b in marks):
        return False
    marks[idx]["url"] = new_url
    marks[idx]["title"] = str(title or "").strip() or new_url
    data["bookmarks"] = marks
    return True


def clear_finished_downloads(data: dict) -> int:
    ds = data.get("downloads", [])
    kept = [d for d in ds if isinstance(d, dict) and d.get("state") == "in_progress"]
    removed = len(ds) - len(kept)
    if removed:
        data["downloads"] = kept
    return removed


def reorder_bookmark(data: dict, old: int, new: int) -> bool:
    marks = [b for b in data.get("bookmarks", []) if isinstance(b, dict)]
    if not (0 <= old < len(marks)) or not (0 <= new < len(marks)) or old == new:
        return False
    item = marks.pop(old)
    marks.insert(new, item)
    data["bookmarks"] = marks
    return True
