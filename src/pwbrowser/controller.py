"""js_api 控制器：注入界面的 JS 唯一回调面（单一 Controller，见 pywebview 技能 SOP）。

窗口对象以 duck typing 使用（load_url/run_js/evaluate_js），便于测试以 stub 替换。
"""
import os
import re
import shutil
import time
from pathlib import Path
import tempfile
import urllib.request
import pwbrowser.url as u
from pwbrowser import store
from pwbrowser.tabs import STACK_CAP
from pwbrowser.tabs import TabManager

NEWTAB = "pwb://newtab"
EXTENSIONS = "pwb://extensions"


def _safe_ext_id(eid: str) -> str | None:
    """校验扩展目录名，防目录穿越（`../`、`/`、`\\` 等）。
    扩展文件夹名可含非 ASCII/空格（如「篡改猴测试版 5.6.6242」「… (1)」），
    不能只用 [A-Za-z0-9_.-] 限制——否则这些扩展的删除/启停/打包会静默失效。"""
    eid = eid or ""
    if not eid or eid in (".", ".."):
        return None
    if any(c in eid for c in ("/", "\\", "\0")):
        return None
    return eid


class Controller:
    def __init__(self, window, data_path):
        self.data_path = os.fspath(data_path)
        self.data = store.load_data(self.data_path)
        self.last_injection: dict | None = None
        self._native_actions: dict = {}
        self.nav_state: dict | None = None
        self.start_url = ""
        self.start_ext_url = ""
        self.favicon = ""
        self.audio = False
        self.zoom = 1.0
        self._ext_objs: dict = {}
        self._last_hist_url = None
        self.browser_version = "120.0.0.0"
        self._loaded_url: str | None = None
        self.loading = False
        self.tabs = TabManager.from_state(self.data.get("session") or {"tabs": [], "index": 0})
        self._closed: list = []
        self._canon_newtab()
        self.window = window
        if not self.tabs.tabs:
            self.tabs.add(self.data["settings"]["home"])
        self._persist()

    @property
    def window(self):
        return getattr(self, "_window", None)

    @window.setter
    def window(self, w):
        # 阻止 pywebview 每次导航的桥接内省递归进 window.native 的 .NET 对象图：
        # 那会触发大量 COM 异常并卡死 UI 线程（启动“未响应”根因）。
        # 窗口在 create_window 之后才赋值，故必须在 setter 里打 _serializable=False。
        self._window = w
        tabs = getattr(self, "tabs", None)
        if tabs is not None:
            tabs._serializable = False
        if w is not None:
            try:
                w._serializable = False
            except Exception:
                pass

    # --- 导航（js_api）---
    def navigate(self, raw: str) -> None:
        url = self._resolve(raw)
        if not url:
            return
        if self.tabs.active() is None:
            self.tabs.add(url)
        else:
            self.tabs.navigate(url)
        self._after_navigate(url)

    def go_back(self) -> None:
        if self._native("back"):
            return
        if self.tabs.go_back():
            self._after_navigate(self.tabs.active().url)
        else:
            self._persist()

    def go_forward(self) -> None:
        if self._native("forward"):
            return
        if self.tabs.go_forward():
            self._after_navigate(self.tabs.active().url)
        else:
            self._persist()

    def reload(self) -> None:
        if self._native("reload"):
            return
        if self.tabs.active():
            self.window.load_url(self.tabs.active().url)

    def home(self) -> None:
        self.navigate(self.data["settings"]["home"])

    def _show_url(self, url: str) -> None:
        """虚拟标签切换：目标 URL 与当前显示相同则仅改状态，跳过重载（省时省内存）。"""
        cur = (self.nav_state or {}).get("url") or self._loaded_url
        if url and url == cur:
            self._persist()
            return
        self._after_navigate(url)

    def new_tab(self, raw: str = "") -> dict:
        url = self._resolve(raw) if raw else (self.start_url or self.data["settings"]["home"])
        self.tabs.add(url)
        self._show_url(url)
        return self.get_state()

    def close_tab(self, i: int | None = None) -> dict:
        idx = self.tabs.index if i is None else i
        if not (0 <= idx < len(self.tabs.tabs)):
            return self.get_state()
        closing = self.tabs.tabs[idx]
        if closing.pinned:
            # 固定标签关闭 = 重置到固定页并保留（Edge/Chrome/dsurf ZenPinnedTabManager）
            closing.url = closing.pinned_url or closing.url
            closing.forward = []
            closing.back = closing.back[-STACK_CAP:]  # 固定页为根：历史保留供后退
            self._persist()
            if idx == self.tabs.index:
                self._show_url(closing.url)  # 活动固定标签：内容跟随重置
            return self.get_state()
        if closing.url:
            self._closed.append((closing.url, closing.title))
            del self._closed[:-20]
        self.tabs.close(i)
        if self.tabs.tabs:
            self._show_url(self.tabs.active().url)
        else:
            self.new_tab()
        return self.get_state()

    def close_other_tabs(self, i: int | None = None) -> None:
        idx = self.tabs.index if i is None else i
        if not (0 <= idx < len(self.tabs.tabs)):
            return
        keep = self.tabs.tabs[idx]
        for t in self.tabs.tabs:
            if t is not keep and t.url and not t.pinned:
                self._closed.append((t.url, t.title))
        del self._closed[:-20]
        self.tabs.tabs = [t for t in self.tabs.tabs if (t is keep) or t.pinned or not t.url]
        self.tabs.index = next((i for i, t in enumerate(self.tabs.tabs) if t is keep), 0)
        self._after_navigate(keep.url)

    def close_tabs_right(self, i: int | None = None) -> dict:
        """关闭右侧标签页（Edge/Chrome 右键菜单）：保留锚点及其左侧全部；右侧关闭（固定标签除外）。
        活动标签若在右侧被关则留在最右存活标签。"""
        idx = self.tabs.index if i is None else i
        if not (0 <= idx < len(self.tabs.tabs)):
            return self.get_state()
        keep = self.tabs.tabs[: idx + 1]  # 锚点及其左侧全部保留
        right = self.tabs.tabs[idx + 1:]
        active = self.tabs.active()
        for t in right:
            if t.url and not t.pinned:
                self._closed.append((t.url, t.title))
        del self._closed[:-20]
        right = [t for t in right if t.pinned or not t.url]
        self.tabs.tabs = keep + right
        ni = next((k for k, t in enumerate(self.tabs.tabs) if t is active), -1)  # 同一性定位（值相等标签不误认）
        self.tabs.index = ni if ni >= 0 else min(idx, len(self.tabs.tabs) - 1)
        self._after_navigate(self.tabs.active().url if self.tabs.tabs else "")
        return self.get_state()

    def reorder_tab(self, old: int, new: int) -> dict:
        self.tabs.reorder(old, new)
        self._persist()
        return self.get_state()

    def reopen_tab(self) -> None:
        if not self._closed:
            return
        url, title = self._closed.pop()
        url = self._target(url) or url
        self.tabs.add(url, title)
        self._after_navigate(url)

    def activate_tab(self, i: int) -> None:
        self.tabs.activate(i)
        if self.tabs.active():
            self._show_url(self.tabs.active().url)

    def duplicate_tab(self, i: int | None = None) -> dict:
        idx = self.tabs.index if i is None else i
        if 0 <= idx < len(self.tabs.tabs):
            self.new_tab(self.tabs.tabs[idx].url)
        return self.get_state()

    # --- 状态（js_api）---
    def get_state(self) -> dict:
        t = self.tabs.active()
        nav = self.nav_state or {}
        nav_url = nav.get("url") or (t.url if t else "")
        return {
            "tabs": [{"url": x.url, "title": x.custom_title or x.title or x.url, "group": x.group, "color": x.color,
                     "pinned": x.pinned, "pinned_url": x.pinned_url, "muted": x.muted} for x in self.tabs.tabs],
            "active": self.tabs.index,
            "can_back": nav.get("can_back", self.tabs.can_back()),
            "can_forward": nav.get("can_forward", self.tabs.can_forward()),
            "url": nav_url,
            "title": (t.custom_title or t.title) if t else "",
            "private": bool(self.data["settings"].get("private")),
            "split": getattr(self, "_split_view", None) is not None,
            "start": self.start_url,
            "favicon": self.favicon,
            "audio": bool(self.audio),
            "zoom": self.zoom,
            "loading": bool(self.loading),
        }

    def set_title(self, title: str) -> None:
        t = self.tabs.active()
        if t and t.title != title:
            t.title = title
            if title:
                for h in reversed([h for h in self.data["history"] if isinstance(h, dict)]):
                    if h.get("url") == t.url:
                        if h["title"] != title:
                            h["title"] = title
                        break
            self._persist()

    def report_injection(self, payload: dict) -> None:
        self.last_injection = payload

    def get_recent_closed(self) -> list:
        """最近关闭的标签（Edge NTP「最近关闭」对齐）：[(url, title)]，最新在前。"""
        return [(url, title) for url, title in reversed(self._closed)]

    def update_bookmark(self, old_url: str, new_url: str, title: str = "") -> bool:
        ok = store.update_bookmark(self.data, old_url, new_url, title)
        if ok:
            self._persist()
        return ok

    def clear_finished_downloads(self) -> int:
        n = store.clear_finished_downloads(self.data)
        if n:
            self._persist()
        return n

    def reorder_bookmark(self, old: int, new: int) -> bool:
        ok = store.reorder_bookmark(self.data, old, new)
        if ok:
            self._persist()
        return ok

    def remove_bookmark(self, url: str) -> bool:
        removed = store.remove_bookmark(self.data, url)
        if removed:
            self._persist()
        return removed

    def toggle_bookmark(self) -> bool:
        t = self.tabs.active()
        if not t:
            return False
        url = self._canon_url(t.url) if t.url == self.start_url else t.url
        added = store.toggle_bookmark(self.data, url, t.title)
        self._persist()
        return added

    def get_bookmarks(self) -> list:
        return self.data["bookmarks"]

    def get_history(self, limit: int = 100, query: str = "") -> list:
        items = [h for h in self.data.get("history", []) if isinstance(h, dict)]
        q = (query or "").strip().lower()
        if q:
            items = [h for h in items if q in (h.get("title") or "").lower() or q in (h.get("url") or "").lower()]
        n = len(items)
        start = max(0, n - max(0, int(limit)))
        return list(reversed(items[start:]))

    def remove_history(self, url: str, ts=None) -> bool:
        removed = store.remove_history(self.data, url, ts)
        if removed:
            self._persist()
        return removed

    def export_bookmarks(self):
        from pwbrowser.bookmarks import to_netscape_html

        out = os.path.join(os.path.dirname(os.path.abspath(self.data_path)), "bookmarks.html")
        try:
            with open(out, "w", encoding="utf-8") as f:
                f.write(to_netscape_html(self.data.get("bookmarks", [])))
            return out
        except OSError:
            return None

    def import_bookmarks(self, html: str) -> int:
        from pwbrowser.bookmarks import parse_netscape_html

        added = store.merge_bookmarks(self.data, parse_netscape_html(html or ""))
        if added:
            self._persist()
        return added

    def clear_history(self) -> None:
        self.data["history"] = []
        self._persist()

    def get_settings(self) -> dict:
        return self.data["settings"]

    def save_settings(self, s: dict) -> dict:
        self.data["settings"].update(s)
        self._persist()
        return self.data["settings"]

    def toggle_private(self) -> dict:
        return self.save_settings({"private": not self.data["settings"].get("private", False)})

    def toggle_fullscreen(self):
        return self._native("fullscreen")

    def open_downloads(self) -> None:
        d = store.downloads_dir()
        if os.path.isdir(d):
            os.startfile(d)

    def _open_roots(self) -> list:
        roots = [os.path.dirname(os.path.abspath(self.data_path)), store.downloads_dir()]
        for item in self.data.get("downloads", []):
            if isinstance(item, dict) and item.get("path"):
                roots.append(os.path.dirname(os.path.abspath(item["path"])))
        return roots

    def get_extension_details(self, eid: str) -> dict | None:
        """扩展详细信息（Edge edge://extensions 卡片对齐）：名称/版本/描述/权限。"""
        from pwbrowser.extensions import extensions_dir, read_manifest

        eid = _safe_ext_id(eid)
        if not eid:
            return None
        m = read_manifest(extensions_dir(os.path.dirname(self.data_path)) / eid / "manifest.json")
        if m is None:
            return None
        return {
            "id": eid,
            "name": str(m.get("name", eid)),
            "version": str(m.get("version", "")),
            "description": str(m.get("description", "") or ""),
            "manifest_version": m.get("manifest_version"),
            "permissions": [str(x) for x in (m.get("permissions") or [])],
            "enabled": eid not in self.data.get("extensions_disabled", []),
        }

    def get_extensions(self) -> list:
        from pwbrowser.extensions import extensions_dir, scan_extensions
        from pathlib import Path
        import base64

        d = extensions_dir(os.path.dirname(self.data_path))
        disabled = set(self.data.get("extensions_disabled", []))
        pinned = set(self.data["settings"].get("pinned_extensions", []))
        out = []
        for e in scan_extensions(d):
            eid = os.path.basename(e["dir"])
            out.append({
                "id": eid, "name": e["name"], "version": e["version"],
                "description": e.get("description", ""),
                "manifest_version": e["manifest_version"], "enabled": eid not in disabled,
                "pinned": eid in pinned, "icon": _ext_icon_data_uri(Path(e["dir"])),
            })
        return out

    def reload_extensions(self) -> list:
        fn = self._native_actions.get("ext_reload")
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
        return self.get_extensions()

    def set_extension_enabled(self, eid: str, enabled: bool) -> list:
        from pwbrowser.extensions import extensions_dir, scan_extensions

        eid = _safe_ext_id(eid)
        if eid:
            known = {os.path.basename(e["dir"]) for e in scan_extensions(extensions_dir(os.path.dirname(self.data_path)))}
            if eid in known:
                disabled = [x for x in self.data.get("extensions_disabled", []) if x != eid]
                if not enabled:
                    disabled.append(eid)
                self.data["extensions_disabled"] = disabled
                self._persist()
                fn = self._native_actions.get("ext_toggle")
                if callable(fn):
                    try:
                        fn(eid, bool(enabled))
                    except Exception:
                        pass
        return self.get_extensions()

    def set_extension_pinned(self, eid: str, pinned: bool) -> list:
        """固定到工具栏（Edge 扩展弹层：'固定到工具栏'）。持久化 settings.pinned_extensions。"""
        from pwbrowser.extensions import extensions_dir, scan_extensions

        eid = _safe_ext_id(eid)
        if eid:
            known = {os.path.basename(e["dir"]) for e in scan_extensions(extensions_dir(os.path.dirname(self.data_path)))}
            if eid in known:
                cur = [x for x in self.data["settings"].get("pinned_extensions", []) if x != eid]
                if pinned:
                    cur.append(eid)
                self.data["settings"]["pinned_extensions"] = cur
                self._persist()
        return self.get_extensions()

    def get_extension_site_access(self, eid: str) -> dict | None:
        """站点访问权限只读汇总：host_permissions + content_scripts.matches（Edge '网站访问权限'）。"""
        from pwbrowser.extensions import extensions_dir, read_manifest

        eid = _safe_ext_id(eid)
        if not eid:
            return None
        m = read_manifest(extensions_dir(os.path.dirname(self.data_path)) / eid / "manifest.json")
        if m is None:
            return None
        hosts = [str(x) for x in (m.get("host_permissions") or [])]
        for cs in m.get("content_scripts") or []:
            if isinstance(cs, dict):
                hosts.extend(str(x) for x in (cs.get("matches") or []))
        return {"hosts": hosts, "all_sites": "<all_urls>" in hosts}

    def pack_extension(self, eid: str) -> str:
        """打包扩展（Edge '打包扩展'）：把扩展目录打成 zip 到系统下载目录，返回路径；失败返回 ''。"""
        import zipfile

        from pwbrowser.extensions import extensions_dir, read_manifest

        eid = _safe_ext_id(eid)
        if not eid:
            return ""
        d = extensions_dir(os.path.dirname(self.data_path)) / eid
        m = read_manifest(d / "manifest.json")
        if m is None:
            return ""
        name = f"{eid}-{m.get('version', '1')}.zip"
        out_dir = store.downloads_dir()
        try:
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, name)
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                for root, _, files in os.walk(d):
                    for f in files:
                        full = os.path.join(root, f)
                        z.write(full, os.path.relpath(full, d).replace("\\", "/"))
            return path
        except OSError:
            return ""

    def remove_extension(self, name: str) -> list:
        from pwbrowser.extensions import extensions_dir

        name = _safe_ext_id(name)
        if name:
            root = os.path.realpath(str(extensions_dir(os.path.dirname(self.data_path))))
            target = os.path.realpath(os.path.join(root, name))
            if os.path.dirname(target) == root and os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
        return self.get_extensions()

    def open_extensions_dir(self) -> None:
        from pwbrowser.extensions import extensions_dir

        d = str(extensions_dir(os.path.dirname(self.data_path)))
        os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def open_in_folder(self, path: str) -> None:
        """仅允许打开数据目录/下载目录（含已记录下载）内的文件夹，防任意网页滥用。"""
        p = os.path.abspath(path or "")
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        if not folder or not os.path.isdir(folder):
            return
        norm = os.path.normcase(os.path.abspath(folder))
        for root in self._open_roots():
            r = os.path.normcase(os.path.abspath(root))
            if norm == r or norm.startswith(r + os.sep):
                os.startfile(folder)
                return

    def get_downloads(self) -> list:
        out = []
        for d in self.data.get("downloads", []):
            if isinstance(d, dict):
                item = dict(d)
                item["size_text"] = _fmt_size(d.get("total") or 0)
                item["received_text"] = _fmt_size(d.get("received") or 0)
                out.append(item)
        return out

    def set_zoom(self, factor) -> float:
        try:
            z = float(factor)
        except (TypeError, ValueError):
            z = 1.0
        z = max(0.5, min(3.0, round(z, 2)))
        self.zoom = z
        fn = self._native_actions.get("zoom")
        if callable(fn):
            try:
                fn(z)
            except Exception:
                pass
        return z

    def save_pdf(self):
        return self._native("pdf")

    def save_mhtml(self):
        return self._native("mhtml")

    def clear_browsing_data(self) -> bool:
        return bool(self._native("clear_data"))

    def download_action(self, path: str, action: str) -> bool:
        if action not in ("pause", "resume", "cancel"):
            return False
        fn = self._native_actions.get("download_action")
        try:
            return bool(fn(path, action)) if callable(fn) else False
        except Exception:
            return False

    def set_group(self, i: int, name: str, color: str = "") -> dict:
        self.tabs.set_group(i, name, color)
        self._persist()
        return self.get_state()

    def rename_tab(self, i: int, title: str) -> dict:
        """重命名标签（dsurf ZenTabRenamer 对标）：持久化 title；空串恢复 url 代替页面标题。"""
        self.tabs.set_title(i, title)
        self._persist()
        return self.get_state()

    def set_tab_pinned(self, i: int, pinned: bool) -> dict:
        if 0 <= i < len(self.tabs.tabs):
            t = self.tabs.tabs[i]
            self.tabs.set_pinned(i, bool(pinned))
            if pinned and not t.pinned_url:
                t.pinned_url = t.url or (t.back[-1] if t.back else "")  # 固定瞬间记录 URL
            if not pinned:
                t.pinned_url = ""
            self._persist()
        return self.get_state()

    def move_tab(self, i: int, delta: int) -> dict:
        """相邻移动标签一步（Ctrl+Shift+PgUp/PgDn 左/右移，Chromium 对齐）。"""
        self.tabs.move(i, int(delta))
        self._persist()
        return self.get_state()

    def set_tab_muted(self, i: int, muted: bool) -> dict:
        if 0 <= i < len(self.tabs.tabs):
            self.tabs.tabs[i].muted = bool(muted)
            fn = self._native_actions.get("mute")
            if callable(fn):
                try:
                    fn(i, bool(muted))
                except Exception:
                    pass
            self._persist()
        return self.get_state()

    def translate_page(self):
        from pwbrowser.url import translate_url

        t = self.tabs.active()
        url = translate_url(t.url if t else "")
        if url:
            self.new_tab(url)
        return url

    def _native(self, action: str, *args):
        fn = self._native_actions.get(action)
        return fn(*args) if callable(fn) else None

    def screenshot(self):
        return self._native("screenshot")

    def print_page(self):
        return self._native("print")

    def devtools(self):
        return bool(self._native("devtools"))

    def find(self, text: str, forward=True, start=False):
        """Edge 原生页内查找（CDP FindInPage）：start 开新会话，forward 定方向，空文本收尾。"""
        fn = self._native_actions.get("find")
        if callable(fn):
            return fn(text, forward, start)
        return False

    def toggle_split(self):
        return self._native("split")

    def set_adblock(self, enabled: bool) -> bool:
        """广告/追踪拦截开关（settings.adblock 持久化 + 原生 CDP 立即生效）。"""
        self.data["settings"]["adblock"] = bool(enabled)
        self._persist()
        fn = self._native_actions.get("adblock")
        if not callable(fn):
            return True
        import time
        for _ in range(3):  # CDP 偶发抖动（导航/重载窗口期）→ 短暂重试
            try:
                if fn():
                    return True
            except Exception:
                pass
            time.sleep(0.15)
        return False

    _TRACK_LEVELS = ("off", "basic", "balanced", "strict")

    def set_profile_flag(self, key: str, enabled) -> bool:
        """设置 Profile 开关（settings[key] 持久化；native action 可选）。

        password_autosave / general_autofill 为布尔；tracking_prevention 为档位字符串。
        """
        if key == "tracking_prevention":
            v = str(enabled).lower()
            if v not in self._TRACK_LEVELS:
                return False
            self.data["settings"][key] = v
        elif key in ("password_autosave", "general_autofill"):
            self.data["settings"][key] = bool(enabled)
        else:
            return False
        self._persist()
        fn = self._native_actions.get(key)
        try:
            return bool(fn()) if callable(fn) else True
        except Exception:
            return False

    # --- 用户脚本（扩展能力替代）---
    def user_scripts(self) -> list:
        d = os.path.join(os.path.dirname(self.data_path), "user_scripts")
        out = []
        if not os.path.isdir(d):
            return out
        for f in sorted(os.listdir(d)):
            if f.endswith(".js"):
                try:
                    with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                        out.append(fh.read())
                except Exception:
                    pass
        return out

    # --- 内部 ---
    def _resolve(self, raw: str):
        engine = u.ENGINES.get(self.data["settings"]["engine"], u.ENGINES[u.DEFAULT_ENGINE])
        return u.normalize_url(raw, engine)

    _NEWTAB_RE = re.compile(r"^https?://127\.0\.0\.1:\d+/newtab$")
    _EXT_RE = re.compile(r"^https?://127\.0\.0\.1:\d+/extensions$")

    def _canon_newtab(self) -> None:
        """会话恢复时把旧端口的内部页 URL 归一为 pwb://…（随机端口不可复用）。"""
        def canon(u: str) -> str:
            if self._NEWTAB_RE.match(u or ""):
                return NEWTAB
            if self._EXT_RE.match(u or ""):
                return EXTENSIONS
            return u

        for t in self.tabs.tabs:
            t.url = canon(t.url)
            t.back = [canon(x) for x in t.back]
            t.forward = [canon(x) for x in t.forward]
        for b in self.data.get("bookmarks", []):
            if isinstance(b, dict) and b.get("url"):
                b["url"] = canon(b["url"])
        for h in self.data.get("history", []):
            if isinstance(h, dict) and h.get("url"):
                h["url"] = canon(h["url"])
        home = self.data["settings"].get("home")
        if isinstance(home, str) and self._NEWTAB_RE.match(home):
            self.data["settings"]["home"] = NEWTAB

    def _canon_url(self, url: str) -> str:
        if self._NEWTAB_RE.match(url or ""):
            return NEWTAB
        if self._EXT_RE.match(url or ""):
            return EXTENSIONS
        return url

    def _target(self, url: str) -> str:
        """内部地址映射：pwb://newtab / pwb://extensions → 本地服务 URL（未启动服务时为空串）。"""
        if url == NEWTAB:
            return self.start_url or ""
        if url == EXTENSIONS:
            return self.start_ext_url or url
        return url

    def _after_navigate(self, url: str) -> None:
        url = self._target(url)
        tab = self.tabs.active()
        if tab and url:
            tab.url = url
        if not url:
            self._persist()
            return
        if not self.data["settings"].get("private") and url != self.start_url:
            store.record_history(self.data, url, tab.title if tab else "")
            self._last_hist_url = url
        current = (self.nav_state or {}).get("url") or self._loaded_url
        self._persist()
        # 预置导航态：页面加载完成时 on_nav 若发现 URL/前进后退态一致则不重复写盘
        self.nav_state = {
            "url": url,
            "can_back": self.tabs.can_back(),
            "can_forward": self.tabs.can_forward(),
        }
        # pywebview 的 load_url 会先清空 _pywebviewready 等事件；WebView2 对“同一 URL”不会真正导航
        # → 桥接永不重建、js_api Promise 挂起（“新建标签/主页无反应/丢工具栏”根因）。
        # 同 URL 改为原生 Reload（真实导航，会重新注入桥接）。
        if url == current and self._native("reload"):
            self._loaded_url = url
            return
        self._loaded_url = url
        self.loading = True
        self.window.load_url(url)

    def _persist(self) -> None:
        self.data["session"] = self.tabs.state()
        store.save_data(self.data_path, self.data)

    # --- 扩展安装：本地 .crx / 商店（对标 SimpleBrowser）---
    def install_extension_file(self, crx_path: str, name: str = "") -> list:
        from pwbrowser.extensions import extensions_dir, scan_extensions, unpack_crx
        from pathlib import Path
        import re

        if not name:
            name = Path(crx_path).stem
        # 防路径穿越：name 仅允许 [A-Za-z0-9_.-]，不得含 .. / / 等特殊字符
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            return []
        dest = os.path.join(str(extensions_dir(os.path.dirname(self.data_path))), name)
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        if not unpack_crx(crx_path, dest):
            return []
        self._persist()
        fn = self._native_actions.get("ext_reload")
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
        return scan_extensions(extensions_dir(os.path.dirname(self.data_path)))

    def install_extension_store(self, ext_id: str, store: str = "chrome") -> list:
        from pwbrowser.extensions import extensions_dir, scan_extensions, store_crx_url, unpack_crx, valid_store_id

        if not valid_store_id(ext_id):
            return []
        tmp = Path(tempfile.gettempdir()) / f"pwb-{ext_id}.crx"
        try:
            with urllib.request.urlopen(store_crx_url(ext_id, store, self.browser_version), timeout=30) as r, \
                    open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
        except Exception:
            try:
                tmp.unlink()
            except OSError:
                pass
            return []
        dest = os.path.join(str(extensions_dir(os.path.dirname(self.data_path))), ext_id[:9])
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        if not unpack_crx(tmp, dest):
            try:
                tmp.unlink()
            except OSError:
                pass
            return []
        try:
            tmp.unlink()
        except OSError:
            pass
        self._persist()
        fn = self._native_actions.get("ext_reload")
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
        return scan_extensions(extensions_dir(os.path.dirname(self.data_path)))

    def install_extension_file_b64(self, b64: str, name: str = "") -> list:
        """前端 <input type=file> 以 base64 过桥传二进制 CRX（FileReader.readAsArrayBuffer）。"""
        import base64 as _b64

        try:
            raw = _b64.b64decode(b64 or "", validate=False)
        except Exception:
            return []
        if len(raw) < 16:
            return []
        tmp = Path(tempfile.gettempdir()) / "pwb-upload.crx"
        try:
            with open(tmp, "wb") as f:
                f.write(raw)
        except OSError:
            return []
        return self.install_extension_file(str(tmp), name or "uploaded")

    def install_extension_folder_b64(self, files: dict, name: str = "") -> list:
        """从本地文件夹安装未打包扩展：{相对路径: base64}；必须含根级 manifest.json；防路径穿越。"""
        import base64 as _b64

        from pwbrowser.extensions import extensions_dir, read_manifest, scan_extensions

        if not isinstance(files, dict) or "manifest.json" not in files:
            return []
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name or ""):
            return []
        entries = []
        for rel, b64 in files.items():
            rel = str(rel or "").replace("\\", "/")
            if not rel or rel.startswith("/") or any(part.startswith("..") for part in rel.split("/")) or ":" in rel:
                return []
            try:
                raw = _b64.b64decode(b64 or "")
            except Exception:
                return []
            entries.append((rel, raw))
        dest = Path(extensions_dir(os.path.dirname(self.data_path))) / name
        if dest.is_dir():
            shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        for rel, raw in entries:
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "wb") as f:
                f.write(raw)
        if read_manifest(dest / "manifest.json") is None:
            shutil.rmtree(dest, ignore_errors=True)
            return []
        self._persist()
        fn = self._native_actions.get("ext_reload")
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
        return scan_extensions(extensions_dir(os.path.dirname(self.data_path)))


def _ext_icon_data_uri(ext_dir) -> str:
    """读扩展图标（icons 或 action.default_icon 的首选尺寸）为 data URI；缺失返回 ''。"""
    import base64

    from pwbrowser.extensions import read_manifest

    m = read_manifest(ext_dir / "manifest.json")
    if m is None:
        return ""
    icon_rel = ""
    icons = m.get("icons")
    if isinstance(icons, dict) and icons:
        try:
            icon_rel = str(icons.get("16") or icons.get(sorted(icons)[0]) or "")
        except Exception:
            icon_rel = ""
    if not icon_rel:
        act = m.get("action") or m.get("browser_action") or {}
        if isinstance(act, dict):
            di = act.get("default_icon")
            if isinstance(di, str):
                icon_rel = di
            elif isinstance(di, dict) and di:
                icon_rel = str(di.get("16") or di.get(sorted(di)[0]) or "")
    if not icon_rel or icon_rel.startswith(("http://", "https://")) or ".." in icon_rel.replace("\\", "/").split("/"):
        return ""
    p = ext_dir / icon_rel
    try:
        raw = p.read_bytes()
    except OSError:
        return ""
    ext = p.suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/svg+xml" if ext == ".svg" else "image/x-icon")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _fmt_size(n) -> str:
    """字节数 → 可读大小（Edge/Chrome 下载面板对齐）。"""
    try:
        n = float(n or 0)
    except (TypeError, ValueError):
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return (f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}")
        n /= 1024
    return ""
