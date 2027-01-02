"""窗口创建与事件装配。pywebview 的 import 仅出现在本层（便于测试以 stub 替换）。

外壳（工具栏/标签/菜单）经 WebView2 的「文档起始脚本」钩子注入，而非 run_js/事件触发：
run_js 底层是 webview.Invoke + 无超时 semaphore，在 GUI 线程的事件回调里调用会死锁，
故改由 C# CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync 一次性挂载，每页自动重跑。
扩展：子类化 edgechromium.WebView2 拦截 EnsureCoreWebView2Async，以带
AreBrowserExtensionsEnabled=True 的环境选项创建 WebView2 环境，再经 Profile 加载
data/extensions/ 下未打包扩展（需 private_mode=False 的持久 Profile）。
"""
import base64
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

from pwbrowser import store, ui
from pwbrowser.controller import Controller
from pwbrowser.extensions import extensions_dir, scan_extensions


def preinstalled_ext_src() -> Path:
    """随包预装扩展源目录（开发模式=仓库 tools/；冻结=spec datas 落在 _internal/tools/）。"""
    name = "tools/playwright_extension"
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", "")) / name
        if bundled.is_dir():
            return bundled
        return Path(sys.argv[0]).resolve().parent / name
    return Path(__file__).resolve().parent.parent.parent / name


def ensure_preinstalled_extensions(data_dir) -> list:
    """启动时把预装扩展（Playwright Extension，未打包 MV3）播种到数据目录 extensions/；已存在则跳过。"""
    src = preinstalled_ext_src()
    if not src.is_dir():
        return []
    ext_dir = extensions_dir(data_dir)
    ext_dir.mkdir(parents=True, exist_ok=True)
    dst = ext_dir / src.name
    if not (dst / "manifest.json").is_file():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    return scan_extensions(ext_dir)


def data_dir() -> Path:
    if os.environ.get("PWB_DATA_DIR"):
        return Path(os.environ["PWB_DATA_DIR"])
    if getattr(sys, "frozen", False):
        return Path(os.path.dirname(sys.argv[0])) / "data"
    return Path(__file__).resolve().parent.parent.parent / "data"


_LOCAL_BASE = [""]


def start_local_server() -> str:
    """启动仅监听 127.0.0.1 随机端口的本地新标签页服务，返回其 URL。"""
    import http.server

    from pwbrowser import startpage

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), startpage.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    _LOCAL_BASE[0] = base
    return f"{base}/newtab"


def low_mem_enabled(d=None) -> bool:
    """低内存模式：环境变量 PWB_MEM_LOW=1 或 settings.low_mem（重启生效）。"""
    if os.environ.get("PWB_MEM_LOW") == "1":
        return True
    try:
        data = json.loads((Path(d or data_dir()) / "data.json").read_text(encoding="utf-8"))
        return bool(data.get("settings", {}).get("low_mem", False))
    except Exception:
        return False


def initial_url(ctl: Controller) -> str:
    t = ctl.tabs.active()
    url = t.url if t else ctl.data["settings"]["home"]
    return ctl._target(url) or url


def want_native_chrome() -> bool:
    """是否走原生 chrome（方案 A）。默认开（实测内存最优）；PWB_NATIVE_CHROME=0 显式关闭以走注入式外壳。"""
    return os.environ.get("PWB_NATIVE_CHROME") != "0"


def inject_js(ctl: Controller) -> str:
    """文档起始脚本（外壳 + 用户脚本）；测试与非 WebView2 后端复用。"""
    return ui.doc_start_js(ctl.user_scripts())


def make_ext_webview_cls(base, Options, Env, extra_args: str = ""):
    """生成拦截 EnsureCoreWebView2Async 的子类：开启浏览器扩展 + 追加自定义浏览器参数。"""

    class ExtWebView2(base):
        def EnsureCoreWebView2Async(self, env=None):
            if env is None:
                props = self.CreationProperties
                opts = Options()
                opts.AreBrowserExtensionsEnabled = True
                args = ""
                if props is not None and getattr(props, "AdditionalBrowserArguments", None):
                    args = props.AdditionalBrowserArguments
                if extra_args:
                    args = (args + " " + extra_args).strip()
                if args:
                    opts.AdditionalBrowserArguments = args
                env = Env.CreateAsync(
                    None, getattr(props, "UserDataFolder", None), opts
                ).GetAwaiter().GetResult()
            return base.EnsureCoreWebView2Async(self, env)

    return ExtWebView2


def enable_browser_extensions(extra_args: str = "") -> bool:
    """在 webview.start 之前替换 edgechromium.WebView2 为自定义环境子类（扩展开关 + 额外浏览器参数）。"""
    try:
        import webview.platforms.edgechromium as ec
        from Microsoft.Web.WebView2.Core import CoreWebView2Environment, CoreWebView2EnvironmentOptions

        if getattr(ec, "_pwb_ext_patched", False):
            return True
        ec.WebView2 = make_ext_webview_cls(
            ec.WebView2, CoreWebView2EnvironmentOptions, CoreWebView2Environment, extra_args
        )
        ec._pwb_ext_patched = True
        return True
    except Exception:
        return False


def start_extensions(core, ext_dir, disabled=None) -> list:
    """向 CoreWebView2Profile 注册未打包扩展（跳过停用项），返回异步任务列表（UI 线程调用）。"""
    disabled = set(disabled or [])
    tasks = []
    for e in scan_extensions(ext_dir):
        if os.path.basename(e["dir"]) in disabled:
            continue
        try:
            tasks.append(core.Profile.AddBrowserExtensionAsync(e["dir"]))
        except Exception:
            pass
    return tasks


def _collect_ext_objs(window, ctl: Controller, tasks: list, ids: list) -> None:
    """等扩展任务完成后在 UI 线程读取扩展对象（COM 结果须在 UI 线程取），存入 ctl._ext_objs。"""
    _wait_tasks(tasks, timeout=5.0)

    def ui() -> None:
        for eid, t in zip(ids, tasks):
            try:
                if getattr(t, "IsCompleted", False) and not getattr(t, "IsFaulted", True):
                    ctl._ext_objs[eid] = t.Result
            except Exception:
                pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass


def _ext_reload(window, ctl: Controller) -> bool:
    """热刷新扩展：对当前启用扩展重新调用 AddBrowserExtensionAsync（新增/修改无需重启）。"""
    holder = {}

    def ui() -> None:
        try:
            core = window.native.browser.webview.CoreWebView2
            ext_dir = extensions_dir(os.path.dirname(ctl.data_path))
            disabled = set(ctl.data.get("extensions_disabled", []))
            tasks, ids = [], []
            for e in scan_extensions(ext_dir):
                eid = os.path.basename(e["dir"])
                if eid in disabled:
                    continue
                try:
                    tasks.append(core.Profile.AddBrowserExtensionAsync(e["dir"]))
                    ids.append(eid)
                except Exception:
                    pass
            holder["ok"] = True
            if tasks:
                threading.Thread(target=_collect_ext_objs, args=(window, ctl, tasks, ids), daemon=True).start()
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass
    return holder.get("ok", False)


def _ext_toggle(window, ctl: Controller, eid: str, enable: bool) -> bool:
    """原生启用/停用扩展；停用的扩展启动时未加载，重新启用走 AddBrowserExtensionAsync。"""
    import webview.platforms.edgechromium as ec

    holder = {}

    def ui() -> None:
        try:
            core = window.native.browser.webview.CoreWebView2
            ext = ctl._ext_objs.get(eid)
            if ext is not None:
                ext.EnableAsync(bool(enable))
                holder["ok"] = True
                return
            if enable:
                d = os.path.join(str(extensions_dir(os.path.dirname(ctl.data_path))), eid)
                if os.path.isfile(os.path.join(d, "manifest.json")):
                    t = core.Profile.AddBrowserExtensionAsync(d)
                    ctl._ext_objs[eid] = t  # 占位；后续由 _collect 覆盖为真实对象亦可
                    holder["ok"] = True
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass
    return holder.get("ok", False)


def _wait_tasks(tasks, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline and any(not getattr(t, "IsCompleted", True) for t in tasks):
        time.sleep(0.05)


def _goto_initial(core, window, ctl: Controller) -> None:
    """初始导航：原生 core.Navigate（不经 pywebview load_url：免清空事件、免等 _pywebviewready）。"""
    url = initial_url(ctl)
    if not url:
        return
    ctl._loaded_url = url
    try:
        core.Navigate(url)
        return
    except Exception:
        pass
    try:
        window.load_url(url)
    except Exception:
        pass


def _screenshot(window, ctl: Controller):
    """CapturePreviewAsync 截当前视口 → data/screenshots/*.png；返回路径。"""
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat

    holder = {}

    def ui() -> None:
        core = window.native.browser.webview.CoreWebView2
        stream = MemoryStream()
        holder["stream"] = stream
        holder["task"] = core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, stream)

    _ui_invoke(window, ui)
    holder["task"].Wait(5000)
    d = Path(ctl.data_path).parent / "screenshots"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"pwb-{int(time.time())}.png"
    out.write_bytes(bytes(holder["stream"].ToArray()))
    return str(out)


def _toggle_fullscreen(window) -> bool:
    def ui() -> None:
        try:
            window.toggle_fullscreen()
        except Exception:
            pass

    _ui_invoke(window, ui)
    return True


def _open_devtools(window) -> bool:
    """开发者工具（Edge F12 / Ctrl+Shift+I / 右键检查）：开启并打开 WebView2 DevTools。"""
    def ui() -> None:
        try:
            core = window.native.browser.webview.CoreWebView2
            core.Settings.AreDevToolsEnabled = True
            core.OpenDevToolsWindow()
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
        return True
    except Exception:
        return False


def _print_page(window) -> bool:
    from Microsoft.Web.WebView2.Core import CoreWebView2PrintDialogKind

    _ui_invoke(
        window,
        lambda: window.native.browser.webview.CoreWebView2.ShowPrintUI(CoreWebView2PrintDialogKind.Browser),
    )
    return True


def _inject_shell_into(core, ctl: Controller) -> None:
    """向第二个 WebView2 注入同一份文档起始脚本（桥接不可用时外壳仍挂载 CSS+HTML）。"""
    try:
        core.AddScriptToExecuteOnDocumentCreatedAsync(inject_js(ctl))
    except Exception:
        pass


def _toggle_split(window, ctl: Controller) -> bool:
    """分屏：同 WinForms 窗体右侧停靠第二个 WebView2 显示当前页；再次调用关闭。"""
    form = window.native
    existing = getattr(ctl, "_split_view", None)
    if existing is not None:
        def _remove() -> None:
            try:
                form.Controls.Remove(existing)
            except Exception:
                pass
            try:
                existing.Dispose()
            except Exception:
                pass

        try:
            _ui_invoke(window, _remove)
        except Exception:
            pass
        ctl._split_view = None
        return False
    holder = {}

    def ui() -> None:
        import webview.platforms.edgechromium as ec
        from System.Windows.Forms import DockStyle

        view = ec.WebView2()
        props = ec.CoreWebView2CreationProperties()
        props.UserDataFolder = str(Path(ctl.data_path).parent / "EBWebView_split")
        view.CreationProperties = props
        view.Dock = DockStyle.Right
        view.Width = max(320, int(form.Width / 2))

        def on_ready(sender, args) -> None:
            try:
                if args.IsSuccess:
                    _inject_shell_into(sender.CoreWebView2, ctl)
                    sender.CoreWebView2.Navigate(initial_url(ctl))
            except Exception:
                pass

        form.Controls.Add(view)
        view.CoreWebView2InitializationCompleted += on_ready
        view.EnsureCoreWebView2Async(None)
        holder["view"] = view

    _ui_invoke(window, ui)
    ctl._split_view = holder.get("view")
    return ctl._split_view is not None


def _find_in_page(core, window, text: str, forward: bool = True, start: bool = False):
    """Edge 原生 CDP FindInPage（/json/protocol 实测：会话式，无大小写/无匹配数）。

    start=True 新查询 → findFirst 开会话；否则续会话 → findNext/findPrev；
    空查询 → stop 结束会话并清高亮。无会话时 findNext 会报错，故新词必须 start。
    """
    holder = {}
    if not text:
        method, params = "FindInPage.stop", {}
    elif start:
        method, params = "FindInPage.findFirst", {"query": text}
    else:
        method, params = "FindInPage.findPrev" if not forward else "FindInPage.findNext", {}

    def ui() -> None:
        try:
            import json as _j
            holder["task"] = core.CallDevToolsProtocolMethodAsync(method, _j.dumps(params))
        except Exception:
            pass

    _ui_invoke(window, ui)
    task = holder.get("task")
    if task is not None:
        try:
            if not task.Wait(5000) or task.IsFaulted:
                return False
            return True
        except Exception:
            return False
    return False


def _native_nav(core, window, method: str):
    """在 UI 线程调用 CoreWebView2.GoBack/GoForward/Reload；可执行返回 True。"""
    holder = {}

    def ui() -> None:
        try:
            if method == "back" and not core.CanGoBack:
                return
            if method == "forward" and not core.CanGoForward:
                return
            getattr(core, {"back": "GoBack", "forward": "GoForward", "reload": "Reload"}[method])()
            holder["ok"] = True
        except Exception:
            pass

    _ui_invoke(window, ui)
    return holder.get("ok", False)


def _apply_mem_level(core, low: bool) -> None:
    try:
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as L

        core.MemoryUsageTargetLevel = L.Low if low else L.Normal
    except Exception:
        pass


_TRACK_LEVELS = {"off": 0, "basic": 1, "balanced": 2, "strict": 3}


def _apply_profile_flags(core, window, ctl: Controller) -> bool:
    """把 settings 的 Profile 开关落到原生 CoreWebView2Profile（WebView2 原生能力）。

    password_autosave / general_autofill：默认 True（与 Edge 一致）；
    tracking_prevention：off/basic/balanced/strict，默认 balanced（Edge 默认）。
    """
    s = ctl.data["settings"]

    def ui() -> None:
        try:
            p = core.Profile
            p.IsPasswordAutosaveEnabled = bool(s.get("password_autosave", True))
            p.IsGeneralAutofillEnabled = bool(s.get("general_autofill", True))
            level = _TRACK_LEVELS.get(str(s.get("tracking_prevention", "balanced")).lower(), 2)
            tp = getattr(core, "_test_tp", None)
            if tp is None:
                from Microsoft.Web.WebView2.Core import CoreWebView2TrackingPreventionLevel as tp
            p.PreferredTrackingPreventionLevel = tp(level)
            holder["ok"] = True
        except Exception:
            pass

    holder = {}
    try:
        _ui_invoke(window, ui)
    except Exception:
        pass
    return bool(holder.get("ok"))


def _adblock_calls(ctl: Controller) -> list:
    """adblock 的 CDP 调用序列：enable + setBlockedURLs（关闭/无规则时空列表=解除拦截）。"""
    from pwbrowser import adblock

    if ctl.data["settings"].get("adblock"):
        hosts, _ = adblock.load_hosts(Path(ctl.data_path).parent / "adblock")
        pats = adblock.to_patterns(hosts)
    else:
        pats = []
    return [("Network.enable", "{}"), ("Network.setBlockedURLs", json.dumps({"urls": pats}))]


def _cdp_submit(core, window, calls) -> list:
    """在 UI 线程提交 CDP 调用（不等待结果），返回异步任务列表。"""
    holder = {}

    def ui() -> None:
        try:
            holder["tasks"] = [core.CallDevToolsProtocolMethodAsync(m, p) for m, p in calls]
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass
    return holder.get("tasks", [])


def _apply_adblock(core, window, ctl: Controller) -> bool:
    """广告/追踪拦截：CDP Network.setBlockedURLs（原生能力，零第三方依赖）。
    settings.adblock 开启时生效；关闭或无规则时清空（空列表=解除全部拦截）。
    任务须 Wait 通过且未 IsFaulted 才判定成功。"""
    tasks = _cdp_submit(core, window, _adblock_calls(ctl))
    return bool(tasks) and all(t.Wait(5000) and not t.IsFaulted for t in tasks)


def _suspend_webview(window) -> None:
    """窗口最小化：隐藏主 WebView 并挂起渲染（TrySuspend 要求 IsVisible=false）。"""

    def ui() -> None:
        try:
            view = window.native.browser.webview
            view.Visible = False
            core = view.CoreWebView2
            _apply_mem_level(core, True)
            core.TrySuspendAsync()
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass


def _resume_webview(window) -> None:
    """窗口恢复：显示主 WebView、Resume 并恢复 Normal 内存目标等级。"""

    def ui() -> None:
        try:
            view = window.native.browser.webview
            view.Visible = True
            core = view.CoreWebView2
            core.Resume()
            _apply_mem_level(core, False)
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass


def _set_zoom(window, factor: float) -> bool:
    """原生缩放：WinForms WebView2.ZoomFactor（UI 线程）。"""
    def ui() -> None:
        window.native.browser.webview.ZoomFactor = float(factor)

    try:
        _ui_invoke(window, ui)
        return True
    except Exception:
        return False


def _native_mute(window, ctl: Controller, i: int, muted: bool) -> None:
    def ui() -> None:
        if ctl.tabs.index != i:
            return
        core = window.native.browser.webview.CoreWebView2
        try:
            core.IsMuted = bool(muted)
        except Exception:
            try:
                core.SetIsMuted(bool(muted))
            except Exception:
                pass

    _ui_invoke(window, ui)


def _save_pdf(window, ctl: Controller):
    """原生 PrintToPdfAsync 保存当前页为 PDF；返回路径或 None。"""
    d = Path(ctl.data_path).parent / "pdf"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"pwb-{int(time.time())}.pdf"
    holder = {}

    def ui() -> None:
        core = window.native.browser.webview.CoreWebView2
        settings = core.Environment.CreatePrintSettings()
        holder["task"] = core.PrintToPdfAsync(str(out), settings)

    try:
        _ui_invoke(window, ui)
        task = holder["task"]
        if not task.Wait(15000) or task.IsFaulted:
            return None
        return str(out) if task.Result and out.exists() else None
    except Exception:
        return None


def _save_mhtml(window, ctl: Controller):
    """原生 CDP Page.captureSnapshot 另存当前页为 MHTML（单文件网页）。"""
    d = Path(ctl.data_path).parent / "mhtml"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"pwb-{int(time.time())}.mhtml"
    holder = {}

    def ui() -> None:
        core = window.native.browser.webview.CoreWebView2
        holder["task"] = core.CallDevToolsProtocolMethodAsync("Page.captureSnapshot", '{"format":"mhtml"}')

    try:
        _ui_invoke(window, ui)
        task = holder["task"]
        if not task.Wait(15000) or task.IsFaulted:
            return None

        data = json.loads(str(task.Result)).get("data", "")
        if not data:
            return None
        out.write_text(data, encoding="utf-8")
        return str(out)
    except Exception:
        return None


def _browsing_kinds():
    from System import Enum
    from Microsoft.Web.WebView2.Core import CoreWebView2BrowsingDataKinds as K

    bits = (int(K.Cookies) | int(K.DiskCache) | int(K.AllDomStorage)
            | int(K.IndexedDb) | int(K.ServiceWorkers) | int(K.CacheStorage))
    return Enum.ToObject(K, bits)


def _clear_site_data(window, ctl: Controller) -> bool:
    """原生 ClearBrowsingDataAsync 清除 Cookie/缓存/站点存储。"""
    holder = {}

    def ui() -> None:
        core = window.native.browser.webview.CoreWebView2
        holder["task"] = core.Profile.ClearBrowsingDataAsync(_browsing_kinds())

    try:
        _ui_invoke(window, ui)
        task = holder["task"]
        return bool(task.Wait(5000) and not task.IsFaulted)
    except Exception:
        return False


def _favicon_data_url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _install_favicon_hook(core, ctl: Controller) -> None:
    """FaviconChanged / IsDocumentPlayingAudioChanged → 标签图标与静音标记状态。"""
    try:
        from Microsoft.Web.WebView2.Core import CoreWebView2FaviconImageFormat
    except Exception:
        return

    def on_fav(sender, args) -> None:
        try:
            task = sender.GetFaviconAsync(CoreWebView2FaviconImageFormat.Png)
        except Exception:
            return

        def worker() -> None:
            try:
                if not task.Wait(2000) or task.IsFaulted:
                    return
                stream = task.Result
                if stream is None:
                    return
                from System.IO import MemoryStream

                ms = MemoryStream()
                stream.CopyTo(ms)
                data = bytes(ms.ToArray())
                if data:
                    ctl.favicon = _favicon_data_url(data)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def on_audio(sender, args) -> None:
        try:
            ctl.audio = bool(sender.IsDocumentPlayingAudio)
        except Exception:
            pass

    try:
        core.FaviconChanged += on_fav
        core.IsDocumentPlayingAudioChanged += on_audio
    except Exception:
        pass


def _install_nav_hook(core, ctl: Controller) -> None:
    """订阅 HistoryChanged/SourceChanged（UI 线程回调），把真实 URL/前进后退态同步到状态。"""

    def on_nav(sender, args) -> None:
        try:
            url = str(sender.Source)
            cb, cf = bool(sender.CanGoBack), bool(sender.CanGoForward)
            prev = ctl.nav_state or {}
            changed = prev.get("url") != url or prev.get("can_back") != cb or prev.get("can_forward") != cf
            ctl.nav_state = {"url": url, "can_back": cb, "can_forward": cf}
            ctl._loaded_url = url
            ctl.loading = False
            tab = ctl.tabs.active()
            if tab and url and url != tab.url:
                tab.url = url
                ctl.favicon = ""
                ctl.audio = False
                changed = True
            # 首次加载与每次真实跳转都记历史（连续重复由 record_history 去重；起始页/隐私模式跳过）
            if (tab and url and ctl.start_url and url != ctl.start_url
                    and not ctl.data["settings"].get("private")
                    and url != getattr(ctl, "_last_hist_url", None)):
                store.record_history(ctl.data, url, tab.title or "")
                ctl._last_hist_url = url
                changed = True
            if changed:
                ctl._persist()
        except Exception:
            pass

    try:
        core.HistoryChanged += on_nav
        core.SourceChanged += on_nav
    except Exception:
        pass


def _download_do(window, ctl: Controller, path: str, action: str) -> bool:
    op = getattr(ctl, "_download_ops", {}).get(path)
    if op is None:
        return False
    holder = {}

    def ui() -> None:
        try:
            getattr(op, {"pause": "Pause", "resume": "Resume", "cancel": "Cancel"}[action])()
            holder["ok"] = True
        except Exception:
            pass

    _ui_invoke(window, ui)
    return holder.get("ok", False)


def _maybe_install_downloaded_crx(ctl: Controller, path: str, mime: str) -> bool:
    """下载完成的 CRX（MIME application/x-chrome-extension）自动解包并热加载扩展。"""
    if mime != "application/x-chrome-extension":
        return False
    from pwbrowser.extensions import unpack_crx

    dest = Path(extensions_dir(os.path.dirname(ctl.data_path))) / (Path(path).stem or "store-ext")
    if dest.is_dir():
        shutil.rmtree(dest, ignore_errors=True)
    if not unpack_crx(path, dest):
        return False
    fn = ctl._native_actions.get("ext_reload")
    if callable(fn):
        try:
            fn()
        except Exception:
            return False
    return True


class _DownloadHooks:
    """DownloadStarting 事件处理器：必须是「被 ctl 强引用持有对象」的实例方法。

    实测 pythonnet 下闭包订阅 CoreWebView2 .NET 事件从不触发（GC/lifetime），
    pywebview 自身以绑定方法订阅的处理器（on_script_notify 等）均正常。"""

    def __init__(self, ctl: Controller, window) -> None:
        self.ctl = ctl
        self.window = window
        self.ops = {}

    def on_download(self, sender, args) -> None:
        try:
            op = args.DownloadOperation
            path = str(args.ResultFilePath)
            mime = str(getattr(op, "MimeType", "") or "")
            self.ops[path] = op
            store.record_download(
                self.ctl.data, str(op.Uri), path, "in_progress",
                int(op.BytesReceived), int(op.TotalBytesToReceive),
            )
            self.ctl._persist()

            def on_progress(s, a) -> None:
                try:
                    store.update_download_progress(
                        self.ctl.data, path, int(op.BytesReceived), int(op.TotalBytesToReceive)
                    )
                except Exception:
                    pass

            def on_state(s, a) -> None:
                try:
                    st = str(op.State)
                    state = "completed" if "Completed" in st else ("interrupted" if "Interrupted" in st else "in_progress")
                    store.update_download(self.ctl.data, path, state)
                    if state != "in_progress":
                        self.ops.pop(path, None)
                    self.ctl._persist()
                    if state == "completed" and mime == "application/x-chrome-extension":
                        _maybe_install_downloaded_crx(self.ctl, path, mime)
                except Exception:
                    pass

            op.BytesReceivedChanged += on_progress
            op.StateChanged += on_state
        except Exception:
            pass


def _install_download_hook(core, ctl: Controller, window=None) -> None:
    """订阅 DownloadStarting（pywebview 保存对话框之后触发），记录下载并支持进度与暂停/继续/取消。"""
    hooks = getattr(ctl, "_dl_hooks", None)
    if hooks is None:
        hooks = ctl._dl_hooks = _DownloadHooks(ctl, window)
    ctl._download_ops = hooks.ops
    if window is not None:
        ctl._native_actions["download_action"] = lambda path, action: _download_do(window, ctl, path, action)

    try:
        core.DownloadStarting += hooks.on_download
    except Exception:
        pass


def _ui_invoke(window, fn) -> None:
    """把回调投递到 WinForms UI 线程执行（CoreWebView2 仅允许 UI 线程访问）。"""
    from System import Func, Type

    window.native.Invoke(Func[Type](fn))


def _auto_download_starting(self, sender, args) -> None:
    """pywebview EdgeChrome.on_download_starting 的非模态替代（按绑定方法替换类属性，签名含 self）。

    pywebview 默认实现在 UI 线程弹 WinForms SaveFileDialog（模态）：模态打开期间 CDP/桥接失响、
    整浏览器冻结（实测 e2e 全局超时），下载也无法由下载管理器接管。这里直接路由到系统下载目录
    （Edge 下载管理器同语义：自动保存、不弹框、不阻塞）。

    签名必须是 (self, sender, args)：pywebview 以 `self.on_download_starting` 订阅，类属性查找
    产生绑定方法 → .NET 委托回调多传一个 self。若写成模块函数 (sender, args)，绑定后参数错位，
    处理器抛 TypeError——多播链中断，后续订阅者（下载管理器钩子）不触发，下载静默走默认路径。"""
    import os

    from webview import settings as wv_settings

    if not wv_settings.get("ALLOW_DOWNLOADS", True):
        args.Cancel = True
        return
    try:
        from pwbrowser import store

        name = str(getattr(args, "SuggestedFileName", "") or "").strip()
        if not name:
            name = os.path.basename(str(getattr(args, "ResultFilePath", "") or "")) or "download"
        args.ResultFilePath = os.path.join(store.downloads_dir(), name)
    except Exception:
        args.Cancel = True


def patch_edgechromium_downloads() -> None:
    """启动时恒执行：类属性重绑 EdgeChrome.on_download_starting（实例查找回落到类属性）。

    pywebview edgechromium 内为 `sender.CoreWebView2.DownloadStarting += self.on_download_starting`，
    替换类属性即可在不改 pywebview 源码的前提下接管下载路由。"""
    try:
        import webview.platforms.edgechromium as ec
    except Exception:
        return
    ec.EdgeChrome.on_download_starting = _auto_download_starting


def _save_window_size(window, ctl) -> None:
    """UI 线程读取窗口尺寸写入 settings（关闭/最小化时调用，跨启动恢复）。"""
    def ui() -> None:
        try:
            w, h = int(window.native.Width), int(window.native.Height)
            store.save_window_size(ctl.data, w, h)
        except Exception:
            pass

    try:
        _ui_invoke(window, ui)
    except Exception:
        pass


def _add_doc_start(window, ctl: Controller) -> None:
    """在 UI 线程挂载文档起始脚本并注册扩展，随后导航到真实首页。"""
    if getattr(ctl, "_docstart_added", False):
        return

    def _do() -> None:
        try:
            if want_native_chrome() and not getattr(ctl, "_native_chrome_on", False):
                # 原生 chrome（方案 A：WinForms 标签条/地址栏 + 每标签子 WebView2，零注入、实测内存最优）。
                # 构建失败（或非 WebView2 后端）时自动回退注入式外壳，保证可用。
                try:
                    from pwbrowser import native_chrome as nc

                    state = nc.build(window, ctl, _ui_invoke)
                    ctl._native_chrome = state
                    ctl._native_chrome_on = True
                    nc.open_url(window, ctl, state, initial_url(ctl))
                    return
                except Exception:
                    ctl._native_chrome_on = False
            core = window.native.browser.webview.CoreWebView2
            try:
                ctl.browser_version = core.BrowserVersionString
            except Exception:
                pass
            core.AddScriptToExecuteOnDocumentCreatedAsync(inject_js(ctl))
            ctl._docstart_added = True
            ctl._native_actions = {
                "screenshot": lambda: _screenshot(window, ctl),
                "print": lambda: _print_page(window),
                "devtools": lambda: _open_devtools(window),
                "fullscreen": lambda: _toggle_fullscreen(window),
                "split": lambda: _toggle_split(window, ctl),
                "back": lambda: _native_nav(core, window, "back"),
                "forward": lambda: _native_nav(core, window, "forward"),
                "reload": lambda: _native_nav(core, window, "reload"),
                "zoom": lambda z: _set_zoom(window, z),
                "pdf": lambda: _save_pdf(window, ctl),
                "mhtml": lambda: _save_mhtml(window, ctl),
                "clear_data": lambda: _clear_site_data(window, ctl),
                "ext_toggle": lambda eid, enable: _ext_toggle(window, ctl, eid, enable),
                "ext_reload": lambda: _ext_reload(window, ctl),
                "mute": lambda i, m: _native_mute(window, ctl, i, m),
                "find": lambda t, fw=True, st=False: _find_in_page(core, window, t, fw, st),
                "adblock": lambda: _apply_adblock(core, window, ctl),
                "password_autosave": lambda: _apply_profile_flags(core, window, ctl),
                "general_autofill": lambda: _apply_profile_flags(core, window, ctl),
                "tracking_prevention": lambda: _apply_profile_flags(core, window, ctl),
            }
            # 启动路径已在 UI 线程：仅提交 adblock 任务（enable + setBlockedURLs），不等待结果，避免阻塞启动
            _cdp_submit(core, window, _adblock_calls(ctl))
            _apply_profile_flags(core, window, ctl)
            _apply_mem_level(core, True)  # 默认内存优先提示（Low），配合最小化挂起
            _install_download_hook(core, ctl, window)
            _install_nav_hook(core, ctl)
            _install_favicon_hook(core, ctl)
            ext_dir = extensions_dir(os.path.dirname(ctl.data_path))
            disabled = set(ctl.data.get("extensions_disabled", []))
            tasks = start_extensions(core, ext_dir, disabled)
            ids = [os.path.basename(e["dir"]) for e in scan_extensions(ext_dir)
                   if os.path.basename(e["dir"]) not in disabled]
            if tasks:
                threading.Thread(target=_collect_ext_objs, args=(window, ctl, tasks, ids), daemon=True).start()
            _goto_initial(core, window, ctl)
        except Exception:
            import traceback
            traceback.print_exc()
            return

    try:
        _ui_invoke(window, _do)
    except Exception:
        return


def attach_events(window, ctl: Controller) -> None:
    def _loaded() -> None:
        _add_doc_start(window, ctl)

    def _closing() -> bool:
        _save_window_size(window, ctl)
        ctl._persist()
        try:
            if ctl.data["settings"].get("private"):
                window.native.browser.webview.CoreWebView2.Profile.ClearBrowsingDataAsync(_browsing_kinds())
        except Exception:
            pass
        return True

    def _minimized(*_a) -> None:
        _save_window_size(window, ctl)
        if getattr(ctl, "_native_chrome_on", False):
            try:
                from pwbrowser import native_chrome as nc

                nc.suspend_all(window, ctl, getattr(ctl, "_native_chrome", None))
            except Exception:
                pass
            return
        _suspend_webview(window)

    def _restored(*_a) -> None:
        if getattr(ctl, "_native_chrome_on", False):
            try:
                from pwbrowser import native_chrome as nc

                nc.restore_all(window, ctl, getattr(ctl, "_native_chrome", None))
            except Exception:
                pass
            return
        _resume_webview(window)

    window.events.loaded += _loaded
    window.events.closing += _closing
    window.events.minimized += _minimized
    window.events.restored += _restored


def create_app() -> dict:
    import webview

    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    ensure_preinstalled_extensions(d)
    ctl = Controller(None, d / "data.json")
    ctl.start_url = start_local_server()
    ctl.start_ext_url = (_LOCAL_BASE[0] + "/extensions") if _LOCAL_BASE[0] else ""
    s = ctl.data["settings"]
    # 起始页用内联 html（不联网即可触发 loaded → 桥接就绪）；
    # 不用 about:blank：pywebview 对 about:blank 不触发后续桥接注入。
    window = webview.create_window(
        "PyWebView Browser",
        html="<!doctype html><meta charset='utf-8'><title>PyWebView Browser</title><body></body>",
        js_api=ctl,
        width=s.get("window", {}).get("width", 1100),
        height=s.get("window", {}).get("height", 760),
        frameless=False,
        easy_drag=True,
    )
    ctl.window = window
    attach_events(window, ctl)
    return {"window": window, "ctl": ctl, "data_dir": d}


def main() -> None:
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    # 下载路由接管：pywebview 默认模态 SaveFileDialog 会冻结 UI 线程（CDP/桥接失响，实测），
    # 重绑为非模态自动保存（系统下载目录）
    patch_edgechromium_downloads()
    # 默认 True 会把 target=_blank/window.open 交给系统浏览器；置 False 让 pywebview 兜底在当前窗内加载
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    cdp_port = os.environ.get("PWB_CDP_PORT")
    if cdp_port:
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(cdp_port)
    # 无扩展且无额外浏览器参数时不动 WebView2 环境创建（pywebview 默认异步建环境，启动更快）；
    # 有扩展（扩展开关）或 PWB_BROWSER_ARGS（如 --disable-gpu 低内存）时才走同步环境补丁。
    extra_args = os.environ.get("PWB_BROWSER_ARGS", "").strip()
    if low_mem_enabled() and "--disable-gpu" not in extra_args:
        # 低内存模式：关闭 GPU 进程 + 限制渲染器 V8 堆（实测正常态 -12%、最小化后 -25%）
        extra_args = ("--disable-gpu --js-flags=--max-old-space-size=256 " + extra_args).strip()
    if scan_extensions(extensions_dir(data_dir())) or extra_args:
        enable_browser_extensions(extra_args)
    app = create_app()
    opts = {"private_mode": False, "storage_path": str(app["data_dir"])}
    if app["ctl"].data["settings"].get("user_agent"):
        opts["user_agent"] = app["ctl"].data["settings"]["user_agent"]
    webview.start(**opts)


if __name__ == "__main__":
    main()
