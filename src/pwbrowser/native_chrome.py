"""原生 chrome（WinForms）：标签条/地址栏为原生控件，内容为每标签独立子 WebView2。

对标 rust-chrome（wry build_as_child 每标签一 WebView）：
- chrome 不注入任何页面脚本；切换标签 = 子 WebView 可见性切换（零导航、零闪烁）。
- 背景标签可 TrySuspendAsync 降内存（配合 MemoryUsageTargetLevel=Low）。
- 数据模型复用 controller.tabs（TabManager）与 store（历史/会话），与注入模式共享。
"""
from pathlib import Path

from pwbrowser import store

CHROME_H = 76

PANEL_KINDS = ("bookmarks", "history", "downloads", "extensions")
_PANEL_TITLES = {"bookmarks": "书签", "history": "历史记录",
                 "downloads": "下载", "extensions": "扩展"}


def _clean(x):
    return x if isinstance(x, dict) else {}


def panel_rows(ctl, kind, query=""):
    """面板数据源（纯逻辑）：返回 (标题, [(主文本, 副文本, 载荷), ...])。

    载荷语义：书签/历史=URL，下载=文件路径，扩展=目录名。query 非空时按主文本过滤。
    """
    if kind not in PANEL_KINDS:
        return "", []
    q = (query or "").strip().lower()
    if kind == "bookmarks":
        items = [(b.get("title") or b.get("url") or "", b.get("url") or "", b.get("url") or "")
                 for b in map(_clean, ctl.get_bookmarks())]
    elif kind == "history":
        items = [(h.get("title") or h.get("url") or "", h.get("url") or "", h.get("url") or "")
                 for h in ctl.get_history(200)]
    elif kind == "downloads":
        items = [(Path(d.get("path") or d.get("url") or "?").name,
                  f'{d.get("state", "")} {d.get("size_text", "")}'.strip(),
                  d.get("path") or "")
                 for d in ctl.get_downloads()]
    else:
        items = [(e.get("name") or e.get("id") or "",
                  f'v{e.get("version", "?")}{" · 已停用" if not e.get("enabled") else ""}',
                  e.get("id") or "")
                 for e in ctl.get_extensions()]
    if q:
        items = [r for r in items if q in r[0].lower()]
    return _PANEL_TITLES[kind], items


def build_fav_bar(window, ctl, state):
    """收藏栏（Edge 对齐）：书签按钮横排，点击当前标签打开。"""
    from System.Drawing import DockStyle, Size
    from System.Windows.Forms import (Button, FlowDirection, Panel)

    bar = Panel()
    bar.Dock = DockStyle.Top
    bar.Height = 30
    bar.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(6, 0, 6, 0)

    def render(s=None, a=None):
        for c in list(bar.Controls):
            bar.Controls.Remove(c)
        title, rows = favorites_bar_rows(ctl)
        for main, _, payload in rows:
            def make_go(u=payload):
                def go(sender=None, args=None):
                    open_url(window, ctl, state, u)
                return go
            b = _mk_button(main, make_go(), (140, 26))
            bar.Controls.Add(b)
        bar.Width = form.Width

    def on_resize(s, a=None):
        bar.Width = form.Width

    form.Resize += on_resize
    render()
    state["fav_bar_render"] = render
    return bar


def favorites_bar_rows(ctl) -> tuple[str, list[tuple[str, str, str]]]:
    """收藏栏数据源：返回 (标题, [(书签标题, URL, 载荷)])，只显示已启用有效的书签。"""
    items = [(b.get("title") or b.get("url") or "", b.get("url") or "", b.get("url") or "")
             for b in map(_clean, ctl.get_bookmarks())]
    # 只保留有效 URL 的书签，过滤掉非 dict 坏条目
    items = [r for r in items if r[1] and r[1].startswith("https://")]
    return "收藏栏", items


def find_bar_matches(ctl, query: str) -> tuple[str, list[tuple[str, str]]]:
    """搜索查找栏结果（仅逻辑）：返回 (标题, [(标题, URL)])。

    按书签标题和 URL 模糊匹配（不区分大小写），从 history 与 bookmarks 双源聚合。
    """
    items = []
    # 从 bookmarks 匹配
    for b in map(_clean, ctl.get_bookmarks()):
        title = b.get("title") or b.get("url") or ""
        url = b.get("url") or ""
        if query.lower() in title.lower() or query.lower() in url.lower():
            items.append((title, url))
    # 从 history 匹配（去重）
    seen = {u for _, u in items}
    for h in ctl.get_history(50):
        title = h.get("title") or h.get("url") or ""
        url = h.get("url") or ""
        if query.lower() in title.lower() or query.lower() in url.lower():
            if url not in seen:
                items.append((title, url))
                seen.add(url)
    title = "查找"
    # 按标题匹配优先排序
    items.sort(key=lambda r: (query.lower() not in r[0].lower(), 0))
    return title, items[:10]


def context_menu_items(ctl) -> list[dict]:
    """右键菜单项定义（仅逻辑，返回 [{"label": ..., "handler": <闭包名>}]）。"""
    base_actions = [
        {"label": "后退", "handler": "back"},
        {"label": "前进", "handler": "forward"},
        {"label": "重新加载", "handler": "reload"},
        {"label": "首页", "handler": "home"},
        {"label": "复制页址", "handler": "copy_url"},
        {"label": "复制链接", "handler": "copy_link"},
        {"label": "在新标签页打开", "handler": "new_tab"},
        {"label": "关闭其他标签", "handler": "close_others"},
    ]
    return base_actions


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


def open_context_menu(window, ctl, state):
    """host 区域右键弹出上下文菜单（浮动 Panel），点击执行对应动作后关闭。"""
    from System.Drawing import Color, Point
    from System.Windows.Forms import (Cursor, DockStyle, FormBorderStyle,
                                      ListBox, Panel)

    def ui():
        form = window.native
        old = state.get("ctxmenu_win")
        if old is not None:
            try:
                form.Controls.Remove(old)
                old.Dispose()
            except Exception:
                pass
        state["ctxmenu_win"] = None
        items = context_menu_items(ctl)

        menu = Panel()
        menu.BorderStyle = FormBorderStyle.FixedSingle
        menu.BackColor = Color.White
        menu.Width = 200

        lb = ListBox()
        lb.BorderStyle = 0
        lb.Dock = DockStyle.Fill
        lb.HorizontalScrollbar = False
        lb.IntegralHeight = False

        def close(s=None, a=None):
            try:
                form.Controls.Remove(menu)
                menu.Dispose()
            except Exception:
                pass

        def on_pick(s, a):
            idx = lb.SelectedIndex
            if not (0 <= idx < len(items)):
                return
            action = items[idx]["handler"]
            close()
            try:
                if action == "back":
                    ctl.go_back()
                elif action == "forward":
                    ctl.go_forward()
                elif action == "reload":
                    ctl.reload()
                elif action == "home":
                    ctl.home()
                elif action in ("copy_url", "copy_link"):
                    _copy_to_clipboard(state["addr"].Text or "")
                elif action == "new_tab":
                    ctl.new_tab(state["addr"].Text or ctl.data["settings"]["home"])
                elif action == "close_others":
                    keep = ctl.tabs.index
                    for i in range(len(ctl.tabs.tabs) - 1, -1, -1):
                        if i != keep:
                            close_tab(window, ctl, state, i)
            except Exception:
                pass

        lb.SelectedIndexChanged += on_pick
        for it in items:
            lb.Items.Add(it["label"])
        menu.Controls.Add(lb)
        pt = form.PointToClient(Cursor.Position)
        menu.Location = Point(min(pt.X, form.ClientSize.Width - menu.Width),
                              min(pt.Y, form.ClientSize.Height - menu.Height))
        form.Controls.Add(menu)
        menu.BringToFront()
        state["ctxmenu_win"] = menu

        def on_click_out(s, e):
            if state.get("ctxmenu_win") is not None:
                close()
                form.MouseClick -= on_click_out

        form.MouseClick += on_click_out

    ui_invoke(window, ui)


def _copy_to_clipboard(text):
    import ctypes

    try:
        ctypes.windll.user32.OpenClipboard(None)
        ctypes.windll.user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b""
        buf = ctypes.create_unicode_buffer(text)
        h = ctypes.windll.user32.GlobalAlloc(0x0002, ctypes.sizeof(buf))
        if not h:
            raise OSError("alloc failed")
        ctypes.windll.user32.SetClipboardData(13, h)
        ctypes.windll.user32.CloseClipboard()
    except Exception:
        pass


def open_panel(window, ctl, state, kind):
    """右上角弹出 kind 面板（列表 + 关闭）；已开同一面板则关闭（toggle）。

    点击行：书签/历史 → 当前标签打开 URL；下载 → 在文件夹中显示；扩展 → 无跳转。
    """
    if kind not in PANEL_KINDS:
        return
    from System.Drawing import Color, Point, Size
    from System.Windows.Forms import (Button, DockStyle, FormBorderStyle,
                                      Label, ListBox, Panel)

    def ui():
        form = window.native
        old = state.get("panel_win")
        if old is not None:
            state["panel_win"] = None
            try:
                form.Controls.Remove(old)
                old.Dispose()
            except Exception:
                pass
            if state.get("panel_kind") == kind:
                state["panel_kind"] = None
                return
        state["panel_kind"] = kind
        title, rows = panel_rows(ctl, kind)

        panel = Panel()
        panel.BorderStyle = FormBorderStyle.FixedSingle
        panel.BackColor = Color.White
        panel.Size = Size(360, 440)

        def close(s=None, a=None):
            state["panel_win"] = None
            state["panel_kind"] = None
            try:
                form.Controls.Remove(panel)
                panel.Dispose()
            except Exception:
                pass

        head = Label()
        head.Text = title
        head.AutoSize = False
        head.Size = Size(280, 28)
        head.TextAlign = 16  # MiddleLeft
        head.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(8, 6, 0, 0)
        panel.Controls.Add(head)
        panel.Controls.Add(_mk_button("✕", close, (36, 26)))
        panel.Controls[1].Left = 316

        lb = ListBox()
        lb.BorderStyle = 0
        lb.Dock = DockStyle.Fill
        lb.HorizontalScrollbar = False

        def on_pick(s, a):
            idx = lb.SelectedIndex
            if not (0 <= idx < len(rows)):
                return
            payload = rows[idx][2]
            lb.SelectedIndex = -1
            if kind in ("bookmarks", "history") and payload:
                close()
                open_url(window, ctl, state, payload)
            elif kind == "downloads" and payload:
                try:
                    ctl.open_in_folder(payload)
                except Exception:
                    pass

        lb.SelectedIndexChanged += on_pick
        for main, sub, _ in rows:
            lb.Items.Add(f"{main}   {sub}" if sub and sub != main else main)
        body = Panel()
        body.Dock = DockStyle.Fill
        body.Padding = __import__("System.Windows.Forms", fromlist=["Padding"]).Padding(6, 32, 6, 6)
        body.Controls.Add(lb)
        panel.Controls.Add(body)
        body.BringToFront()

        def on_resize(s, a):
            panel.Location = Point(max(0, form.ClientSize.Width - 372), max(0, CHROME_H))

        form.Resize += on_resize
        on_resize(None, None)
        form.Controls.Add(panel)
        panel.BringToFront()
        state["panel_win"] = panel

    ui_invoke(window, ui)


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
             "host": None, "main_view": main_view, "ready": False,
             "panel_win": None, "panel_kind": None}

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
        for icon, kind in (("✩", "bookmarks"), ("⏱", "history"),
                           ("⬇", "downloads"), ("⧉", "extensions")):
            def open_k(s=None, a=None, k=kind):
                open_panel(window, ctl, state, k)

            bar.Controls.Add(_mk_button(icon, open_k, (34, 28)))
        state["addr"] = addr

        strip.Controls.Add(_mk_button("＋", new_tab, (30, 26)))
        state["strip"] = strip

        panel.Controls.Add(bar)
        fav_bar = build_fav_bar(window, ctl, state)
        panel.Controls.Add(fav_bar)
        panel.Controls.Add(strip)
        form.Controls.Add(host)
        form.Controls.Add(panel)
        state["panel"] = panel
        state["host"] = host
        state["fav_bar"] = fav_bar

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
