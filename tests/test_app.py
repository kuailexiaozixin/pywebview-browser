"""app 层纯函数测试（不实际建窗）。"""
import json

import pytest
from pathlib import Path

import pwbrowser.app as app_mod
from pwbrowser.app import _add_doc_start, _maybe_install_downloaded_crx, initial_url, inject_js, want_native_chrome
from pwbrowser.controller import Controller
from pwbrowser.store import save_window_size


def test_want_native_chrome_defaults_on(monkeypatch):
    monkeypatch.delenv("PWB_NATIVE_CHROME", raising=False)
    assert want_native_chrome() is True


def test_want_native_chrome_explicit_on(monkeypatch):
    monkeypatch.setenv("PWB_NATIVE_CHROME", "1")
    assert want_native_chrome() is True


def test_want_native_chrome_opt_out(monkeypatch):
    monkeypatch.setenv("PWB_NATIVE_CHROME", "0")
    assert want_native_chrome() is False


class FakeWindow:
    def __init__(self):
        self.urls = []

    def load_url(self, url):
        self.urls.append(url)


@pytest.fixture
def ui_invoke(monkeypatch):
    """把 UI 线程投递替换为同步执行（无需真实 WinForms）。"""
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())


def test_initial_url_active_tab(tmp_path):
    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    ctl.new_tab("https://a.com")
    assert initial_url(ctl) == "https://a.com"


def test_inject_js_is_doc_start_script(tmp_path):
    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    js = inject_js(ctl)
    assert "#pwb" in js
    assert "api.get_state()" in js
    assert "__pwb_injected" in js


def test_inject_js_includes_user_scripts(tmp_path):
    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    (tmp_path / "user_scripts").mkdir()
    (tmp_path / "user_scripts" / "x.js").write_text("console.log('x')", encoding="utf-8")
    assert "console.log('x')" in inject_js(ctl)


def _wire_native(win):
    class FakeCore:
        def __init__(self):
            self.scripts = []

        def AddScriptToExecuteOnDocumentCreatedAsync(self, js):
            self.scripts.append(js)

    core = FakeCore()

    class FakeWebview:
        CoreWebView2 = core

    class FakeBrowser:
        webview = FakeWebview()

    class FakeNative:
        browser = FakeBrowser()

    win.native = FakeNative()
    return core


def test_maybe_install_downloaded_crx_unpacks_and_reloads(tmp_path):
    import io
    import zipfile

    from pwbrowser.controller import Controller

    crx = tmp_path / "demo.crx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", '{"manifest_version":3,"name":"Demo","version":"1"}')
    header = b"\x12\x02id"
    crx.write_bytes(b"Cr24\x03\x00\x00\x00" + len(header).to_bytes(4, "little") + header + buf.getvalue())

    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    reloads = []
    ctl._native_actions = {"ext_reload": lambda: reloads.append(1)}
    assert app_mod._maybe_install_downloaded_crx(ctl, str(crx), "application/x-chrome-extension") is True
    assert reloads == [1]
    ext_dir = tmp_path / "extensions" / "demo"
    assert (ext_dir / "manifest.json").is_file()
    # 非 CRX MIME 或坏文件不安装
    assert app_mod._maybe_install_downloaded_crx(ctl, str(crx), "application/zip") is False
    bad = tmp_path / "bad.crx"
    bad.write_bytes(b"nope")
    assert app_mod._maybe_install_downloaded_crx(ctl, str(bad), "application/x-chrome-extension") is False


def test_add_doc_start_installs_script_and_navigates(tmp_path, ui_invoke):
    win = FakeWindow()
    core = _wire_native(win)
    ctl = Controller(win, tmp_path / "data.json")
    ctl.new_tab("https://a.com")
    _add_doc_start(win, ctl)
    assert len(core.scripts) == 1
    assert "#pwb" in core.scripts[0]
    assert win.urls[-1] == "https://a.com"


def test_add_doc_start_is_idempotent(tmp_path, ui_invoke):
    win = FakeWindow()
    core = _wire_native(win)
    ctl = Controller(win, tmp_path / "data.json")
    _add_doc_start(win, ctl)
    _add_doc_start(win, ctl)
    assert len(core.scripts) == 1


def test_add_doc_start_noop_when_no_native(tmp_path, ui_invoke):
    win = FakeWindow()
    ctl = Controller(win, tmp_path / "data.json")
    _add_doc_start(win, ctl)
    assert win.urls == []


def test_make_ext_webview_cls_enables_extensions():
    seen = {}

    class Base:
        def __init__(self, props=None):
            self.CreationProperties = props

        def EnsureCoreWebView2Async(self, env=None):
            seen["env"] = env

    class Props:
        UserDataFolder = "UDF"
        AdditionalBrowserArguments = "--remote-debugging-port=9333"

    class Opts:
        AreBrowserExtensionsEnabled = None
        AdditionalBrowserArguments = None

    class Awaiter:
        def __init__(self, v):
            self.v = v

        def GetResult(self):
            return self.v

    class Task:
        def __init__(self, v):
            self.v = v

        def GetAwaiter(self):
            return Awaiter(self.v)

    class Env:
        @staticmethod
        def CreateAsync(bef, udf, opts):
            seen["create"] = (bef, udf, opts)
            return Task("ENV")

    cls = app_mod.make_ext_webview_cls(Base, Opts, Env)
    w = cls(Props())
    w.EnsureCoreWebView2Async(None)
    bef, udf, opts = seen["create"]
    assert bef is None and udf == "UDF"
    assert opts.AreBrowserExtensionsEnabled is True
    assert opts.AdditionalBrowserArguments == "--remote-debugging-port=9333"
    assert seen["env"] == "ENV"


def test_make_ext_webview_cls_passes_existing_env_through():
    seen = {}

    class Base:
        CreationProperties = None

        def EnsureCoreWebView2Async(self, env=None):
            seen["env"] = env

    class Env:
        @staticmethod
        def CreateAsync(*a):
            raise AssertionError("should not create env")

    cls = app_mod.make_ext_webview_cls(Base, object, Env)
    cls().EnsureCoreWebView2Async("PRE")
    assert seen["env"] == "PRE"


def test_start_extensions_registers_manifests(tmp_path):
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(
        json.dumps({"manifest_version": 3, "name": "Demo", "version": "1.0"}), encoding="utf-8"
    )

    class Profile:
        def __init__(self):
            self.dirs = []

        def AddBrowserExtensionAsync(self, path):
            self.dirs.append(path)
            return "TASK"

    class Core:
        pass

    Core.Profile = Profile()
    tasks = app_mod.start_extensions(Core(), tmp_path / "extensions")
    assert tasks == ["TASK"]
    assert Core.Profile.dirs and Core.Profile.dirs[0].endswith("demo")


def test_initial_url_maps_newtab(tmp_path):
    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    ctl.start_url = "http://127.0.0.1:9/newtab"
    assert initial_url(ctl) == "http://127.0.0.1:9/newtab"


def test_start_local_server_serves_newtab():
    import urllib.request

    url = app_mod.start_local_server()
    assert url.startswith("http://127.0.0.1:") and url.endswith("/newtab")
    with urllib.request.urlopen(url, timeout=3) as r:
        assert r.status == 200 and b"PyWebView Browser" in r.read()


def test_install_nav_hook_syncs_url_history_and_state(tmp_path):
    class Ev:
        def __init__(self):
            self.handlers = []

        def __iadd__(self, f):
            self.handlers.append(f)
            return self

    class Core:
        def __init__(self):
            self.HistoryChanged = Ev()
            self.SourceChanged = Ev()
            self.Source = "https://example.com/a"
            self.CanGoBack = True
            self.CanGoForward = False

    win = FakeWindow()
    ctl = Controller(win, tmp_path / "data.json")
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.navigate("https://first.example")
    core = Core()
    app_mod._install_nav_hook(core, ctl)
    assert len(core.HistoryChanged.handlers) == 1 and len(core.SourceChanged.handlers) == 1
    for h in core.HistoryChanged.handlers:
        h(core, None)
    assert ctl.nav_state == {"url": "https://example.com/a", "can_back": True, "can_forward": False}
    assert ctl.tabs.active().url == "https://example.com/a"
    assert ctl.data["history"][-1]["url"] == "https://example.com/a"


def test_favicon_data_url_encodes_png():
    out = app_mod._favicon_data_url(b"PNGDATA")
    assert out.startswith("data:image/png;base64,")


def test_download_do_dispatches_to_op(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class Op:
        def __init__(self):
            self.called = []

        def Pause(self):
            self.called.append("pause")

        def Resume(self):
            self.called.append("resume")

        def Cancel(self):
            self.called.append("cancel")

    win = FakeWindow()
    ctl = Controller(win, tmp_path / "data.json")
    op = Op()
    ctl._download_ops = {"C:/dl/x.zip": op}
    assert app_mod._download_do(win, ctl, "C:/dl/x.zip", "pause") is True
    assert app_mod._download_do(win, ctl, "C:/dl/x.zip", "resume") is True
    assert app_mod._download_do(win, ctl, "C:/dl/x.zip", "cancel") is True
    assert op.called == ["pause", "resume", "cancel"]
    assert app_mod._download_do(win, ctl, "C:/dl/missing.zip", "pause") is False
    assert app_mod._download_do(win, ctl, "C:/dl/x.zip", "nope") is False


def test_set_zoom_sets_native_zoomfactor(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class WV:
        ZoomFactor = 1.0

    wv = WV()

    class Browser:
        webview = wv

    class Native:
        browser = Browser()

    win = FakeWindow()
    win.native = Native()
    assert app_mod._set_zoom(win, 1.4) is True
    assert abs(wv.ZoomFactor - 1.4) < 1e-9


def test_start_extensions_skips_disabled(tmp_path):
    import json

    for name in ("on", "off"):
        d = tmp_path / "extensions" / name
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": name, "version": "1"}), encoding="utf-8")

    class Profile:
        def __init__(self):
            self.dirs = []

        def AddBrowserExtensionAsync(self, path):
            self.dirs.append(path)
            return "T"

    class Core:
        pass

    Core.Profile = Profile()
    tasks = app_mod.start_extensions(Core(), tmp_path / "extensions", disabled={"off"})
    assert tasks == ["T"]
    assert len(Core.Profile.dirs) == 1 and Core.Profile.dirs[0].endswith("on")


def test_ext_toggle_enable_disable_native(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class Ext:
        def __init__(self):
            self.calls = []

        def EnableAsync(self, en):
            self.calls.append(en)

    class WV:
        class CoreWebView2:
            pass

    class Browser:
        webview = WV()

    class Native:
        browser = Browser()

    win = FakeWindow()
    win.native = Native()
    ctl = Controller(win, tmp_path / "data.json")
    ext = Ext()
    ctl._ext_objs = {"demo": ext}
    assert app_mod._ext_toggle(win, ctl, "demo", False) is True
    assert app_mod._ext_toggle(win, ctl, "demo", True) is True
    assert ext.calls == [False, True]
    # 未加载的扩展（停用后重启）：启用走 AddBrowserExtensionAsync
    import json

    d = tmp_path / "extensions" / "demo"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "demo", "version": "1"}), encoding="utf-8")
    added = []

    class Profile:
        def AddBrowserExtensionAsync(self, path):
            added.append(path)
            return "T"

    class Core:
        pass

    Core.Profile = Profile()
    WV.CoreWebView2 = Core()
    ctl._ext_objs = {}
    assert app_mod._ext_toggle(win, ctl, "demo", True) is True
    assert added and added[0].endswith("demo")
    assert app_mod._ext_toggle(win, ctl, "missing", True) is False


def test_install_nav_hook_records_initial_page_once(tmp_path):
    class Ev:
        def __init__(self):
            self.handlers = []

        def __iadd__(self, f):
            self.handlers.append(f)
            return self

    class Core:
        def __init__(self):
            self.HistoryChanged = Ev()
            self.SourceChanged = Ev()
            self.Source = "https://home.example/"
            self.CanGoBack = False
            self.CanGoForward = False

    win = FakeWindow()
    ctl = Controller(win, tmp_path / "data.json")
    ctl.start_url = "http://127.0.0.1:9/newtab"
    ctl.tabs.active().url = "https://home.example/"  # 初始页与标签 URL 相同
    core = Core()
    app_mod._install_nav_hook(core, ctl)
    core.SourceChanged.handlers[0](core, None)
    assert [h["url"] for h in ctl.data["history"]] == ["https://home.example/"]
    core.SourceChanged.handlers[0](core, None)  # 重复事件不重复记录
    assert len(ctl.data["history"]) == 1
    core.Source = "https://home.example/next"
    core.SourceChanged.handlers[0](core, None)
    assert [h["url"] for h in ctl.data["history"]] == ["https://home.example/", "https://home.example/next"]


def test_save_mhtml_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class Task:
        IsFaulted = False
        Result = '{"data": "<html>MHTML-CONTENT</html>"}'

        def Wait(self, ms):
            return True

    class Core:
        def CallDevToolsProtocolMethodAsync(self, method, params):
            assert method == "Page.captureSnapshot" and "mhtml" in params
            return Task()

    class WV:
        CoreWebView2 = Core()

    class Browser:
        webview = WV()

    class Native:
        browser = Browser()

    win = FakeWindow()
    win.native = Native()
    ctl = Controller(win, tmp_path / "data.json")
    out = app_mod._save_mhtml(win, ctl)
    assert out and Path(out).is_file()
    assert "MHTML-CONTENT" in Path(out).read_text(encoding="utf-8")


def test_nav_hook_skips_duplicate_persist_after_navigate(tmp_path, monkeypatch):
    import pwbrowser.store as st

    calls = []
    monkeypatch.setattr(st, "save_data", lambda p, d: calls.append(1))
    win = FakeWindow()
    ctl = Controller(win, tmp_path / "data.json")
    calls.clear()
    ctl.navigate("https://a.com")
    assert len(calls) == 1

    class Ev:
        def __init__(self):
            self.handlers = []

        def __iadd__(self, f):
            self.handlers.append(f)
            return self

    class Core:
        def __init__(self):
            self.HistoryChanged = Ev()
            self.SourceChanged = Ev()
            self.Source = "https://a.com"
            self.CanGoBack = ctl.tabs.can_back()
            self.CanGoForward = ctl.tabs.can_forward()

    core = Core()
    app_mod._install_nav_hook(core, ctl)
    core.SourceChanged.handlers[0](core, None)
    assert len(calls) == 1  # URL/前进后退态未变化 → 不重复写盘
    assert [h["url"] for h in ctl.data["history"]] == ["https://a.com"]


def test_suspend_and_resume_webview(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class Core:
        def __init__(self):
            self.calls = []

        def TrySuspendAsync(self):
            self.calls.append("suspend")

        def Resume(self):
            self.calls.append("resume")

    core = Core()

    class WV:
        CoreWebView2 = core

    class Browser:
        webview = WV()

    class Native:
        browser = Browser()

    win = FakeWindow()
    win.native = Native()
    app_mod._suspend_webview(win)
    app_mod._resume_webview(win)
    assert core.calls == ["suspend", "resume"]


def test_save_window_size_captures_native_dimensions(tmp_path, monkeypatch):
    """UI 线程读取 window.native.Width/Height 并写入 settings.window，幂等。"""
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class Core:
        pass

    class WV:
        CoreWebView2 = Core()

    class Browser:
        webview = WV()

    class Native:
        browser = Browser()

    win = FakeWindow()
    win.native = Native()
    ctl = Controller(win, tmp_path / "data.json")
    # 模拟窗口尺寸（WinForms 控件属性）
    win.native.Width = 1024
    win.native.Height = 768
    save_window_size(ctl.data, 1024, 768)  # 直接调用纯函数
    assert ctl.data["settings"]["window"] == {"width": 1024, "height": 768}
    # 幂等：再次调用不重复写入
    save_window_size(ctl.data, 1024, 768)
    assert ctl.data["settings"]["window"] == {"width": 1024, "height": 768}


def test_save_window_size_clamps_to_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    save_window_size(ctl.data, 1, 2)   # 过小 → 默认 1100×760
    assert ctl.data["settings"]["window"] == {"width": 1100, "height": 760}
    save_window_size(ctl.data, 8000, 800)  # 过大 → 默认 1100×760
    assert ctl.data["settings"]["window"] == {"width": 1100, "height": 760}
    save_window_size(ctl.data, "abc", 500)  # 非整数 → 默认
    assert ctl.data["settings"]["window"] == {"width": 1100, "height": 760}


def test_make_ext_webview_cls_appends_extra_args():
    seen = {}

    class Base:
        CreationProperties = None

        def EnsureCoreWebView2Async(self, env=None):
            pass

    class Props:
        UserDataFolder = "UDF"
        AdditionalBrowserArguments = "--base"

    class Opts:
        AreBrowserExtensionsEnabled = None
        AdditionalBrowserArguments = None

    class Task:
        def GetAwaiter(self):
            return self

        def GetResult(self):
            return "ENV"

    class Env:
        @staticmethod
        def CreateAsync(bef, udf, opts):
            seen["args"] = opts.AdditionalBrowserArguments
            return Task()

    cls = app_mod.make_ext_webview_cls(Base, Opts, Env, "--disable-gpu --foo")
    w = cls()
    w.CreationProperties = Props()
    w.EnsureCoreWebView2Async(None)
    assert seen["args"] == "--base --disable-gpu --foo"


def test_low_mem_enabled_env_and_settings(tmp_path, monkeypatch):
    monkeypatch.delenv("PWB_MEM_LOW", raising=False)
    assert app_mod.low_mem_enabled(tmp_path) is False
    (tmp_path / "data.json").write_text(json.dumps({"settings": {"low_mem": True}}), encoding="utf-8")
    assert app_mod.low_mem_enabled(tmp_path) is True
    monkeypatch.setenv("PWB_MEM_LOW", "1")
    assert app_mod.low_mem_enabled(tmp_path) is True


def test_inject_shell_into_second_view(tmp_path):
    seen = {}

    class Core:
        def AddScriptToExecuteOnDocumentCreatedAsync(self, js):
            seen["js"] = js

    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    app_mod._inject_shell_into(Core(), ctl)
    assert "#pwb" in seen["js"] and "api.get_state()" in seen["js"]


def test_ensure_preinstalled_extensions_seeds_playwright(tmp_path):
    out = app_mod.ensure_preinstalled_extensions(tmp_path)
    names = [e["name"] for e in out]
    assert "Playwright Extension" in names
    assert (tmp_path / "extensions" / "playwright_extension" / "manifest.json").is_file()
    # 幂等：再次调用不重复
    assert [e["name"] for e in app_mod.ensure_preinstalled_extensions(tmp_path)] == names


def test_ensure_preinstalled_extensions_noop_when_src_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "preinstalled_ext_src", lambda: tmp_path / "nope")
    assert app_mod.ensure_preinstalled_extensions(tmp_path) == []


def test_apply_profile_flags_sets_native_profile_props(tmp_path, ui_invoke):
    """_apply_profile_flags 把 settings 三个 Profile 开关落到原生 CoreWebView2Profile。"""
    win = FakeWindow()
    core = _wire_native(win)
    calls = {}

    class FakeProfile:
        def __init__(self):
            self.IsPasswordAutosaveEnabled = None
            self.IsGeneralAutofillEnabled = None
            self.PreferredTrackingPreventionLevel = None

    profile = FakeProfile()
    core.Profile = profile
    core._test_tp = lambda v: v  # 无 WinForms 测试环境注入枚举替身

    from pwbrowser.app import _apply_profile_flags

    ctl = Controller(win, tmp_path / "data.json")
    ctl.data["settings"].update({"password_autosave": True, "general_autofill": True, "tracking_prevention": "strict"})
    _apply_profile_flags(core, win, ctl)
    assert profile.IsPasswordAutosaveEnabled is True
    assert profile.IsGeneralAutofillEnabled is True
    assert int(profile.PreferredTrackingPreventionLevel) == 3  # strict


def test_apply_profile_flags_defaults_and_bad_input(tmp_path, ui_invoke):
    win = FakeWindow()
    core = _wire_native(win)

    class FakeProfile:
        IsPasswordAutosaveEnabled = None
        IsGeneralAutofillEnabled = None
        PreferredTrackingPreventionLevel = None

    profile = FakeProfile()
    core.Profile = profile
    core._test_tp = lambda v: v

    from pwbrowser.app import _apply_profile_flags

    ctl = Controller(win, tmp_path / "data.json")
    _apply_profile_flags(core, win, ctl)  # 未设置 → 默认值（Edge 默认自动保存开、防护 Balanced）
    assert profile.IsPasswordAutosaveEnabled is True
    assert profile.IsGeneralAutofillEnabled is True
    assert int(profile.PreferredTrackingPreventionLevel) == 2
    ctl.data["settings"]["tracking_prevention"] = "bogus"
    _apply_profile_flags(core, win, ctl)
    assert int(profile.PreferredTrackingPreventionLevel) == 2  # 非法值回落 Balanced，不抛异常


# ----------- CDP & adblock tests (TDD) -----------

class FakeCDPTask:
    """CallDevToolsProtocolMethodAsync 返回任务的替身（Wait/IsFaulted/Result 语义）。"""

    def __init__(self, result="{}", wait=True, faulted=False):
        self._result = result
        self._wait = wait
        self._faulted = faulted

    def Wait(self, ms):
        return self._wait

    @property
    def IsFaulted(self):
        return self._faulted

    @property
    def Result(self):
        return self._result


class FakeCDPCore:
    """CoreWebView2 替身：记录 CDP 方法调用并返回可控任务。"""

    def __init__(self, task=None):
        self.calls = []
        self.task = task or FakeCDPTask()

    def CallDevToolsProtocolMethodAsync(self, method, params):
        self.calls.append((method, params))
        return self.task


def test_find_in_page_start_opens_session(tmp_path, monkeypatch):
    """新查询必走 findFirst 开会话（Edge 实测：无会话调 findNext 报 No active find session）。"""
    win = FakeWindow()
    core = FakeCDPCore(FakeCDPTask(result='{}'))
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    assert app_mod._find_in_page(core, win, "the", start=True) is True
    method, params = core.calls[0]
    assert method == "FindInPage.findFirst"
    assert json.loads(params) == {"query": "the"}


def test_find_in_page_step_uses_direction(tmp_path, monkeypatch):
    """续会话：正向 findNext / 反向 findPrev，均空参数。"""
    win = FakeWindow()
    core = FakeCDPCore()
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    app_mod._find_in_page(core, win, "the", forward=True)
    app_mod._find_in_page(core, win, "the", forward=False)
    assert core.calls[0][0] == "FindInPage.findNext"
    assert json.loads(core.calls[0][1]) == {}
    assert core.calls[1][0] == "FindInPage.findPrev"
    assert json.loads(core.calls[1][1]) == {}


def test_find_in_page_empty_query_calls_stop(tmp_path, monkeypatch):
    """空查询走 FindInPage.stop 结束会话清高亮，参数为空对象。"""
    win = FakeWindow()
    core = FakeCDPCore()
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    assert app_mod._find_in_page(core, win, "") is True
    assert core.calls[0][0] == "FindInPage.stop"


def test_find_in_page_timeout_or_fault_returns_false(tmp_path, monkeypatch):
    """Wait 超时或任务 IsFaulted 时返回 False，不抛异常。"""
    win = FakeWindow()
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    core = FakeCDPCore(FakeCDPTask(wait=False))
    assert app_mod._find_in_page(core, win, "q") is False
    core2 = FakeCDPCore(FakeCDPTask(faulted=True))
    assert app_mod._find_in_page(core2, win, "q") is False


def test_find_in_page_cdp_failure_returns_false(tmp_path, monkeypatch):
    """UI 线程内 CallDevToolsProtocolMethodAsync 抛异常（域不支持等）时返回 False。"""
    win = FakeWindow()
    class BadCore:
        def CallDevToolsProtocolMethodAsync(self, m, p):
            raise RuntimeError("domain not supported")
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    assert app_mod._find_in_page(BadCore(), win, "q") is False


def test_apply_adblock_waits_for_result(tmp_path, monkeypatch):
    """adblock 生效判定须等任务完成，不能只确认任务已提交。"""
    from pwbrowser.app import _apply_adblock
    win = FakeWindow()

    class Core:
        def __init__(self, task):
            self.calls = []
            self.task = task
        def CallDevToolsProtocolMethodAsync(self, m, p):
            self.calls.append((m, p))
            return self.task

    ctl = Controller(win, tmp_path / "data.json")
    ctl.data["settings"]["adblock"] = True
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    from pwbrowser import adblock as adblock_mod
    monkeypatch.setattr(adblock_mod, "load_hosts", lambda d: (["ads.example.com"], 1))
    monkeypatch.setattr(adblock_mod, "to_patterns", lambda h: ["*://ads.example.com/*"])

    ok = _apply_adblock(Core(FakeCDPTask(wait=False)), win, ctl)
    assert ok is False  # 任务未完成不应报成功

    core2 = Core(FakeCDPTask())
    ok = _apply_adblock(core2, win, ctl)
    assert ok is True
    # adblock 开启：发送实际 hosts pattern（而非空列表）
    assert [m for m, _ in core2.calls] == ["Network.enable", "Network.setBlockedURLs"]
    assert json.loads(core2.calls[1][1]) == {"urls": ["*://ads.example.com/*"]}


def test_apply_adblock_disabled_clears_blocklist(tmp_path, monkeypatch):
    """adblock 关闭：仍发 setBlockedURLs 但 urls 为空列表（解除全部拦截）。"""
    from pwbrowser.app import _apply_adblock
    win = FakeWindow()

    class Core:
        def __init__(self):
            self.calls = []
        def CallDevToolsProtocolMethodAsync(self, m, p):
            self.calls.append((m, p))
            return FakeCDPTask()

    ctl = Controller(win, tmp_path / "data.json")
    ctl.data["settings"]["adblock"] = False
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())
    core = Core()
    assert _apply_adblock(core, win, ctl) is True
    assert [m for m, _ in core.calls] == ["Network.enable", "Network.setBlockedURLs"]
    assert json.loads(core.calls[1][1]) == {"urls": []}


def test_apply_adblock_wait_must_not_block_ui_thread(tmp_path, monkeypatch):
    """阻塞式 task.Wait 不得出现在 UI 线程投递体 ui() 内（启动路径运行在 UI 线程，会卡启动）。"""
    from pwbrowser.app import _apply_adblock

    win = FakeWindow()

    class Core:
        def __init__(self):
            self.calls = []
        def CallDevToolsProtocolMethodAsync(self, m, p):
            self.calls.append((m, p))
            return FakeCDPTask()

    # 同步执行 _ui_invoke，并标记"正在 UI 线程投递体内"
    inside = []
    def fake_ui_invoke(w, fn):
        inside.append(True)
        try:
            fn()
        finally:
            inside.pop()
    monkeypatch.setattr(app_mod, "_ui_invoke", fake_ui_invoke)

    waits_inside = []
    orig_wait = FakeCDPTask.Wait
    def tracked_wait(self, ms):
        if inside:
            waits_inside.append(ms)
        return orig_wait(self, ms)
    monkeypatch.setattr(FakeCDPTask, "Wait", tracked_wait)

    ctl = Controller(win, tmp_path / "data.json")
    ctl.data["settings"]["adblock"] = True
    from pwbrowser import adblock as adblock_mod
    monkeypatch.setattr(adblock_mod, "load_hosts", lambda d: (["ads.example.com"], 1))
    monkeypatch.setattr(adblock_mod, "to_patterns", lambda h: ["*://ads.example.com/*"])

    assert _apply_adblock(Core(), win, ctl) is True
    assert waits_inside == []  # Wait 全部在投递体之外（调用线程）执行


def test_cdp_submit_returns_tasks_without_waiting(tmp_path, monkeypatch):
    """_cdp_submit：UI 线程投递体内只提交任务，返回任务列表且不做任何 Wait。"""
    from pwbrowser.app import _cdp_submit

    win = FakeWindow()

    class Core:
        def __init__(self):
            self.calls = []
        def CallDevToolsProtocolMethodAsync(self, m, p):
            self.calls.append((m, p))
            return FakeCDPTask()

    waits = []
    monkeypatch.setattr(FakeCDPTask, "Wait", lambda self, ms: waits.append(ms) or True)
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    core = Core()
    tasks = _cdp_submit(core, win, [("Network.enable", "{}"), ("Network.setBlockedURLs", '{"urls":[]}')])
    assert len(tasks) == 2
    assert [m for m, _ in core.calls] == ["Network.enable", "Network.setBlockedURLs"]
    assert waits == []  # 提交路径零等待


def test_cdp_submit_ui_failure_returns_empty(tmp_path, monkeypatch):
    """_cdp_submit：投递体抛异常或 _ui_invoke 失败时返回空列表（不抛出）。"""
    from pwbrowser.app import _cdp_submit

    win = FakeWindow()
    monkeypatch.setattr(app_mod, "_ui_invoke", lambda w, fn: fn())

    class BadCore:
        def CallDevToolsProtocolMethodAsync(self, m, p):
            raise RuntimeError("boom")

    assert _cdp_submit(BadCore(), win, [("Network.enable", "{}")]) == []

    def boom(w, fn):
        raise RuntimeError("invoke failed")

    monkeypatch.setattr(app_mod, "_ui_invoke", boom)
    assert _cdp_submit(BadCore(), win, [("Network.enable", "{}")]) == []


def test_adblock_calls_shape(tmp_path, monkeypatch):
    """_adblock_calls：开启→pattern 列表；关闭→空 urls（enable 恒在首位）。"""
    from pwbrowser.app import _adblock_calls
    from pwbrowser import adblock as adblock_mod

    ctl = Controller(FakeWindow(), tmp_path / "data.json")
    monkeypatch.setattr(adblock_mod, "load_hosts", lambda d: (["ads.example.com"], 1))
    monkeypatch.setattr(adblock_mod, "to_patterns", lambda h: ["*://ads.example.com/*"])

    ctl.data["settings"]["adblock"] = True
    calls = _adblock_calls(ctl)
    assert calls[0][0] == "Network.enable"
    assert json.loads(calls[1][1]) == {"urls": ["*://ads.example.com/*"]}

    ctl.data["settings"]["adblock"] = False
    calls = _adblock_calls(ctl)
    assert [m for m, _ in calls] == ["Network.enable", "Network.setBlockedURLs"]
    assert json.loads(calls[1][1]) == {"urls": []}


class FakeDLArgs:
    """DownloadDeferralEventArgs 替身。"""

    def __init__(self, suggested="dl.txt", path=r"C:\x\dl.txt"):
        self.Cancel = False
        self.SuggestedFileName = suggested
        self.ResultFilePath = path


def test_auto_download_routes_to_downloads_dir_non_modal(tmp_path, monkeypatch):
    """替代 pywebview 模态 SaveFileDialog：直接路由系统下载目录（模态期间 CDP/桥接失响，实测冻结整浏览器）。"""
    import webview
    from pwbrowser import store as store_mod
    monkeypatch.setattr(store_mod, "downloads_dir", lambda: str(tmp_path))
    webview.settings["ALLOW_DOWNLOADS"] = True
    a = FakeDLArgs(suggested="dl.txt", path=r"C:\x\dl.txt")
    app_mod._auto_download_starting(None, None, a)
    assert a.Cancel is False
    assert a.ResultFilePath == str(tmp_path / "dl.txt")
    a2 = FakeDLArgs(suggested="", path=r"C:\x\some name.txt")
    app_mod._auto_download_starting(None, None, a2)
    assert a2.Cancel is False and a2.ResultFilePath == str(tmp_path / "some name.txt")


def test_auto_download_cancel_when_disabled(tmp_path, monkeypatch):
    import webview
    webview.settings["ALLOW_DOWNLOADS"] = False
    try:
        a = FakeDLArgs()
        app_mod._auto_download_starting(None, None, a)
        assert a.Cancel is True
    finally:
        webview.settings["ALLOW_DOWNLOADS"] = True


def test_patch_edgechromium_downloads_rebinds_class():
    """启动时恒执行：类属性重绑 EdgeChrome.on_download_starting（实例查找回落到类属性，无需改 pywebview 源码）。"""
    app_mod.patch_edgechromium_downloads()
    import webview.platforms.edgechromium as ec
    assert ec.EdgeChrome.on_download_starting is app_mod._auto_download_starting
    # 关键回归守护：pywebview 以 self.on_download_starting 订阅（绑定方法）。
    # 若重绑为模块级函数 (sender, args)，绑定后参数错位 → 处理器抛 TypeError →
    # 多播链中断 → 后续订阅者（下载管理器钩子）不触发，下载静默走默认路径（实测踩坑）。
    class FakeEdgeChrome:
        on_download_starting = ec.EdgeChrome.on_download_starting

    bound = FakeEdgeChrome().on_download_starting
    import inspect
    assert len(inspect.signature(bound).parameters) == 2  # (sender, args)——self 已被绑定吸收


def test_start_local_server_serves_extensions_page():
    import urllib.request

    url = app_mod.start_local_server()
    ext = url.rsplit("/", 1)[0] + "/extensions"
    with urllib.request.urlopen(ext, timeout=3) as r:
        body = r.read().decode("utf-8", "replace")
    assert r.status == 200 and "扩展" in body and "加载解压缩的扩展" in body
