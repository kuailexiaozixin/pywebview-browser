"""js_api 控制器测试（窗口用 stub 替身，只断言自身状态）。"""
import pytest
from pathlib import Path

from pwbrowser import controller as C


class FakeWindow:
    def __init__(self):
        self.urls = []
        self.js = []
        self.returns = {}

    def load_url(self, url):
        self.urls.append(url)

    def run_js(self, script):
        self.js.append(script)

    def evaluate_js(self, script, callback=None):
        if callback and script in self.returns:
            callback(self.returns[script])


@pytest.fixture
def ctl(tmp_path):
    return C.Controller(FakeWindow(), tmp_path / "data.json")


def test_navigate_normalizes_url(ctl):
    ctl.navigate("example.com")
    assert ctl.window.urls[-1] == "https://example.com"


def test_navigate_search_fallback(ctl):
    ctl.navigate("hello world")
    assert ctl.window.urls[-1].startswith("https://www.bing.com/search?q=")


def test_navigate_records_history(ctl):
    ctl.navigate("https://a.com")
    assert ctl.data["history"][-1]["url"] == "https://a.com"


def test_go_back(ctl):
    ctl.navigate("https://a.com")
    ctl.navigate("https://b.com")
    ctl.go_back()
    assert ctl.window.urls[-1] == "https://a.com"


def test_activate_tab_reloads_url(ctl):
    ctl.new_tab("https://a.com")
    ctl.new_tab("https://b.com")
    ctl.activate_tab(1)
    assert ctl.window.urls[-1] == "https://a.com"


def test_close_tab(ctl):
    ctl.new_tab("https://a.com")
    n = len(ctl.get_state()["tabs"])
    ctl.close_tab()
    assert len(ctl.get_state()["tabs"]) == n - 1


def test_close_tab_returns_state(ctl):
    """close_tab 返回最新 state：前端关后台标签后无需导航即可重渲染（修复关闭后台标签 UI 不刷新）。"""
    n0 = len(ctl.get_state()["tabs"])
    ctl.new_tab("https://a.com")
    ctl.new_tab("https://b.com")
    st = ctl.close_tab(n0)  # 关活动页左侧的背景标签（保持其余不动）
    assert isinstance(st, dict)
    assert len(st["tabs"]) == n0 + 1
    assert st["tabs"][st["active"]]["url"] == ctl.tabs.active().url


def test_set_title_persists(ctl, tmp_path):
    ctl.navigate("https://a.com")
    ctl.set_title("Page A")
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_state()["title"] == "Page A"


def test_report_injection_records_payload(ctl):
    assert ctl.last_injection is None
    ctl.report_injection({"toolbar": True, "tabs": 2})
    assert ctl.last_injection == {"toolbar": True, "tabs": 2}


def test_toggle_bookmark(ctl):
    ctl.navigate("https://a.com")
    assert ctl.toggle_bookmark() is True
    assert ctl.toggle_bookmark() is False
    assert ctl.get_bookmarks() == []


def test_ntp_bookmark_canonicalized(ctl):
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.navigate("pwb://newtab")
    assert ctl.toggle_bookmark() is True
    assert ctl.get_bookmarks()[0]["url"] == "pwb://newtab"
    assert ctl.toggle_bookmark() is False
    assert ctl.get_bookmarks() == []


def test_canon_newtab_rewrites_bookmarks_history_home(tmp_path):
    import json

    p = tmp_path / "data.json"
    p.write_text(json.dumps({
        "settings": {"home": "http://127.0.0.1:111/newtab"},
        "bookmarks": [{"url": "http://127.0.0.1:111/newtab", "title": "N"}],
        "history": [{"url": "http://127.0.0.1:222/newtab", "title": "H", "ts": 1}],
    }), encoding="utf-8")
    c = C.Controller(FakeWindow(), p)
    assert c.data["settings"]["home"] == "pwb://newtab"
    assert c.data["bookmarks"][0]["url"] == "pwb://newtab"
    assert c.data["history"][0]["url"] == "pwb://newtab"


def test_get_extensions_lists_installed(ctl, tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        json.dumps({"manifest_version": 3, "name": "Demo Ext", "version": "1.2"}), encoding="utf-8"
    )
    assert ctl.get_extensions() == [{"id": "demo", "name": "Demo Ext", "version": "1.2",
                                     "description": "", "manifest_version": 3, "enabled": True,
                                     "pinned": False, "icon": ""}]


def test_session_restores_tabs(ctl, tmp_path):
    ctl.new_tab("https://a.com")
    ctl.new_tab("https://b.com")
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    urls = [t["url"] for t in c2.get_state()["tabs"]]
    assert "https://a.com" in urls and "https://b.com" in urls


def test_save_settings(ctl):
    ctl.save_settings({"home": "https://example.com", "engine": "google"})
    assert ctl.data["settings"]["home"] == "https://example.com"
    assert ctl.data["settings"]["engine"] == "google"


def test_user_scripts_injected_on_load(ctl, tmp_path):
    (tmp_path / "user_scripts").mkdir()
    (tmp_path / "user_scripts" / "a.js").write_text("console.log('a')", encoding="utf-8")
    assert "console.log('a')" in ctl.user_scripts()


def test_get_state_shape(ctl):
    s = ctl.get_state()
    for key in ("tabs", "active", "can_back", "can_forward", "url", "title"):
        assert key in s


def test_set_group_persists(ctl, tmp_path):
    ctl.new_tab("https://a.com")
    st = ctl.set_group(1, "组1", "#d13438")
    assert st["tabs"][1]["group"] == "组1" and st["tabs"][1]["color"] == "#d13438"
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_state()["tabs"][1]["group"] == "组1"


def test_private_mode_skips_history(ctl):
    ctl.save_settings({"private": True})
    ctl.navigate("https://secret.example")
    assert ctl.data["history"] == []
    assert ctl.get_state()["private"] is True
    ctl.save_settings({"private": False})
    ctl.navigate("https://ok.example")
    assert ctl.data["history"][-1]["url"] == "https://ok.example"


def test_translate_page_opens_new_tab(ctl):
    ctl.navigate("https://example.com/en")
    url = ctl.translate_page()
    assert url and "translatetheweb.com" in url and "example.com" in url
    assert len(ctl.get_state()["tabs"]) == 2
    assert ctl.window.urls[-1] == url


def test_translate_page_none_on_non_http(ctl):
    ctl.tabs.active().url = "file:///C:/x.html"
    assert ctl.translate_page() is None


def test_remove_extension_safe(ctl, tmp_path):
    import json

    for name in ("demo", "keep"):
        d = tmp_path / "extensions" / name
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": name, "version": "1"}), encoding="utf-8")
    assert [e["id"] for e in ctl.remove_extension("demo")] == ["keep"]
    # 路径穿越/非法名不删除任何东西
    out = ctl.remove_extension("../extensions/keep")
    assert [e["id"] for e in out] == ["keep"]
    assert ctl.remove_extension("../keep") == out and (tmp_path / "extensions" / "keep").is_dir()


def test_remove_extension_non_ascii_or_space_name(ctl, tmp_path):
    """文件夹名含非 ASCII/空格（如「篡改猴测试版 5.6.6242」「… (1)」）也能删除/启停；穿越仍被拒。"""
    import json

    names = ["篡改猴测试版 5.6.6242", "篡改猴测试版 5.6.6242 (1)"]
    for name in names:
        d = tmp_path / "extensions" / name
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": name, "version": "1"}), encoding="utf-8")
    assert set(e["id"] for e in ctl.remove_extension(names[0])) == {names[1]}
    assert (tmp_path / "extensions" / names[1]).is_dir()
    # 启停对非 ASCII 名也生效（此前 ASCII-only 守卫会静默失效）
    out = ctl.set_extension_enabled(names[1], False)
    assert [e for e in out if e["id"] == names[1]][0]["enabled"] is False
    # 目录穿越仍被拒：keep 目录不被误删
    keep = tmp_path / "extensions" / "keep"
    keep.mkdir(parents=True)
    (keep / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "keep", "version": "1"}), encoding="utf-8")
    ctl.remove_extension("../keep")
    assert keep.is_dir()


def test_native_actions_dispatch(ctl):
    calls = []
    ctl._native_actions = {"screenshot": lambda: calls.append("s") or "p.png", "print": lambda: calls.append("p"), "split": lambda: True}
    assert ctl.screenshot() == "p.png"
    assert ctl.print_page() is None
    assert ctl.toggle_split() is True
    assert calls == ["s", "p"]


def test_find_turns_on_and_invokes_native(ctl):
    calls = []
    ctl._native_actions = {"find": lambda t, fw=True, st=False: calls.append((t, fw, st)) or True}
    assert ctl.find("python") is True
    assert ctl.find("PY", forward=False, start=True) is True
    assert calls == [("python", True, False), ("PY", False, True)]

    ctl._native_actions = {}
    assert ctl.find("python") is False


def test_set_adblock_persists_and_invokes_native(ctl):
    calls = []
    ctl._native_actions = {"adblock": lambda: calls.append(1) or True}
    assert ctl.set_adblock(True) is True
    assert ctl.data["settings"]["adblock"] is True
    assert ctl.set_adblock(False) is True
    assert ctl.data["settings"]["adblock"] is False
    assert calls == [1, 1]
    ctl._native_actions = {}
    assert ctl.set_adblock(True) is True  # 仅持久化也算成功
    from pwbrowser.store import record_download

    record_download(ctl.data, "https://a/x.zip", "C:/dl/x.zip")
    assert ctl.get_downloads()[0]["path"] == "C:/dl/x.zip"


def test_window_assignment_marks_nonserializable(tmp_path):
    class W:
        pass

    ctl = C.Controller(None, tmp_path / "data.json")
    w = W()
    ctl.window = w
    assert getattr(w, "_serializable", True) is False
    assert getattr(ctl.tabs, "_serializable", True) is False


def test_init_window_also_marked(tmp_path):
    class W:
        pass

    w = W()
    ctl = C.Controller(w, tmp_path / "data.json")
    assert ctl.window is w
    assert getattr(w, "_serializable", True) is False


def test_newtab_maps_to_start_url(ctl):
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.navigate("pwb://newtab")
    assert ctl.window.urls[-1] == ctl.start_url
    st = ctl.get_state()
    assert st["url"] == ctl.start_url and st["start"] == ctl.start_url


def test_new_tab_defaults_to_start_url(ctl):
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.new_tab()
    assert ctl.window.urls[-1] == ctl.start_url


def test_new_tab_returns_state(ctl):
    """new_tab 返回最新 state：前端立即重渲染（修复：同 URL 跳过加载时标签条需等 900ms 轮询才更新）。"""
    ctl.start_url = "http://127.0.0.1:9/newtab"
    st = ctl.new_tab()
    assert isinstance(st, dict)
    assert len(st["tabs"]) == len(ctl.tabs.tabs)
    assert st["active"] == ctl.tabs.index



def test_newtab_without_server_is_safe(ctl):
    ctl.start_url = ""
    ctl.navigate("pwb://newtab")
    assert ctl.window.urls == []


def test_default_home_is_newtab(ctl):
    from pwbrowser.store import DEFAULTS

    assert DEFAULTS["settings"]["home"] == "pwb://newtab"


def test_native_back_preferred_over_stack(ctl):
    ctl.navigate("https://a.com")
    ctl.window.urls.clear()
    ctl._native_actions = {"back": lambda: True, "reload": lambda: True, "forward": lambda: False}
    ctl.go_back()
    ctl.reload()
    assert ctl.window.urls == []


def test_get_state_prefers_nav_state(ctl):
    ctl.navigate("https://a.com")
    ctl.nav_state = {"url": "https://b.com", "can_back": True, "can_forward": True}
    st = ctl.get_state()
    assert st["url"] == "https://b.com"
    assert st["can_back"] is True and st["can_forward"] is True


def test_nav_state_provisional_after_navigate(ctl):
    ctl.nav_state = {"url": "https://x.com", "can_back": True, "can_forward": False}
    ctl.navigate("https://a.com")
    assert ctl.nav_state["url"] == "https://a.com"
    assert ctl._last_hist_url == "https://a.com"


def test_open_in_folder_allowlist(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("os.startfile", lambda p: opened.append(p))
    ctl = C.Controller(FakeWindow(), tmp_path / "data" / "data.json")
    shots = tmp_path / "data" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "a.png").write_text("x", encoding="utf-8")
    ctl.open_in_folder(str(shots / "a.png"))
    assert opened and opened[0].endswith("screenshots")
    opened.clear()
    secret = tmp_path / "secret"
    secret.mkdir()
    ctl.open_in_folder(str(secret / "x.txt"))
    assert opened == []
    from pwbrowser.store import record_download

    dl = tmp_path / "dl"
    dl.mkdir()
    f = dl / "x.zip"
    f.write_text("z", encoding="utf-8")
    record_download(ctl.data, "https://e/x.zip", str(f))
    ctl.open_in_folder(str(f))
    assert opened and opened[0].endswith("dl")


def test_set_title_updates_history_title(ctl):
    ctl.navigate("https://a.com")
    ctl.set_title("Page A")
    assert ctl.data["history"][-1]["title"] == "Page A"


def test_session_restores_newtab_alias(tmp_path):
    import json

    p = tmp_path / "s2.json"
    p.write_text(
        json.dumps({
            "session": {
                "tabs": [{
                    "url": "http://127.0.0.1:51234/newtab", "title": "新标签页",
                    "back": ["http://127.0.0.1:111/newtab", "https://x.com"], "forward": [],
                }],
                "index": 0,
            }
        }),
        encoding="utf-8",
    )
    c2 = C.Controller(FakeWindow(), p)
    t = c2.tabs.active()
    assert t.url == "pwb://newtab"
    assert t.back == ["pwb://newtab", "https://x.com"]
    c2.start_url = "http://127.0.0.1:9/newtab"
    assert c2._target(t.url) == c2.start_url


def test_reopen_closed_tab_lifo(ctl):
    ctl.navigate("https://a.com")
    ctl.close_tab()
    ctl.reopen_tab()
    assert ctl.tabs.active().url == "https://a.com"
    n = len(ctl.get_state()["tabs"])
    ctl.reopen_tab()
    assert len(ctl.get_state()["tabs"]) == n


def test_get_state_has_favicon_audio_defaults(ctl):
    st = ctl.get_state()
    assert st["favicon"] == "" and st["audio"] is False
    ctl.favicon = "data:image/png;base64,AAA"
    ctl.audio = True
    st = ctl.get_state()
    assert st["favicon"].startswith("data:image/") and st["audio"] is True


def test_download_action_validates_and_dispatches(ctl):
    calls = []
    ctl._native_actions = {"download_action": lambda p, a: calls.append((p, a)) or True}
    assert ctl.download_action("C:/dl/x.zip", "pause") is True
    assert ctl.download_action("C:/dl/x.zip", "resume") is True
    assert ctl.download_action("C:/dl/x.zip", "cancel") is True
    assert calls == [("C:/dl/x.zip", "pause"), ("C:/dl/x.zip", "resume"), ("C:/dl/x.zip", "cancel")]
    assert ctl.download_action("C:/dl/x.zip", "evil") is False
    ctl._native_actions = {}
    assert ctl.download_action("C:/dl/x.zip", "pause") is False


def test_set_zoom_clamps_and_dispatches(ctl):
    got = []
    ctl._native_actions = {"zoom": lambda z: got.append(z)}
    assert ctl.set_zoom(1.5) == 1.5
    assert ctl.set_zoom("bad") == 1.0
    assert ctl.set_zoom(99) == 3.0
    assert ctl.set_zoom(0.1) == 0.5
    assert ctl.set_zoom(1.23456) == 1.23
    assert got == [1.5, 1.0, 3.0, 0.5, 1.23]
    assert ctl.get_state()["zoom"] == 1.23


def test_save_pdf_and_clear_data_dispatch(ctl):
    ctl._native_actions = {"pdf": lambda: "C:/x.pdf", "clear_data": lambda: True}
    assert ctl.save_pdf() == "C:/x.pdf"
    assert ctl.clear_browsing_data() is True
    ctl._native_actions = {}
    assert ctl.save_pdf() is None
    assert ctl.clear_browsing_data() is False


def test_remove_bookmark(ctl):
    ctl.navigate("https://a.com")
    ctl.toggle_bookmark()
    assert ctl.remove_bookmark("https://a.com") is True
    assert ctl.remove_bookmark("https://a.com") is False
    assert ctl.get_bookmarks() == []


def test_set_extension_enabled_persists_and_dispatches(ctl, tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Demo", "version": "1"}), encoding="utf-8")
    got = []
    ctl._native_actions = {"ext_toggle": lambda eid, en: got.append((eid, en))}
    out = ctl.set_extension_enabled("demo", False)
    assert out[0]["enabled"] is False
    assert got == [("demo", False)]
    assert ctl.data["extensions_disabled"] == ["demo"]
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_extensions()[0]["enabled"] is False
    out2 = ctl.set_extension_enabled("demo", True)
    assert out2[0]["enabled"] is True and ctl.data["extensions_disabled"] == []
    # 非法/不存在的 id 不改变状态、不调用原生
    ctl.set_extension_enabled("../demo", False)
    ctl.set_extension_enabled("nope", False)
    assert got == [("demo", False), ("demo", True)]


def test_get_history_query_filter(ctl):
    ctl.navigate("https://alpha.example")
    ctl.navigate("https://beta.example")
    ctl.set_title("Beta 页面")
    assert [h["url"] for h in ctl.get_history()] == ["https://beta.example", "https://alpha.example"]
    assert [h["url"] for h in ctl.get_history(query="BETA")] == ["https://beta.example"]
    assert [h["url"] for h in ctl.get_history(query="alpha")] == ["https://alpha.example"]
    assert [h["url"] for h in ctl.get_history(1)] == ["https://beta.example"]
    assert ctl.get_history(query="zzz") == []


def test_get_history_limit_zero_or_negative_returns_empty(ctl):
    for i in range(3):
        ctl.navigate(f"https://x{i}.example")
    assert ctl.get_history(0) == []
    assert ctl.get_history(-1) == []
    assert [h["url"] for h in ctl.get_history(2)] == ["https://x2.example", "https://x1.example"]


def test_remove_history_persists(ctl, tmp_path):
    ctl.navigate("https://a.com")
    assert len(ctl.data["history"]) == 1
    ts = ctl.data["history"][0]["ts"]
    assert ctl.remove_history("https://a.com", ts) is True
    assert ctl.data["history"] == []
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.data["history"] == []
    assert ctl.remove_history("https://a.com", ts) is False


def test_export_and_import_bookmarks(ctl, tmp_path):
    ctl.navigate("https://a.com")
    ctl.toggle_bookmark()
    path = ctl.export_bookmarks()
    assert path and Path(path).is_file()
    text = Path(path).read_text(encoding="utf-8")
    assert "NETSCAPE-Bookmark-file-1" in text and "https://a.com" in text

    n = ctl.import_bookmarks('<DL><DT><A HREF="https://b.com">B</A><DT><A HREF="https://a.com">dup</A></DL>')
    assert n == 1
    assert [b["url"] for b in ctl.get_bookmarks()] == ["https://a.com", "https://b.com"]
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert [b["url"] for b in c2.get_bookmarks()] == ["https://a.com", "https://b.com"]
    assert ctl.import_bookmarks("not a bookmark file") == 0
    assert ctl.import_bookmarks("") == 0


def test_update_bookmark_and_clear_downloads_persist(ctl, tmp_path):
    from pwbrowser.store import record_download

    ctl.navigate("https://a.com")
    ctl.toggle_bookmark()
    assert ctl.update_bookmark("https://a.com", "https://a.com", "Renamed") is True
    record_download(ctl.data, "https://e/x.zip", "C:/dl/x.zip", "completed")
    assert ctl.clear_finished_downloads() == 1
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_bookmarks()[0]["title"] == "Renamed"
    assert c2.get_downloads() == []
    assert ctl.save_mhtml() is None  # 无原生动作时安全返回 None


def test_same_url_navigation_uses_native_reload(ctl):
    reloads = []
    ctl._native_actions = {"reload": lambda: reloads.append(1) or True}
    ctl.navigate("https://a.com")
    assert ctl.window.urls == ["https://a.com"]
    # 模拟页面加载完成后钩子记录当前 URL（同 URL 再次导航）
    ctl._loaded_url = "https://a.com"
    ctl.navigate("https://a.com")
    assert ctl.window.urls == ["https://a.com"]  # 不再走 load_url（避免清空桥接事件）
    assert len(reloads) == 1


def test_new_tab_same_as_current_skips_navigation(ctl):
    reloads = []
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl._native_actions = {"reload": lambda: reloads.append(1) or True}
    ctl._loaded_url = ctl.start_url
    ctl.new_tab()
    assert ctl.window.urls == [] and reloads == []  # 同 URL 新标签不重载
    assert len(ctl.get_state()["tabs"]) == 2


def test_activate_same_url_tab_skips_navigation(ctl):
    ctl.new_tab("https://a.com")
    ctl.new_tab("https://a.com")  # 两个同 URL 标签；当前显示 https://a.com
    before = len(ctl.window.urls)
    ctl.activate_tab(0)
    assert len(ctl.window.urls) == before  # 同 URL 切换不重载


def test_same_url_without_native_falls_back_to_load_url(ctl):
    ctl.navigate("https://a.com")
    ctl._loaded_url = "https://a.com"
    ctl.navigate("https://a.com")
    assert ctl.window.urls == ["https://a.com", "https://a.com"]


def test_close_other_tabs(ctl):
    ctl.new_tab("https://b.com")
    ctl.new_tab("https://c.com")
    assert len(ctl.get_state()["tabs"]) == 3
    ctl.close_other_tabs(1)
    st = ctl.get_state()
    assert len(st["tabs"]) == 1 and st["tabs"][0]["url"] == "https://b.com"
    assert st["url"] == "https://b.com"
    ctl.close_other_tabs(9)  # 越界 no-op
    assert len(ctl.get_state()["tabs"]) == 1
    ctl.reopen_tab()
    assert len(ctl.get_state()["tabs"]) == 2


def test_close_other_tabs_keeps_pinned(ctl):
    """关闭其他标签页不得关闭固定标签（Edge 行为）。"""
    ctl.set_tab_pinned(0, True)
    ctl.new_tab("https://b.com")
    ctl.close_other_tabs(1)
    st = ctl.get_state()
    urls = [t["url"] for t in st["tabs"]]
    assert len(urls) == 2 and "https://b.com" in urls  # 固定标签 + 保留标签
    assert st["tabs"][0]["pinned"] is True


def test_close_tabs_right(ctl):
    """关闭右侧标签页（Edge/Chrome 右键菜单）：保留锚点及其左侧全部，右侧关闭（固定标签除外）；
    活动标签若在右侧被关则留在最右存活标签（Edge：活动标签保持可见）。"""
    n0 = len(ctl.get_state()["tabs"])  # 初始 newtab 标签
    for u in ("https://a.com", "https://b.com", "https://c.com", "https://d.com"):
        ctl.new_tab(u)
    anchor = n0 + 1  # b 为锚点
    ctl.activate_tab(anchor)
    st = ctl.close_tabs_right(anchor)
    urls = [t["url"] for t in st["tabs"]]
    assert urls == ["pwb://newtab", "https://a.com", "https://b.com"], urls  # 初始+锚点+左侧保留，右侧关闭
    assert st["active"] == anchor  # 活动标签是锚点 → 保持
    # 活动标签在右侧被关：留在最右存活标签
    for u in ("https://c.com", "https://d.com", "https://e.com"):
        ctl.new_tab(u)
    st = ctl.close_tabs_right(anchor)  # 活动=d（右侧）→ 留在锚点
    assert st["active"] == anchor
    assert len(st["tabs"]) == 3  # 锚点 + 左侧 2 + 无右侧
    # 固定标签不受影响
    ctl.set_tab_pinned(0, True)
    st = ctl.close_tabs_right(2)
    assert st["tabs"][0]["pinned"] is True
    assert ctl.close_tabs_right(9) is not None  # 越界安全


def test_close_tabs_right_identity_among_identical_tabs(ctl):
    """回归：活动标签在右侧被关时，新活动位置按对象同一性解析——
    多枚同字段标签（如多个同 URL 新建标签）下，值相等会把活动误落到第一个相等标签。"""
    n0 = len(ctl.get_state()["tabs"])
    for _ in range(4):
        ctl.new_tab("https://a.example")  # 4 枚字段完全相同的标签
    st = ctl.close_tabs_right(n0 + 2)  # 活动 = 最后一枚（右侧被关）→ 留在最右存活标签
    assert st["active"] == n0 + 2  # 修复前 list.index() 值相等误命中第一个同 URL 标签


def test_reorder_bookmark_persists(ctl, tmp_path):
    for u in ("https://a.com", "https://b.com"):
        ctl.navigate(u)
        ctl.toggle_bookmark()
    assert ctl.reorder_bookmark(1, 0) is True
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert [b["url"] for b in c2.get_bookmarks()] == ["https://b.com", "https://a.com"]
    assert ctl.reorder_bookmark(0, 5) is False


def test_reload_extensions_dispatches(ctl, tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Demo", "version": "1"}), encoding="utf-8")
    calls = []
    ctl._native_actions = {"ext_reload": lambda: calls.append(1) or True}
    out = ctl.reload_extensions()
    assert calls == [1]
    assert len(out) == 1 and out[0]["id"] == "demo"
    ctl._native_actions = {}
    assert len(ctl.reload_extensions()) == 1  # 无原生动作时安全返回列表


def test_low_mem_setting_persists(ctl, tmp_path):
    assert ctl.get_settings()["low_mem"] is False
    ctl.save_settings({"low_mem": True})
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_settings()["low_mem"] is True


def test_toggle_private_flips_setting(ctl):
    assert ctl.get_settings()["private"] is False
    assert ctl.toggle_private()["private"] is True
    assert ctl.toggle_private()["private"] is False


def test_fullscreen_dispatches_native(ctl):
    calls = []
    ctl._native_actions = {"fullscreen": lambda: calls.append(1) or True}
    assert ctl.toggle_fullscreen() is True
    assert calls == [1]
    ctl._native_actions = {}
    assert ctl.toggle_fullscreen() is None


def test_duplicate_tab_creates_active_copy(ctl):
    ctl.new_tab("https://a.com")
    before = len(ctl.get_state()["tabs"])
    st = ctl.duplicate_tab(before - 1)
    assert len(st["tabs"]) == before + 1
    assert st["tabs"][-1]["url"] == "https://a.com"
    assert st["active"] == before
    assert ctl.duplicate_tab(9)["active"] == before  # 越界 no-op


def test_pinned_tab_close_resets_to_pinned_url(ctl):
    """固定标签关闭 = 重置到固定 URL（Edge/Chrome/dsurf ZenPinnedTabManager 对标）：
    固定瞬间记录 URL，关闭时恢复该 URL（不进最近关闭列表）。"""
    n0 = len(ctl.get_state()["tabs"])
    ctl.new_tab("https://a.example")
    ctl.new_tab("https://b.example")
    pin = n0 + 1
    ctl.set_tab_pinned(pin, True)
    # Edge 语义：固定标签归位到最左，重新定位其索引
    pin = next(i for i, t in enumerate(ctl.get_state()["tabs"]) if t["url"] == "https://b.example" and t["pinned"])
    ctl.activate_tab(pin)
    ctl.navigate("https://b.example/sub")  # 固定后仍导航离开固定页
    st = ctl.close_tab(pin)
    urls = [t["url"] for t in st["tabs"]]
    assert urls[pin] == "https://b.example", urls  # 恢复固定 URL
    assert st["tabs"][pin]["pinned"] is True
    assert st["tabs"][pin]["pinned_url"] == "https://b.example"  # get_state 必须带 pinned_url（前端/持久化可见）
    assert ctl.get_recent_closed() == []  # 不进最近关闭（Ctrl+Shift+T 不重开固定标签）


def test_unpinned_tab_close_still_recorded(ctl):
    """非固定标签关闭照旧进最近关闭列表。"""
    n0 = len(ctl.get_state()["tabs"])
    ctl.new_tab("https://a.example")
    ctl.new_tab("https://b.example")
    st = ctl.close_tab(n0 + 1)
    urls = [t["url"] for t in st["tabs"]]
    assert urls[n0] == "https://a.example"  # 活动标签保持
    assert ctl.get_recent_closed() == [("https://b.example", "")]


def test_set_tab_pinned_and_muted_persist(ctl, tmp_path):
    ctl.new_tab("https://a.com")
    st = ctl.set_tab_pinned(0, True)
    assert st["tabs"][0]["pinned"] is True
    st = ctl.set_tab_muted(0, True)
    assert st["tabs"][0]["muted"] is True
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_state()["tabs"][0]["pinned"] is True
    assert c2.get_state()["tabs"][0]["muted"] is True
    assert ctl.set_tab_pinned(9, True)["tabs"][0]["pinned"] is True  # 越界 no-op
    got = []
    ctl._native_actions = {"mute": lambda i, m: got.append((i, m))}
    assert ctl.set_tab_muted(0, False)["tabs"][0]["muted"] is False
    assert got == [(0, False)]


def test_reorder_tab_persists(ctl, tmp_path):
    ctl.new_tab("https://b.com")
    st = ctl.reorder_tab(0, 1)
    urls = [t["url"] for t in st["tabs"]]
    assert urls == ["https://b.com", "pwb://newtab"]
    assert st["active"] == 0 and st["url"] == "https://b.com"
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert [t["url"] for t in c2.get_state()["tabs"]] == ["https://b.com", "pwb://newtab"]


def test_get_history_skips_malformed_entries(ctl):
    ctl.data["history"] = [{"url": "https://a.com", "ts": 1}, "garbage", {"url": "https://b.com", "ts": 2}]
    assert [h["url"] for h in ctl.get_history()] == ["https://b.com", "https://a.com"]


def test_get_downloads_skips_malformed_entries(ctl):
    ctl.data["downloads"] = [{"path": "C:/x.zip"}, "garbage", {"path": "C:/y.zip"}]
    assert [d["path"] for d in ctl.get_downloads()] == ["C:/x.zip", "C:/y.zip"]


def test_set_title_skips_malformed_history(ctl):
    ctl.navigate("https://a.com")
    ctl.data["history"].append("garbage")
    ctl.set_title("New Title")  # 不崩溃
    entry = next(h for h in ctl.data["history"] if h.get("url") == "https://a.com")
    assert entry["title"] == "New Title"


def test_open_roots_ignores_malformed_downloads(ctl, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("os.startfile", lambda p: opened.append(p))
    ctl.data["downloads"] = ["garbage", {"path": str(tmp_path / "x.zip"), "state": "completed"}]
    ctl.open_in_folder(str(tmp_path / "x.zip"))  # 不因畸形条目崩溃；仅允许已记录下载目录
    assert opened and opened[0] == str(tmp_path)
    ctl.open_in_folder(str(tmp_path / "secret" / "s.txt"))  # 越界 no-op
    assert len(opened) == 1


import io
import zipfile


def _crx3(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    header = b"\x12\x02id"
    return b"Cr24\x03\x00\x00\x00" + len(header).to_bytes(4, "little") + header + buf.getvalue()


def test_install_extension_file_unpacks(ctl, tmp_path):
    crx = tmp_path / "demo.crx"
    crx.write_bytes(_crx3({"manifest.json": '{"manifest_version":3,"name":"Demo","version":"1"}'}))
    reloads = []
    ctl._native_actions["ext_reload"] = lambda: reloads.append(1)
    out = ctl.install_extension_file(str(crx), "demo")
    assert len(out) == 1 and out[0]["name"] == "Demo" and out[0]["version"] == "1"
    assert (tmp_path / "extensions" / "demo" / "manifest.json").is_file()
    assert reloads == [1]

def test_install_extension_file_rejects_traversal_name(ctl, tmp_path):
    """非法 name（含 .. / 绝对路径）不得触发 rmtree 穿越，不得留下半写目录。"""
    crx = tmp_path / "demo.crx"
    crx.write_bytes(_crx3({"manifest.json": '{"manifest_version":3,"name":"Demo","version":"1"}'}))
    assert ctl.install_extension_file(str(crx), "../evil") == []
    assert ctl.install_extension_file(str(crx), "/abs/../evil") == []
    assert ctl.install_extension_file(str(crx), "..\\..\\evil") == []
    assert not (tmp_path / "extensions" / "evil").exists()
    assert not (tmp_path / "extensions" / "abs").exists()


def test_install_extension_store_downloads_and_unpacks(ctl, tmp_path, monkeypatch):
    import pwbrowser.controller as C

    (tmp_path / "demo.crx").write_bytes(_crx3({"manifest.json": '{"manifest_version":3,"name":"Demo","version":"1"}'}))

    class FakeResp:
        def __init__(self, data):
            self._d = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            d, self._d = self._d, b""
            return d

    urls = []
    monkeypatch.setattr(C.urllib.request, "urlopen",
                        lambda url, timeout=None: (urls.append(url), FakeResp(open(tmp_path / "demo.crx", "rb").read()))[1])
    ctl.browser_version = "159.0.4402.72"
    reloads = []
    ctl._native_actions["ext_reload"] = lambda: reloads.append(1)
    out = ctl.install_extension_store("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "chrome")
    assert len(out) >= 1 and reloads == [1]
    assert any(e["dir"].endswith("aaaaaaaa") for e in out)
    assert urls and "prodversion=159.0.4402.72" in urls[0]
    # 非法 ID 不触发下载
    calls = []
    monkeypatch.setattr(C.urllib.request, "urlopen", lambda *a, **k: calls.append(1))
    assert ctl.install_extension_store("b" * 31, "chrome") == []
    assert calls == []


def test_install_extension_file_b64(ctl, tmp_path):
    import base64

    reloads = []
    ctl._native_actions["ext_reload"] = lambda: reloads.append(1)
    b64 = base64.b64encode(_crx3({"manifest.json": '{"manifest_version":3,"name":"Up","version":"2"}'})).decode()
    out = ctl.install_extension_file_b64(b64, "up")
    assert len(out) == 1 and out[0]["name"] == "Up" and reloads == [1]
    assert ctl.install_extension_file_b64("!!!not-base64!!!", "x") == []
    assert ctl.install_extension_file_b64(base64.b64encode(b"short"), "y") == []


def test_install_extension_folder_b64(ctl, tmp_path):
    import base64

    reloads = []
    ctl._native_actions["ext_reload"] = lambda: reloads.append(1)
    files = {"manifest.json": base64.b64encode(b'{"manifest_version":3,"name":"Fold","version":"1"}').decode(),
             "lib/bg.js": base64.b64encode(b"content").decode()}
    out = ctl.install_extension_folder_b64(files, "fold")
    assert len(out) == 1 and out[0]["name"] == "Fold" and reloads == [1]
    assert (tmp_path / "extensions" / "fold" / "lib" / "bg.js").read_bytes() == b"content"
    # 缺 manifest / 非法名 / 路径穿越 → 拒绝
    assert ctl.install_extension_folder_b64({"bg.js": files["lib/bg.js"]}, "x") == []
    assert ctl.install_extension_folder_b64(files, "../evil") == []
    assert ctl.install_extension_folder_b64({"../evil.js": files["manifest.json"], "manifest.json": files["manifest.json"]}, "y") == []


def test_install_extension_folder_b64_rejects_without_partial_write(ctl, tmp_path):
    """坏路径中途出现时不得留下半写目录（先校验后写盘）。"""
    import base64

    files = {"a.js": base64.b64encode(b"ok").decode(),
             "sub/../b.js": base64.b64encode(b"bad").decode(),
             "manifest.json": base64.b64encode(b'{"manifest_version":3,"name":"Z","version":"1"}').decode()}
    assert ctl.install_extension_folder_b64(files, "part") == []
    assert not (tmp_path / "extensions" / "part").exists()


def test_get_extension_details(ctl, tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        json.dumps({"manifest_version": 3, "name": "Demo", "version": "1.2",
                   "description": "desc", "permissions": ["tabs", "storage"]}),
        encoding="utf-8")
    det = ctl.get_extension_details("demo")
    assert det["name"] == "Demo" and det["version"] == "1.2"
    assert det["description"] == "desc" and det["permissions"] == ["tabs", "storage"]
    assert det["enabled"] is True
    assert ctl.get_extension_details("../evil") is None
    assert ctl.get_extension_details("nope") is None


def test_get_downloads_size_text(ctl):
    ctl.data["downloads"] = [{"path": "C:/x.zip", "uri": "https://e/x.zip",
                              "received": 1536, "total": 1048576, "state": "in_progress"}]
    dl = ctl.get_downloads()[0]
    assert dl["size_text"] == "1.0 MB" and dl["received_text"] == "1.5 KB"


def test_get_recent_closed(ctl):
    ctl.new_tab("https://a.com")
    ctl.new_tab("https://b.com")
    ctl.close_tab(1)
    ctl.close_tab(0)
    recent = ctl.get_recent_closed()
    # close_tab(1)=a, close_tab(0)=初始 newtab 标签；最近关闭按 LIFO
    assert recent[1][0] == "https://a.com"  # LIFO：最近关闭的在前


def test_set_password_autosave_persists_and_invokes_native(ctl):
    calls = []
    ctl._native_actions = {"password_autosave": lambda: calls.append(1) or True}
    assert ctl.set_profile_flag("password_autosave", True) is True
    assert ctl.data["settings"]["password_autosave"] is True
    assert ctl.set_profile_flag("password_autosave", False) is True
    assert ctl.data["settings"]["password_autosave"] is False
    assert calls == [1, 1]
    ctl._native_actions = {}
    assert ctl.set_profile_flag("general_autofill", True) is True  # 仅持久化也算成功
    assert ctl.data["settings"]["general_autofill"] is True


def test_set_profile_flag_rejects_unknown_key(ctl):
    assert ctl.set_profile_flag("nonexistent_flag", True) is False


def test_set_tracking_prevention_validates_level(ctl):
    assert ctl.set_profile_flag("tracking_prevention", "strict") is True
    assert ctl.data["settings"]["tracking_prevention"] == "strict"
    assert ctl.set_profile_flag("tracking_prevention", "STRICT") is True
    assert ctl.data["settings"]["tracking_prevention"] == "strict"
    assert ctl.set_profile_flag("tracking_prevention", "bogus") is False
    assert ctl.set_profile_flag("tracking_prevention", True) is False


def test_rename_tab_sets_custom_title(ctl):
    """重命名标签（dsurf ZenTabRenamer 对标）：页面标题同步不覆盖自定义名；空串恢复。"""
    ctl.new_tab("https://a.example")
    st = ctl.rename_tab(1, "My Tab")
    assert st["tabs"][1]["title"] == "My Tab"
    # 页面 set_title 不得覆盖自定义名（真实页标题只落在内部 title）
    ctl.set_title("Page Title")
    assert ctl.get_state()["tabs"][1]["title"] == "My Tab"
    # 空串清除自定义名 → 回退到页面真实标题
    st = ctl.rename_tab(1, "")
    assert st["tabs"][1]["title"] == "Page Title"


def test_rename_tab_persists_session(ctl, tmp_path):
    ctl.new_tab("https://a.example")
    ctl.rename_tab(1, "Kept Name")
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_state()["tabs"][1]["title"] == "Kept Name"


def test_rename_tab_safe(ctl):
    ctl.new_tab("https://a.example")
    assert ctl.rename_tab(99, "x") is not None  # 越界索引不崩
    assert ctl.rename_tab(-1, "x") is not None  # 越界索引不崩


def test_extension_pin_persists_and_returns_state(ctl, tmp_path):
    """固定到工具栏（Edge 扩展弹层）：settings.pinned_extensions 持久化，非法/不存在 id 忽略。"""
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Demo", "version": "1"}), encoding="utf-8")
    out = ctl.set_extension_pinned("demo", True)
    assert out[0]["pinned"] is True
    assert ctl.data["settings"]["pinned_extensions"] == ["demo"]
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert c2.get_extensions()[0]["pinned"] is True
    ctl.set_extension_pinned("nope", True)
    ctl.set_extension_pinned("../demo", True)
    assert ctl.data["settings"]["pinned_extensions"] == ["demo"]
    ctl.set_extension_pinned("demo", False)
    assert ctl.data["settings"]["pinned_extensions"] == []


def test_extension_site_access_from_manifest(ctl, tmp_path):
    """站点访问权限（Edge '网站访问权限'）：只读汇总 host_permissions + content_scripts.matches。"""
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "Demo", "version": "1",
        "host_permissions": ["https://a.example/*"],
        "content_scripts": [{"matches": ["https://b.example/*"], "js": ["c.js"]}],
    }), encoding="utf-8")
    info = ctl.get_extension_site_access("demo")
    assert "https://a.example/*" in info["hosts"]
    assert "https://b.example/*" in info["hosts"]
    assert info["all_sites"] is False
    assert ctl.get_extension_site_access("nope") is None
    assert ctl.get_extension_site_access("../x") is None


def test_extension_site_access_all_sites(ctl, tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "Demo", "version": "1",
        "host_permissions": ["<all_urls>"],
    }), encoding="utf-8")
    assert ctl.get_extension_site_access("demo")["all_sites"] is True


def test_pack_extension_writes_zip(ctl, tmp_path):
    """打包扩展（Edge '打包扩展'）：把扩展目录打成 zip 到下载目录，返回路径；无 manifest 失败。"""
    import json
    import zipfile

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Demo", "version": "2.0"}), encoding="utf-8")
    (d / "c.js").write_text("1", encoding="utf-8")
    out = ctl.pack_extension("demo")
    assert isinstance(out, str) and out and zipfile.is_zipfile(out)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert "manifest.json" in names and "c.js" in names
    assert ctl.pack_extension("nope") == ""
    assert ctl.pack_extension("../demo") == ""


def test_extension_icon_data_uri(ctl, tmp_path):
    """扩展图标（Edge 弹层/卡片）：manifest icons 或 action.default_icon 读成 data URI。"""
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "Demo", "version": "1",
        "icons": {"16": "i16.png"},
    }), encoding="utf-8")
    (d / "i16.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 4)
    exts = ctl.get_extensions()
    assert exts[0]["icon"].startswith("data:image/png;base64,")
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Demo", "version": "1"}), encoding="utf-8")
    assert ctl.get_extensions()[0]["icon"] == ""


def test_devtools_dispatches_native(ctl):
    """开发者工具（Edge F12 / 右键检查）：经 native action devtools 调原生 OpenDevToolsWindow。"""
    calls = []
    ctl._native_actions = {"devtools": lambda: calls.append(1) or True}
    assert ctl.devtools() is True
    assert calls == [1]
    ctl._native_actions = {}
    assert ctl.devtools() is False


def test_extensions_page_maps_to_internal_service(ctl):
    """扩展管理是内部标签页（pwb://extensions → 本地服务页），断言地址映射与标签创建。"""
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.start_ext_url = "http://127.0.0.1:9/extensions"
    ctl.navigate("pwb://extensions")
    assert ctl.window.urls[-1] == "http://127.0.0.1:9/extensions"
    assert ctl.get_state()["tabs"][-1]["url"] == "http://127.0.0.1:9/extensions"


def test_extensions_url_canonicalized_on_restore(tmp_path):
    """会话恢复：随机端口的 /extensions URL 归一为 pwb://extensions（端口不可复用）。"""
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.start_ext_url = "http://127.0.0.1:9/extensions"
    ctl.navigate("pwb://extensions")
    ctl._persist()
    c2 = C.Controller(FakeWindow(), tmp_path / "data.json")
    assert any(t.url == "pwb://extensions" for t in c2.tabs.tabs)
