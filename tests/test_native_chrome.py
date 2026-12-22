"""原生 chrome 纯逻辑测试（TabViews 映射 + 导航记录口径，UI 无关）。"""
import pytest

from pwbrowser import controller as C
from pwbrowser.native_chrome import TabViews, record_nav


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
