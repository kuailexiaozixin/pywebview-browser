"""原生 chrome 纯逻辑测试（TabViews 映射 + 导航记录口径 + 面板数据源，UI 无关）。"""
import pytest

from pwbrowser import controller as C
from pwbrowser.native_chrome import (PANEL_KINDS, TabViews, context_menu_items,
                                     favorites_bar_rows, find_bar_matches,
                                     new_window_target, nav_button_states,
                                     panel_rows, pinned_tab_text, record_nav,
                                     record_tab_nav, should_suspend_tab,
                                     suggest_rows, truncate_label, url_is_secure)


class FakeWindow:
    def load_url(self, url):
        pass

    def run_js(self, script):
        pass


@pytest.fixture
def ctl(tmp_path):
    return C.Controller(FakeWindow(), tmp_path / "data.json")


class FakeView:
    def __init__(self):
        self.visible = None

    @property
    def Visible(self):
        return self.visible

    @Visible.setter
    def Visible(self, v):
        self.visible = v


def test_tab_views_show_only():
    tv = TabViews()
    a, b, c = FakeView(), FakeView(), FakeView()
    tv.attach(0, a); tv.attach(1, b); tv.attach(2, c)
    tv.show_only(1)
    assert a.visible is False and b.visible is True and c.visible is False


def test_tab_views_drop_and_remap():
    tv = TabViews()
    a, b, c = FakeView(), FakeView(), FakeView()
    tv.attach(0, a); tv.attach(1, b); tv.attach(2, c)
    dropped = tv.drop(1)
    assert dropped is b
    tv.remap_after_close(1)
    assert set(tv.items) == {0, 1} and tv.items[1] is c


def test_tab_views_others():
    tv = TabViews()
    a, b = FakeView(), FakeView()
    tv.attach(0, a); tv.attach(1, b)
    assert tv.others(0) == [b] and tv.others(1) == [a]


def test_record_nav_skips_start_private_and_dupe(ctl):
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.navigate("https://a.com")
    n = len(ctl.data["history"])
    record_nav(ctl, "https://a.com")          # 与 _last_hist_url 重复 → 不再记
    assert len(ctl.data["history"]) == n
    record_nav(ctl, "http://127.0.0.1:9/newtab")  # 起始页 → 不记
    assert len(ctl.data["history"]) == n
    ctl.save_settings({"private": True})
    record_nav(ctl, "https://secret.example")
    assert len(ctl.data["history"]) == n
    assert ctl.tabs.active().url == "https://secret.example"


def test_panel_kinds_cover_edge_four():
    assert set(PANEL_KINDS) == {"bookmarks", "history", "downloads", "extensions"}


def test_panel_rows_bookmarks(ctl):
    ctl.data["bookmarks"] = [{"title": "例站", "url": "https://e.com"}]
    title, rows = panel_rows(ctl, "bookmarks")
    assert title == "书签"
    assert rows == [("例站", "https://e.com", "https://e.com")]


def test_panel_rows_history(ctl):
    ctl.data["history"] = [{"url": "https://h.com", "title": ""}]
    title, rows = panel_rows(ctl, "history")
    assert title == "历史记录"
    assert rows == [("https://h.com", "https://h.com", "https://h.com")]


def test_panel_rows_downloads(ctl):
    ctl.data["downloads"] = [{"path": "D:/x/f.exe", "state": "completed", "url": "https://d.com/f.exe"}]
    title, rows = panel_rows(ctl, "downloads")
    assert title == "下载"
    assert rows[0][0] == "f.exe" and rows[0][2] == "D:/x/f.exe"


def test_panel_rows_extensions(ctl, tmp_path, monkeypatch):
    from pwbrowser import extensions as X

    d = tmp_path / "exts" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text('{"name":"演示","version":"1.0","manifest_version":3}', encoding="utf-8")
    monkeypatch.setattr(X, "extensions_dir", lambda *_: tmp_path / "exts")
    title, rows = panel_rows(ctl, "extensions")
    assert title == "扩展"
    assert rows and rows[0][0] == "演示" and "1.0" in rows[0][1]


def test_panel_rows_filter_and_malformed(ctl):
    ctl.data["bookmarks"] = [{"title": "Alpha", "url": "https://a.com"},
                             "bad", {"title": "Beta", "url": "https://b.com"}]
    _, rows = panel_rows(ctl, "bookmarks", query="alp")
    assert rows == [("Alpha", "https://a.com", "https://a.com")]
    _, empty = panel_rows(ctl, "bookmarks", query="zzz")
    assert empty == []


def test_panel_rows_unknown_kind(ctl):
    assert panel_rows(ctl, "nope") == ("", [])


def test_context_menu_items(ctl):
    items = context_menu_items(ctl)
    labels = {i["label"] for i in items}
    expected = {"复制链接", "在新标签页打开", "复制页址", "关闭其他标签", "重新加载", "后退", "前进", "首页"}
    assert expected <= labels, labels
    for i in items:
        assert isinstance(i["handler"], str)


def test_favorites_bar_rows(ctl):
    ctl.data["bookmarks"] = [
        {"title": "G", "url": "https://google.com"},
        {"title": "A", "url": "https://a.com"},
        "bad",
        {"title": "B", "url": "https://b.com"},
    ]
    title, rows = favorites_bar_rows(ctl)
    assert title == "收藏栏"
    assert rows == [("G", "https://google.com", "https://google.com"),
                    ("A", "https://a.com", "https://a.com"),
                    ("B", "https://b.com", "https://b.com")]


def test_find_bar_matches(tmp_path):
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.data["history"] = [
        {"url": "https://alpha.com", "title": "Alpha"},
        {"url": "https://beta.com", "title": "Beta"},
    ]
    title, items = find_bar_matches(ctl, "alp")
    assert title == "查找"
    assert [i[1] for i in items] == ["https://alpha.com"]


def test_find_bar_no_match(tmp_path):
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.data["history"] = [{"url": "https://alpha.com", "title": "Alpha"}]
    title, items = find_bar_matches(ctl, "zzz")
    assert title == "查找"
    assert items == []


def test_find_bar_matches_url(tmp_path):
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.data["history"] = [{"url": "https://alpha.com", "title": "Alpha"}]
    title, items = find_bar_matches(ctl, "alpha.com")
    assert [i[1] for i in items] == ["https://alpha.com"]


def test_suggest_rows_prefers_bookmarks_and_dedupes(tmp_path):
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.data["bookmarks"] = [
        {"title": "Alpha", "url": "https://alpha.com"},
        {"title": "Gamma", "url": "https://gamma.com"},
    ]
    ctl.data["history"] = [
        {"url": "https://alpha.com", "title": "Alpha"},
        {"url": "https://beta.com", "title": "Beta"},
    ]
    # 书签优先、历史去重：Alpha(书签) 先于历史重复项；Gamma 保留
    rows = suggest_rows(ctl, "a")
    assert rows == [("Alpha", "https://alpha.com", "https://alpha.com"),
                   ("Gamma", "https://gamma.com", "https://gamma.com"),
                   ("Beta", "https://beta.com", "https://beta.com")]


def test_suggest_rows_no_match_and_malformed(tmp_path):
    ctl = C.Controller(FakeWindow(), tmp_path / "data.json")
    ctl.data["bookmarks"] = ["bad", {"title": "Beta", "url": "https://b.com"}]
    ctl.data["history"] = [{"url": "https://b.com", "title": "Beta"}]
    assert suggest_rows(ctl, "zzz") == []
    assert suggest_rows(ctl, "b") == [("Beta", "https://b.com", "https://b.com")]


def test_new_window_target_allows_http_and_falls_back():
    assert new_window_target("https://example.com/a", "pwb://newtab") == "https://example.com/a"
    assert new_window_target("http://127.0.0.1:9/x", "pwb://newtab") == "http://127.0.0.1:9/x"
    # 非 http(s) 不打开到系统浏览器/外部协议，回退到应用主页
    assert new_window_target("about:blank", "http://home/newtab") == "http://home/newtab"
    assert new_window_target("javascript:alert(1)", "http://home/newtab") == "http://home/newtab"
    assert new_window_target("", "http://home/newtab") == "http://home/newtab"


def test_should_suspend_tab_protects_active_and_audio():
    assert should_suspend_tab(active=False) is True
    assert should_suspend_tab(active=True) is False
    assert should_suspend_tab(active=False, playing_audio=True) is False
    assert should_suspend_tab(active=False, suspended=True) is False


def test_record_tab_nav_updates_only_captured_tab(ctl):
    ctl.start_url = "http://127.0.0.1:9/newtab"
    first = ctl.tabs.add("https://first.example")
    second = ctl.tabs.add("https://second.example")
    ctl.tabs.activate(0)
    n = len(ctl.data["history"])
    wrote = record_tab_nav(ctl, first, "https://first.example/page", "First Page")
    assert wrote is True
    assert first.url == "https://first.example/page"
    assert first.title == "First Page"
    assert second.url == "https://second.example" and second.title == ""
    assert len(ctl.data["history"]) == n + 1
    assert ctl.data["history"][-1]["url"] == "https://first.example/page"


def test_nav_button_states():
    assert nav_button_states(True, False, True) == {"back": True, "fwd": False, "reload": True}
    assert nav_button_states(False, False, True) == {"back": False, "fwd": False, "reload": True}


def test_pinned_tab_text():
    assert pinned_tab_text("Example", True) == "📌 Example"
    assert pinned_tab_text("Example", False) == "Example"
    assert pinned_tab_text("", True) == "📌 "


def test_url_is_secure():
    assert url_is_secure("https://example.com") is True
    assert url_is_secure("HTTPS://example.com") is True
    assert url_is_secure("pwb://newtab") is True
    assert url_is_secure("chrome://extensions") is True
    assert url_is_secure("http://example.com") is False
    assert url_is_secure("file:///C:/x.html") is False
    assert url_is_secure("") is False


def test_truncate_label():
    assert truncate_label("short", 24) == "short"
    assert truncate_label("a much too long title indeed", 10) == "a much to…"
    assert truncate_label("", 5) == ""
