"""原生 chrome（WinForms）：标签条/地址栏为原生控件，内容为每标签独立子 WebView2。

对标 rust-chrome（wry build_as_child 每标签一 WebView）：
- chrome 不注入任何页面脚本；切换标签 = 子 WebView 可见性切换（零导航、零闪烁）。
- 背景标签可 TrySuspendAsync 降内存（配合 MemoryUsageTargetLevel=Low）。
- 数据模型复用 controller.tabs（TabManager）与 store（历史/会话），与注入模式共享。
"""
from pathlib import Path

from pwbrowser import store

CHROME_H = 76


class TabViews:
    """标签索引 ↔ 子 WebView2 控件映射（纯逻辑，UI 无关，可测）。"""

    def __init__(self):
        self.items = {}

    def attach(self, i, control):
        self.items[i] = control

    def show_only(self, i):
        for k, c in self.items.items():
            c.Visible = (k == i)

    def drop(self, i):
        return self.items.pop(i, None)

    def remap_after_close(self, closed_index):
        self.items = {k - 1 if k > closed_index else k: c for k, c in self.items.items()}

    def others(self, i):
        return [c for k, c in self.items.items() if k != i]


def _mk_button(text, on_click, size=(32, 28)):
    from System.Windows.Forms import Button

    b = Button()
    b.Text = text
    b.Size = size
    b.FlatStyle = 0  # Flat
    if on_click:
        b.Click += on_click
    return b


def _mk_tab_button(title, on_click, on_close, width=180):
    from System.Windows.Forms import Button

    b = Button()
    b.Text = (title or "新标签页")[:24]
    b.Width = width
    b.Height = 26
    b.FlatStyle = 0
    b.TextAlign = 64  # MiddleLeft
    if on_click:
        b.Click += on_click
    if on_close:
        b.MouseUp += on_close
    return b


def _core(view):
    try:
        return view.CoreWebView2
    except Exception:
        return None


def _navigate_view(view, url):
    core = _core(view)
    if core is not None and url:
        core.Navigate(url)


def record_nav(ctl, url, title=""):
    """原生模式导航历史/会话记录（与注入模式 on_nav 同口径：起始页/隐私/重复跳过）。"""
    tab = ctl.tabs.active()
    if tab and url and ctl.start_url and url != ctl.start_url \
            and not ctl.data["settings"].get("private") and url != getattr(ctl, "_last_hist_url", None):
        store.record_history(ctl.data, url, title or tab.title or "")
        ctl._last_hist_url = url
    if tab:
        tab.url = url
        tab.title = title or tab.title
    ctl._persist()


def build(window, ctl, ui_invoke):
    """在窗体顶部构建原生 chrome，并为每个标签创建子 WebView2；返回 chrome 句柄 dict。

    pywebview 主 WebView2 被隐藏（chrome 与内容不再依赖 js_api 注入模型）。
    """
    import webview.platforms.edgechromium as ec
    from System.Drawing import Size
    from System.Windows.Forms import (AnchorStyles, DockStyle, FlowDirection,
                                      Panel, TextBox)

    form = window.native
    main_view = window.native.browser.webview
    state = {"tabs": TabViews(), "buttons": [], "addr": None, "panel": None,
             "host": None, "main_view": main_view, "ready": False}

    def ui_build():
        panel = Panel()
        panel.Dock = DockStyle.Top
        panel.Height = CHROME_H

        strip = Panel()
        strip.Dock = DockStyle.Top
        strip.Height = 34

        bar = Panel()
        bar.Dock = DockStyle.Top
        bar.Height = 40

        host = Panel()
        host.Dock = DockStyle.Fill

        def go(sender=None, args=None):
            url = _resolve(ctl, state["addr"].Text)
            open_url(window, ctl, state, url)

        def back(sender=None, args=None):
            core = _core(_active_view(state, ctl))
            if core is not None and core.CanGoBack:
                core.GoBack()

        def fwd(sender=None, args=None):
            core = _core(_active_view(state, ctl))
            if core is not None and core.CanGoForward:
                core.GoForward()

        def reload(sender=None, args=None):
            core = _core(_active_view(state, ctl))
            if core is not None:
                core.Reload()

        def home(sender=None, args=None):
            open_url(window, ctl, state, _resolve(ctl, ctl.data["settings"]["home"]))

        def new_tab(sender=None, args=None):
            add_tab(window, ctl, state, _resolve(ctl, ctl.data["settings"]["home"]))

        bar.Controls.Add(_mk_button("←", back))
        bar.Controls.Add(_mk_button("→", fwd))
        bar.Controls.Add(_mk_button("⟳", reload))
        bar.Controls.Add(_mk_button("⌂", home))
        addr = TextBox()
        addr.Width = max(320, form.Width - 260)
        addr.Anchor = AnchorStyles.Left | AnchorStyles.Right
        addr.KeyDown += lambda s, e: go() if e.KeyCode == 13 else None  # Enter
        bar.Controls.Add(addr)
        bar.Controls.Add(_mk_button("➤", go, (40, 28)))
        state["addr"] = addr

        strip.Controls.Add(_mk_button("＋", new_tab, (30, 26)))
        state["strip"] = strip

        panel.Controls.Add(bar)
        panel.Controls.Add(strip)
        form.Controls.Add(host)
        form.Controls.Add(panel)
        state["panel"] = panel
        state["host"] = host

        # 隐藏 pywebview 主 WebView2（chrome 与内容均不依赖 js_api 注入）
        try:
            main_view.Visible = False
        except Exception:
            pass
        state["ready"] = True

    ui_invoke(window, ui_build)
    return state


def _resolve(ctl, raw):
    from pwbrowser.url import ENGINES, DEFAULT_ENGINE, normalize_url

    return normalize_url((raw or "").strip(), ENGINES.get(ctl.data["settings"]["engine"], ENGINES[DEFAULT_ENGINE])) or ctl.start_url


def _active_view(state, ctl):
    return state["tabs"].items.get(ctl.tabs.index)


def _mk_tab_view(window, ctl, state, url):
    import webview.platforms.edgechromium as ec

    view = ec.WebView2()
    props = ec.CoreWebView2CreationProperties()
    props.UserDataFolder = str(Path(ctl.data_path).parent / "EBWebView_tabs")
    view.CreationProperties = props
    view.Dock = __import__("System.Windows.Forms", fromlist=["DockStyle"]).DockStyle.Fill
    state["host"].Controls.Add(view)

    def on_ready(sender, args):
        try:
            if args.IsSuccess:
                sender.CoreWebView2.DocumentTitleChanged += lambda s, a: _sync_title(state, ctl, sender)
                _navigate_view(sender, url)
        except Exception:
            pass

    view.CoreWebView2InitializationCompleted += on_ready
    view.EnsureCoreWebView2Async(None)
    return view


def _sync_title(state, ctl, core_view):
    try:
        title = str(core_view.DocumentTitle or "")
        tab = ctl.tabs.active()
        if tab is not None:
            tab.title = title
            record_nav(ctl, tab.url, title)
    except Exception:
        pass


def add_tab(window, ctl, state, url):
    """真正新建标签：tabs.add + 创建子 WebView + 激活 + 刷新标签条。"""
    ctl.tabs.add(url)
    view = _mk_tab_view(window, ctl, state, url)
    state["tabs"].attach(ctl.tabs.index, view)
    state["tabs"].show_only(ctl.tabs.index)
    ctl._persist()
    refresh_tab_buttons(window, ctl, state)


def open_url(window, ctl, state, url):
    """在当前标签打开 URL（当前无内容 WebView 则建）；记录历史/会话。"""
    tab = ctl.tabs.active()
    if tab is None:
        tab = ctl.tabs.add(url)
    view = _active_view(state, ctl)
    if view is None:
        view = _mk_tab_view(window, ctl, state, url)
        state["tabs"].attach(ctl.tabs.index, view)
    state["tabs"].show_only(ctl.tabs.index)
    _navigate_view(view, url)
    record_nav(ctl, url, tab.title or "")
    refresh_tab_buttons(window, ctl, state)


def activate(window, ctl, state, i):
    """切换标签 = 子 WebView 可见性切换（零导航）；背景标签挂起降内存。"""
    if not (0 <= i < len(ctl.tabs.tabs)):
        return
    ctl.tabs.activate(i)
    if _active_view(state, ctl) is None:
        view = _mk_tab_view(window, ctl, state, ctl.tabs.active().url)
        state["tabs"].attach(i, view)
    state["tabs"].show_only(i)
    try:
        state["addr"].Text = ctl.tabs.active().url or ""
    except Exception:
        pass
    ctl._persist()
    refresh_tab_buttons(window, ctl, state)
    try:
        for c in state["tabs"].others(i):
            core = _core(c)
            if core is not None:
                core.TrySuspendAsync()
    except Exception:
        pass


def close_tab(window, ctl, state, i):
    """关闭标签：销毁其子 WebView，右侧索引前移；无标签则开新标签。"""
    ctl.tabs.close(i)
    view = state["tabs"].drop(i)
    state["tabs"].remap_after_close(i)
    if view is not None:
        try:
            state["host"].Controls.Remove(view)
            view.Dispose()
        except Exception:
            pass
    if not ctl.tabs.tabs:
        open_url(window, ctl, state, _resolve(ctl, ctl.data["settings"]["home"]))
    else:
        activate(window, ctl, state, min(ctl.tabs.index, len(ctl.tabs.tabs) - 1))
    ctl._persist()
    refresh_tab_buttons(window, ctl, state)


def refresh_tab_buttons(window, ctl, state):
    """按 TabManager 重建标签条按钮（原生控件，无注入）。"""
    if not state.get("ready"):
        return
    strip = state["strip"]
    plus = None
    for c in list(strip.Controls):
        if getattr(c, "Text", "") == "＋":
            plus = c
        strip.Controls.Remove(c)
    active = ctl.tabs.index
    for i, t in enumerate(ctl.tabs.tabs):
        def activate_i(s=None, a=None, idx=i):
            activate(window, ctl, state, idx)

        def close_i(s, e, idx=i):
            from System.Windows.Forms import MouseButtons

            if e.Button == MouseButtons.Middle:
                close_tab(window, ctl, state, idx)

        b = _mk_tab_button(t.title or t.url, activate_i, close_i)
        if i == active:
            b.BackColor = __import__("System.Drawing", fromlist=["Color"]).Color.FromArgb(15, 108, 189)
            b.ForeColor = __import__("System.Drawing", fromlist=["Color"]).Color.White
        strip.Controls.Add(b)
    if plus is not None:
        strip.Controls.Add(plus)
