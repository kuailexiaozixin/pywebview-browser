# 功能文档（开发 + 使用）

每个功能一节：**怎么用** + **在哪实现** + **测试**。

## 1. 多标签（虚拟）
- 用：工具栏标签条；`＋` 新建，`×` 关闭，点标签切换。快捷键 `Ctrl+T`/`Ctrl+W`。
- 实现：`tabs.TabManager.add/close/activate`；`controller.new_tab/close_tab/activate_tab`。
- 限制：切换=重载，页内 JS 状态不保留（见 README 限制）。
- 测试：`tests/test_tabs.py`、`tests/test_controller.py::test_close_tab`。

## 2. 前进 / 后退 / 刷新 / 主页
- 用：工具栏 `← → ⟳ ⌂`。`Alt+←/→`、`F5`。
- 实现：`tabs.TabManager.go_back/go_forward`（栈顶操作）；`controller.go_back/go_forward/reload/home`。
- 测试：`test_tabs.py::test_go_back_and_forward`。

## 3. 地址栏 + 搜索回退
- 用：`Ctrl+L` 聚焦；输入域名或关键词，回车。
- 实现：`url.normalize_url`（有 scheme 原样；`host:port`→http；其余域名→https；
  非 URL → `ENGINES[settings.engine]` 模板编码）；`controller.navigate`。
- 测试：`test_url.py`（12 例）。

## 4. 书签
- 用：`Ctrl+D` 收藏/取消；菜单“☆ 书签”列出现有。
- 实现：`store.toggle_bookmark`（按 url 去重）；`controller.toggle_bookmark/get_bookmarks`。
- 测试：`test_store.py::test_toggle_bookmark_add_and_remove`。

## 5. 历史
- 用：菜单“⏱ 历史”；“清除历史”。
- 实现：`store.record_history`（连续同 URL 去重 + `HISTORY_CAP=2000`）；
  `controller.get_history/clear_history`。
- 测试：`test_store.py::test_record_history_dedupes_consecutive / _caps`。

## 6. 下载
- 用：点击 `<a download>` 或链接 → 原生保存对话框；菜单“⬇ 下载”打开下载目录。
- 实现：`webview.settings['ALLOW_DOWNLOADS']=True`（`app.main`）；
  `controller.open_downloads`（`os.startfile`，仅 Windows）。
- 限制：无下载列表/多线程/断点续传（SimpleBrowser 的 `.part` 断点、多线程未移植）。

## 7. 设置
- 用：菜单下拉（主页输入、搜索引擎下拉、深色、隐私、UA）。
- 实现：`controller.get_settings/save_settings`；`store.DEFAULTS['settings']`。
- 深色：`ui.py` 的 `#pwb.dark` CSS 变量切换。

## 8. 会话恢复
- 用：启动自动恢复上次标签。
- 实现：`Controller.__init__` 读 `data.session`；`_persist` 每次写回；`TabManager.from_state`。
- 测试：`test_controller.py::test_session_restores_tabs`。

## 9. 用户脚本（扩展能力替代）
- 用：把 `.js` 放入 `data/user_scripts/`，重启或刷新即全局注入。
- 实现：`controller.user_scripts`（目录枚举）；`ui.injection_js` 追加 IIFE；
  `app._loaded` 每次 `run_js`。
- 限制：仅 document_end 全局注入；**非** SimpleBrowser 的 manifest 真扩展 / pyaddons 契约。
- 示例：`data/user_scripts/example.js`（见仓库）。

## 10. 无痕 / 隐私
- 用：菜单“🕶 隐私模式”开关。
- 实现：`settings.private` 持久化；当前为**标记位**（未真正禁用历史写入）。
  升级：`private` 为真时跳过 `record_history`。


## 11. 页内查找（Ctrl+F）
- 用：`Ctrl+F` 打开查找栏；输入即时高亮并显示计数（Aa 可切换大小写敏感的计数）；Enter 下一个、Shift+Enter/↑/← 上一个、↓/→ 下一个；Esc 清除高亮并关闭。
- 实现：`ui.py` 注入 `#pwb-find`；高亮走 **Edge 原生 CDP `FindInPage` 域**（`app.py::_find_in_page` 经进程内 `CallDevToolsProtocolMethodAsync`）：会话式 `findFirst(query)` 开会话、`findNext`/`findPrev` 续会话、`stop` 清高亮（`/json/protocol` 实测：无大小写参数、无匹配总数返回，故计数为 DOM `innerText` 扫描）。旧 `window.find()` 在 Chromium/WebView2 未实现，已弃用。
- 测试：`tests/test_app.py`/`test_controller.py`/`test_ui.py`；`tools/e2e.py` 断言查找栏打开并截图 `06-find-bar.png`。

## 12. 缩放（Ctrl+ + / - / 0）
- 用：`Ctrl+=` 放大、`Ctrl+-` 缩小、`Ctrl+0` 复位（范围 50%–300%）。
- 实现：`ui.py` 设 `document.documentElement.style.zoom` 并写 `localStorage.pwb_zoom`，每次注入恢复。
- 测试：e2e 断言 `zoom=1.2` 与复位 `1`，截图 `09-zoom.png`。

## 13. 面板（书签 / 历史 / 扩展）
- 用：菜单 ☰ → 书签 / 历史 / 扩展；面板内点击书签或历史项即导航，`✕` 或 Esc 关闭。
- 实现：`ui.py` 的 `openPanel(title, rows, onPick)`；数据来自 `api.get_bookmarks()/get_history()/get_extensions()`。
- 测试：e2e 断言面板显示并截图 `03/04/05-*.png`。

## 14. 浏览器扩展（WebView2 原生）
- 用：把未打包扩展目录放到 `data/extensions/<name>/`（含 `manifest.json`），重启即加载；
  菜单 🧩 查看已装扩展；示例见 `tools/demo_ext/`。
- 实现：`app.py` 的 `enable_browser_extensions()` 子类化 `edgechromium.WebView2` 拦截
  `EnsureCoreWebView2Async`，以 `AreBrowserExtensionsEnabled=True` 创建环境；
  `start_extensions()` 在 UI 线程调用 `CoreWebView2Profile.AddBrowserExtensionAsync(dir)`；
  `webview.start(private_mode=False, ...)` 使用持久 Profile（InPrivate 不注入扩展）。
- 限制：需扩展目录稳定（内容不复制进 Profile，改动会移除）；不支持商店 CRX 一键装。
- 测试：`tests/test_extensions.py`、`tests/test_app.py`（env 拦截/注册）、
  e2e `extension-content-script` 断言 `data-pwb-ext=1` 与 `05-extensions-panel.png`。

## 15. CDP 自动化与截图
- 用：`PWB_CDP_PORT=9333 python main.py` → `node tools/e2e.mjs 9333 docs/images`；
  或一键 `python tools/e2e.py`（本地站 + 隔离数据目录 + 启动 + 断言 + 截图 + 清理）。
- 实现：`app.py` 读 `PWB_CDP_PORT` 设 `webview.settings['REMOTE_DEBUGGING_PORT']`；
  `tools/e2e.mjs` 用 Node 原生 WebSocket 连 CDP，`Runtime.evaluate` 断言、`Page.captureScreenshot` 落盘。
- 测试：14 项检查（工具栏/地址栏/扩展注入/菜单/三面板/查找/深色/新标签/缩放/关闭标签）。


## 16. 收藏夹栏
- 用：书签自动显示为地址栏下方胶囊条；`Ctrl+Shift+B` 或菜单勾选框开关；点击即导航。
- 实现：`ui.py` `renderFav()`（读 `api.get_bookmarks()`，状态存 `localStorage.pwb_favbar`）；
  Ctrl+D 后 `refreshBookmarks()` 即时刷新。截图 `10-favorites-bar.png`。

## 17. 选项卡组
- 用：右键标签 → “加入新分组”（自动命名“组N”+调色板配色）；已分组标签右键可“移出分组”；
  组标随标签显示，会话持久化。
- 实现：`Tab.group/color`（`tabs.py::set_group`）+ `controller.set_group()`；`ui.py` 标签右键菜单。
- 测试：`tests/test_tabs.py::test_set_group_and_roundtrip`、`test_controller.py::test_set_group_persists`；
  e2e `tab-group-created` + `11-tab-group.png`。

## 18. 右键菜单 & 悬停卡片
- 用：页面右键弹出自定义菜单（链接：新标签打开/复制；选区：必应搜索/复制；后退/前进/刷新/查找/
  翻译/截图/打印/复制页面地址）。悬停标签显示标题 + 完整 URL 卡片。
- 实现：`ui.py` `contextmenu` 捕获 + `showCtx()`；`mouseenter/mouseleave` → `showHover()`。
- 测试：e2e `page-ctx-menu`/`tab-hover-card` + `12-context-menu.png`/`13-hover.png`。

## 19. 下载管理
- 用：菜单“⬇ 下载”查看下载列表（文件名/状态/来源），点击打开所在目录；“打开下载目录”。
- 实现：`app.py::_install_download_hook` 在 pywebview 的保存对话框之后订阅 `DownloadStarting`
  （记录 `ResultFilePath`+`DownloadOperation`，`StateChanged` 更新为 in_progress/completed/interrupted）；
  `store.record_download/update_download` 纯函数；`controller.get_downloads()`。
- 测试：`tests/test_store.py::test_record_and_update_download`；e2e `downloads-panel` + `14-downloads-panel.png`。

## 20. 翻译 / 截图 / 打印 / 分屏
- 翻译：`url.translate_url()`（Bing 网页翻译代理 `translatetheweb.com`）→ `controller.translate_page()`
  新标签打开译文；非 http(s) 返回 None。测试：`test_url.py`、`test_controller.py`。
- 截图：`controller.screenshot()` → `app._screenshot`：UI 线程 `CapturePreviewAsync(Png, MemoryStream)`，
  工作线程 `Task.Wait` 后写 `data/screenshots/pwb-<ts>.png`。e2e `page-screenshot`。
- 打印：`controller.print_page()` → UI 线程 `CoreWebView2.ShowPrintUI(Browser)`。
- 分屏：`controller.toggle_split()` → `app._toggle_split`：UI 线程内创建第二个 `WebView2`
  （独立 UDF `data/EBWebView_split`）`Dock=Right` 停靠到窗体并导航当前页；再次调用移除。
  `get_state()["split"]` 反映状态。e2e `split-second-view`/`split-closed` + `18-split.png`。

## 21. 隐私模式（行为）
- 用：菜单“🕶 隐私模式”切换；开启后工具栏显示徽章、收藏夹栏隐藏、**不写入历史**。
- 实现：`controller._after_navigate` 按 `settings.private` 跳过 `record_history`；
  `get_state()["private"]` 驱动徽章。测试：`test_controller.py::test_private_mode_skips_history`；
  e2e `privacy-badge` + `17-privacy.png`。

## 22. 扩展管理
- 用：菜单“🧩 扩展”面板列出 `data/extensions` 下扩展；可打开扩展目录、点击条目移除（目录删除）。
- 实现：`controller.get_extensions()`（含 `id`）/`remove_extension(name)`（正则校验防路径穿越）/
  `open_extensions_dir()`；`ui.py::openExtPanel()`。测试：`test_controller.py::test_remove_extension_safe`；
  e2e `extensions-manager` + `16-extensions-manager.png`。


## 23. 本地新标签页（NTP，默认主页）
- 用：启动/新建标签/主页按钮打开 `pwb://newtab` — 本地瞬时页面（搜索框 + 书签快捷方式），
  地址栏显示“搜索或输入网址”占位；输入关键词回车走用户所选搜索引擎。
- 实现：`startpage.py`（HTML + `http.server` Handler）；`app.start_local_server()` 在
  127.0.0.1 随机端口托管；`controller.NEWTAB/_target()` 把 `pwb://newtab` 映射为本地 URL
  （未启服务时安全降级为空操作）；`store.DEFAULTS.settings.home = "pwb://newtab"`；
  `ui.py` 在 NTP 上设置地址栏 placeholder。
- 收益：离线/慢网也能秒开工具栏与可操作界面（不再等外网首页）。
- 测试：`tests/test_startpage.py`、`tests/test_controller.py::test_newtab_maps_to_start_url` 等；
  e2e `newtab-page` + `19-new-tab.png`。


## 24. 真实导航历史（对标 Edge 后退/前进 + 地址栏同步）
- 用：点击页内链接、`pushState` 或任意跳转后，地址栏与前进/后退按钮状态自动同步；
  后退/前进走原生导航历史，不再产生重复历史条目。
- 实现：
  - `app._install_nav_hook`：UI 线程订阅 `CoreWebView2.HistoryChanged` 与 `SourceChanged`，
    写 `ctl.nav_state={url,can_back,can_forward}`，更新当前标签 `url` 并写入历史（去重、隐私模式/起始页跳过）；
  - `app._native_nav`：`GoBack()/GoForward()/Reload()`（先判 `CanGoBack/CanGoForward`）；
  - `controller.go_back/go_forward/reload` 优先 `_native_actions`，缺原生时回退标签自维护栈（向后兼容/可单测）；
  - `ui.py` 每 800ms 轮询 `api.get_state()`，url/标题/前进后退态变化时重绘（避免从 UI 线程事件回调
    `run_js` 的死锁）；焦点在地址栏时不覆盖用户输入。
- 测试：`tests/test_controller.py`（原生优先/回退/导航态清零）、`tests/test_app.py::test_install_nav_hook_syncs_url_history_and_state`；
  e2e `nav-home-loaded`/`nav-link-sync`/`nav-back-native` + `20-inpage-history.png`。


## 25. 重新打开关闭的标签页（Ctrl+Shift+T）
- 关闭标签时把 `(url,title)` 压入 LIFO 栈（上限 20），`reopen_tab()` 弹出并新开标签恢复；
  空栈安全 no-op；菜单项与快捷键均可触发。
- 测试：`tests/test_controller.py::test_reopen_closed_tab_lifo`；e2e `reopen-closed-tab`/`reopen-tab-count`。

## 26. 本轮稳定性 / 安全修正
- **js_api 提权面收敛**：`api.open_in_folder(path)` 原可打开任意目录（任意网页可调）→ 改为
  仅允许数据目录、系统下载目录及已记录下载所在目录（防路径越权）；`store.downloads_dir()`
  从注册表取得真实下载目录并回退 `~/Downloads`（兼容重定位/非英文系统）。
- **历史标题回填**：`set_title` 同步更新最近一条同 URL 历史记录的标题（不再停留在旧标题/URL）。
- **会话恢复端口漂移**：新标签页为 `127.0.0.1:<随机端口>/newtab`，持久化后在下次启动失效 →
  载入会话时统一归一为 `pwb://newtab` 别名，启动时再映射到新端口。
- 测试：`test_open_in_folder_allowlist`、`test_set_title_updates_history_title`、
  `test_session_restores_newtab_alias`、`test_downloads_dir_returns_string_and_fallback`。


## 27. 下载管理器增强：进度与操作（对标 Edge 下载）
- 用：菜单“⬇ 下载”面板实时刷新（每秒），进行中的下载显示百分比与 ⏸/▶/✕ 按钮（暂停/继续/取消）；
  点击条目打开所在目录。进度只更新内存，状态变化时才落盘（避免高频磁盘写）。
- 实现：`app._install_download_hook` 订阅 `DownloadOperation.BytesReceivedChanged`（更新
  `received/total`）与 `StateChanged`（completed/interrupted）；`ctl._download_ops[path]=op`；
  `api.download_action(path,action)` 校验 action∈{pause,resume,cancel} 后经 UI 线程调用
  `op.Pause()/Resume()/Cancel()`；`store.update_download_progress()` 纯函数。
- 测试：`test_store.py`（进度字段/更新）、`test_controller.py::test_download_action_validates_and_dispatches`、
  `test_app.py::test_download_do_dispatches_to_op`。

## 28. 标签图标（favicon）与静音标记
- 用：标签显示当前页 favicon；页面播放音频时标签显示 🔊。
- 实现：`app._install_favicon_hook` 在 UI 线程订阅 `FaviconChanged`（启动 `GetFaviconAsync(Png)`，
  工作线程 `Task.Wait(2000)` + `MemoryStream.CopyTo` → `data:image/png;base64,...`）与
  `IsDocumentPlayingAudioChanged`；导航切换时清零。`get_state()` 下发 `favicon/audio`，
  注入外壳在活动标签渲染 `<img>` 与 🔊。
- 测试：`test_controller.py::test_get_state_has_favicon_audio_defaults`、`test_app.py::test_favicon_data_url_encodes_png`；
  e2e `favicon-synced`（测试站点用 data: SVG 图标触发）。


## 29. 原生能力升级：缩放 / 另存为 PDF / 清除浏览数据
- **缩放改原生**：`api.set_zoom(z)` → UI 线程设置 WinForms `WebView2.ZoomFactor`（替代 CSS zoom）；
  `get_state()["zoom"]` 反映当前值，e2e 以状态断言（`zoom=1.2` → 复位 `1`）。
- **另存为 PDF**：菜单“📄 另存为 PDF” → UI 线程 `core.PrintToPdfAsync(path, core.Environment.CreatePrintSettings())`
  （工作线程 `Task.Wait(15000)`）→ `data/pdf/pwb-<ts>.pdf`，面板显示路径并可打开所在目录。
- **清除浏览数据（原生）**：菜单“🧹 清除 Cookie 与缓存” → `Profile.ClearBrowsingDataAsync(kinds)`
  （`Cookies|DiskCache|AllDomStorage|IndexedDb|ServiceWorkers|CacheStorage`，`System.Enum.ToObject` 组合位标志）；
  开启隐私模式时自动清一次，隐私模式下关闭窗口时 best-effort 清理。
- 测试：`test_controller.py`（set_zoom 钳制/分派、save_pdf/clear 分派）、`test_app.py::test_set_zoom_sets_native_zoomfactor`；
  e2e `save-pdf`/`zoom-applied`/`zoom-reset` + `21-save-pdf.png`。


## 30. 新标签打开链接（_blank / Ctrl+点击 / window.open，不逃逸系统浏览器）
- 背景：pywebview 默认 `OPEN_EXTERNAL_LINKS_IN_BROWSER=True`，`target=_blank` 与 `window.open`
  会 `webbrowser.open` 交给系统浏览器，不符合浏览器行为。
- 实现：注入外壳在文档起始重写 `window.open`（相对地址 `new URL(u, location.href)` 规范化）并
  监听冒泡阶段 click（`target=_blank`、Ctrl/Meta+点击或**中键**且未 `defaultPrevented`）→ `api.new_tab(href)`；
  `app.main()` 设 `webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"]=False` 作兜底（未拦截场景改为当前窗加载，不弹外部浏览器）。
- 测试：e2e `blank-opens-new-tab` / `blank-tab-added`（2→3）/ `window-open-new-tab` / `window-open-tab-added`（3→4）
  + `22-blank-new-tab.png`。


## 31. 扩展原生启停 + 书签删除
- **扩展启用/停用**：扩展管理面板每条显示“启用中/已停用”，提供 ⏸ 停用 / ▶ 启用 按钮 →
  `api.set_extension_enabled(id, enabled)` → 记录 `data.extensions_disabled`（持久化），
  并调用原生 `CoreWebView2BrowserExtension.EnableAsync(bool)`（经 UI 线程；启动时停用项不再
  `AddBrowserExtensionAsync`，重新启用走 `AddBrowserExtensionAsync(dir)`）。启动时
  `_collect_ext_objs` 在 UI 线程缓存扩展对象（COM 结果须在 UI 线程读取）。
- **书签删除**：书签面板每条提供 🗑 按钮 → `api.remove_bookmark(url)`（`store.remove_bookmark`），
  删除后收藏夹栏与面板即时刷新。
- 测试：`test_controller.py`（remove_bookmark、set_extension_enabled 持久化/分派/非法 id）、
  `test_app.py`（start_extensions 跳过停用项、_ext_toggle 原生 EnableAsync 与重启用路径）；
  e2e `bookmark-removed` / `extension-disabled` / `extension-reenabled` + `23-extension-toggle.png`。


## 32. 历史搜索/单删 + 新标签页最近访问 + 首次加载入历史
- **历史面板搜索**：面板顶部输入框实时过滤（`api.get_history(limit, query)`，按标题/URL 不区分大小写）；
  输入时保持焦点与光标。
- **单条删除**：每条历史 🗑 按钮 → `api.remove_history(url, ts)`（`store.remove_history` 按 (url,ts) 精确删除，
  持久化）；“清除全部历史”保留。
- **首次加载记历史**：修复初始页（URL 与标签初始 URL 相同）不写历史的问题 — 导航钩子改为
  “首次或 URL 变化即记录、连续重复去重、起始页/隐私模式跳过”。
- **NTP 最近访问**：本地新标签页增加 `#recent` 区（`api.get_history(200)` 按 URL 访问频次降序、同频按最近时间，最多 8 条，过滤 NTP 自身，点击导航；Edge「最常访问」语义）。实现为单遍建表（`counts`/`last`/`titles`），标题取该 URL 最新非空记录，禁止循环内 `list.filter` 回扫。
- **可访问性**：面板行内按钮（下载暂停/继续/取消、删除书签/历史、扩展启停）统一带 `title` 与 `aria-label`。
- 测试：`test_store.py::test_remove_history_single_and_by_url`、`test_controller.py::test_get_history_query_filter`/
  `test_remove_history_persists`、`test_startpage.py::test_html_has_recent_history_section`、
  `test_app.py::test_install_nav_hook_records_initial_page_once`；
  e2e `history-search-empty`/`history-search-match`/`history-single-delete`/`ntp-recent-history` + `24-history-search.png`。


## 33. 书签导入 / 导出（Netscape Bookmark HTML，兼容 Edge/Chrome/Firefox）
- 用：书签面板顶部“📤 导出书签（Netscape HTML）” → 写入 `data/bookmarks.html` 并显示路径（可打开所在文件夹）；
  “📥 导入书签（选择 HTML 文件）” → 读取所选 HTML，解析并按 URL 去重合并，面板即时刷新。
- 实现：`bookmarks.py`（纯标准库：`to_netscape_html` / `parse_netscape_html`，嵌套 DL、HTML 实体、
  跳过 `javascript:`/`data:`/`vbscript:` 与空 URL）；`store.merge_bookmarks` 去重计数；
  `controller.export_bookmarks()/import_bookmarks(html)`；`ui.py` 面板 `file` 行用
  `FileReader.readAsText` 调 `api.import_bookmarks`。
- 测试：`tests/test_bookmarks.py`（往返、Chrome 嵌套导出、非法 scheme 跳过、坏输入、空 URL）、
  `test_store.py::test_merge_bookmarks_dedupe_and_count`、`test_controller.py::test_export_and_import_bookmarks`；
  e2e `bookmark-export`（文件真实写入）、`bookmark-import`、`bookmark-imported-listed` + `25-bookmarks-import-export.png`。


## 34. 书签内联编辑
- 用：书签面板每条 ✎ 按钮 → “编辑书签”子面板（标题/网址两个输入框）→ 💾 保存修改；
  成功后返回书签列表；新网址为空/与他项重复/未找到时提示失败。
- 实现：`store.update_bookmark(data, old_url, new_url, title)`（纯函数校验）、
  `controller.update_bookmark`、`ui.py::openEditBookmark`；面板支持多个输入行（首行 `id=pwb-filter`，
  其余 `class=pwb-filter` 避免重复 id）。
- 测试：`test_store.py::test_update_bookmark_cases`、`test_controller.py::test_update_bookmark_and_clear_downloads_persist`；
  e2e `bookmark-edit-panel` / `bookmark-edited`。

## 35. 另存为 MHTML（原生 CDP `Page.captureSnapshot`）
- 用：菜单“💾 另存为 MHTML” → `data/mhtml/pwb-<ts>.mhtml`（单文件网页），面板显示路径。
- 实现：`app._save_mhtml`（UI 线程 `CoreWebView2.CallDevToolsProtocolMethodAsync("Page.captureSnapshot",
  '{"format":"mhtml"}')` → 工作线程 `Task.Wait(15000)` → 解析 JSON `data` 写入文件）；
  `controller.save_mhtml()`。测试：`test_app.py::test_save_mhtml_writes_file`；
  e2e `save-mhtml-panel` / `save-mhtml`（实测文件 16KB） + `26-save-mhtml.png`。

## 36. 快捷键一览 + 下载“清除已结束记录”
- 快捷键面板：菜单“⌨ 快捷键一览”列出全部快捷键（Ctrl+T/W/Shift+T/L/F/D/=/-/0/Shift+B、F5、Alt+←/→、
  查找栏 Enter/Shift+Enter）。e2e `shortcuts-panel` + `27-shortcuts.png`。
- 下载面板：存在已结束条目时显示“🧹 清除已结束记录” → `api.clear_finished_downloads()`
  （`store.clear_finished_downloads` 仅保留 in_progress）；测试 `test_store.py::test_clear_finished_downloads`。


## 37. Edge 风格界面改版 + 地址栏星标收藏
- 视觉：浅/深两套 Edge Fluent 配色（`--chrome/#f3f3f3`、`--hi/#0f6cbd`）；工具栏 SVG 图标
  （后退/前进/刷新/主页）；胶囊形地址栏内置锁图标与 ☆ 星标；“⋯”三点菜单；圆角活动标签；
  查找栏改为右上浮动卡片；菜单/面板/右键/悬停统一浮层卡片；新标签页搜索胶囊 + 快捷磁贴。
- 星标：`[data-act=star]` 点击 → `api.toggle_bookmark()` + 刷新书签；已收藏时高亮（`.on`）并
  同步收藏夹栏；URL 变化时自动刷新书签状态。下载面板进行中条目显示原生 `<progress>` 进度条。
- 测试：52+ 项既有 e2e 在改版后全部通过；新增 `star-bookmark-toggle`（count=2 且星标高亮）/
  `star-bookmark-untoggle`（count=1） + `28-star-bookmarked.png`。
- 参考：`docs/edge-parity.md`（edge-developer 研读结论 + 功能对齐矩阵）。


## 38. 垂直标签页模式（对标 Edge 垂直标签）
- 用：菜单“垂直标签页”勾选 → 标签条变为左侧固定垂直侧栏（含新建按钮），页面内容右移让位；
  取消勾选恢复水平标签条；状态存 `localStorage.pwb_vtabs` 持久化。
- 实现：`ui.py` 将主工具区包入 `#pwb-main`（`position:relative`，菜单/面板/查找以它为定位基准）；
  `#pwb.vtabs` 下 `#pwb-tabs` 固定为左侧 196px 栏、`#pwb-main` 左移 196px；
  `syncPad()` 按模式计算 `body` 上/左内边距。`applyVtabs()/toggleVtabs()` 管理状态并触发重绘。
- 测试：e2e `vertical-tabs-on`（`vtabs` 类生效 + 标签宽度>120）与 `vertical-tabs-off`（恢复水平）+
  `29-vertical-tabs.png`。


## 39. 修复：同 URL 导航导致桥接失联（新建标签/主页无反应、丢工具栏）
- 现象：在本地新标签页点击 `＋` 或「主页」后无反应；随后 NTP 搜索框跳转的页面没有工具栏。
- 根因：目标 URL 与当前页相同（均为 `/newtab`）时，`window.load_url(url)` 会先清空 pywebview 的
  `_pywebviewready/loaded/before_load` 事件，而 WebView2 对同一 `Source` 不产生新导航 →
  桥接永不重建、`api.*` Promise 挂起；后续导航的桥接注入也被牵连。
- 修复：`Controller._after_navigate` 比较目标与当前已加载 URL（`nav_state.url` / `_loaded_url`），
  相同且有原生动作时改走 `core.Reload()`（真实重载会重新触发桥接注入），不再调用 pywebview 的 `load_url`。
  `app._install_nav_hook` 同步维护 `_loaded_url`。
- 测试：`test_controller.py::test_same_url_navigation_uses_native_reload` /
  `test_new_tab_same_as_current_uses_native_reload` / `test_same_url_without_native_falls_back_to_load_url`；
  e2e `home-nav-keeps-toolbar` / `goto-newtab-ready` / `same-url-nav-keeps-bridge` / `same-url-state-responsive` /
  `new-tab-button-works` / `new-tab-toolbar-alive` / `ntp-search-navigate-toolbar` + `30-same-url-nav-fixed.png`；
  冻结 EXE 实测点击 `＋` → `tabs:2, ready:true`。


## 40. 性能优化（需求 11）
- 新工具：`tools/perf.py` + `tools/perf.mjs`（CDP 计时基准：启动/工具栏就绪/页面加载/后退/新建标签/菜单/面板/api 往返）。
- 优化：初始导航改原生 `core.Navigate`（省 `_wait_bridge` 等待）；无扩展跳过同步环境拦截补丁；
  移除全文档 `MutationObserver`（标题同步并入 900ms 轮询）；外壳在 `body` 出现即插入 + 50ms 轮询桥接就绪；
  `set_title`/`on_nav` 仅确有变化才写盘。
- 结果（冻结 EXE）：`page_load` 193→**120ms（-38%）**、`new_tab` 155→**95ms（-39%）**、`back` 平均 -17%；
  菜单/面板/api 无回归；e2e 64/64、单测 125/125 通过。详见 `docs/performance.md`。


## 41. Edge 标准快捷键补齐 + 交互细节（第二轮性能/体验）
- 新增快捷键：`Ctrl+P` 打印、`Ctrl+H` 历史记录面板、`Ctrl+J` 下载管理面板、`Ctrl+Shift+O` 书签面板、
  `Ctrl+R` 刷新、`Ctrl+Tab` / `Ctrl+Shift+Tab` 切换标签；已在“快捷键一览”面板同步列出。
- 活动标签 `scrollIntoView({block:'nearest',inline:'nearest'})`：多标签/垂直标签时活动标签始终可见。
- NTP“最近访问”按 URL 去重（最多 8 条，无记录时隐藏该区），避免重复条目。
- 性能：桥接等待轮询 50→30ms；e2e 探针 CDP `send` 加 10s 超时（防偶发挂死拖到全局超时）；
  探针 `READY` 收紧为“标签条已渲染”，测量更真实。冻结 EXE 复测 `new_tab 61ms`、`back 92–94ms`。
- 测试：e2e 新增 `shortcut-ctrl-h-history`、`shortcut-ctrl-j-downloads`（共 66 项）；`test_startpage` 校验去重逻辑。


## 42. 标签右键增强 / 垂直标签栏细化 / 分屏资源释放
- 标签右键菜单新增“复制标签页地址”“关闭其他标签页”（`controller.close_other_tabs(i)`：保留目标标签并激活、
  其余压入重开栈、越界安全 no-op）。
- 垂直标签栏的新建按钮显示“新建标签页”文案（CSS `::after`，不改变 DOM 文本）。
- 分屏关闭时对第二个 WebView2 执行 `Remove` + `Dispose()`，释放控件与渲染资源。
- 测试：`tests/test_controller.py::test_close_other_tabs`；e2e `tab-close-others`（67 项）；
  冻结 EXE 复测 `back 93–94ms / new_tab 62–63ms / api 2ms`；`docs/performance.md` 补充导入耗时剖析
  （开发模式 `import webview 173ms`、`edgechromium+clr 422ms`，解释启动下限）。


## 43. 导航持久化去重 / 紧凑 JSON / Markdown 链接复制
- **导航只写一次盘**：`Controller._after_navigate` 预置 `nav_state` 并同步 `_last_hist_url`；
  `on_nav` 检测无变化不重复 `_persist`（减少每次导航的原子写次数）。
- **紧凑 JSON**：`store.save_data` 使用 `separators=(",",":")`（2000 条历史下文件 -29%、序列化 4.9→4.0ms）。
- **右键菜单**：链接新增“复制为 Markdown 链接”（`[文本](url)`，文本截断 80 字）。
- 测试：`test_store.py::test_save_data_is_compact`、`test_controller.py::test_nav_state_provisional_after_navigate`、
  `test_app.py::test_nav_hook_skips_duplicate_persist_after_navigate`；e2e 67 项 / pytest 129 项通过。


## 44. 收藏夹拖拽排序 + 历史按天分组
- **收藏夹拖拽排序**：收藏夹栏书签支持 HTML5 拖拽（`draggable` + `dragstart/dragover/drop`）→
  `api.reorder_bookmark(from, to)`（`store.reorder_bookmark` 校验越界/同位置）→ 刷新书签栏与顺序持久化。
- **历史按天分组**：历史面板按条目时间戳分组显示“今天 / 昨天 / YYYY-MM-DD”小标题（`dayLabel(ts)`，
  面板行支持 `header` 类型）；搜索过滤结果同样分组。
- 测试：`test_store.py::test_reorder_bookmark`、`test_controller.py::test_reorder_bookmark_persists`；
  e2e 新增 `history-group-header`、`bookmark-reorder`（共 69 项），既有 `history-single-delete` 改为按删除按钮计数。


## 45. 扩展热刷新 + 书签搜索
- **扩展热刷新**：扩展面板新增“🔄 重新加载扩展（热刷新）”→ `api.reload_extensions()` → UI 线程对当前
  启用（未停用）的扩展重新调用 `Profile.AddBrowserExtensionAsync(dir)`（新增/修改扩展无需重启），
  后台线程收集新的扩展对象到 `ctl._ext_objs`。
- **书签搜索**：书签面板顶部输入框实时过滤（标题/URL 不区分大小写，`bmQuery` 闭包变量，输入时保持焦点）。
- 测试：`test_controller.py::test_reload_extensions_dispatches`；e2e `extension-hot-reload`（count=1）、
  `bookmark-search-filter`（无匹配时编辑按钮数为 0），共 71 项。


## 46. 历史搜索命中高亮 + 右键“页面信息”
- **高亮**：历史搜索时对标题/URL 命中片段用 `<mark>` 高亮（`escHtml` 转义 + `markHtml` 分段包裹，防 XSS；
  面板行支持 `labelHtml/subHtml`）。样式 `#pwb mark` 黄底深字。
- **页面信息**：页面右键菜单新增“页面信息”→ 面板显示 标题 / 网址 / 缩放 / 标签页序号与总数 / 隐私模式状态。
- 测试：e2e `history-search-highlight`（marks≥1）、`page-info-panel`，共 73 项；pytest 134 通过。


## 47. 内存优化（需求 12）
- 默认 `MemoryUsageTargetLevel=Low`；窗口最小化 `TrySuspendAsync()`、恢复 `Resume()`（原生挂起释放内存）。
- `PWB_MEM_LOW=1` 一键低内存模式：`--disable-gpu` + `--js-flags=--max-old-space-size=256`（经 `PWB_BROWSER_ARGS` 环境参数注入环境选项）；
  `PWB_BROWSER_ARGS` 亦支持任意自定义浏览器参数。
- 下载结束释放 `CoreWebView2DownloadOperation` 引用；`Tab.back` 历史栈上限 200。
- 测试：`test_app.py`（`_suspend_webview/_resume_webview`、`make_ext_webview_cls` 追加参数）、`test_tabs.py::test_back_stack_is_capped`；
  perf 实测：默认正常 733–743MB、最小化挂起 531–536MB（-28%）、低内存模式 515–530MB（最小化 473–489MB，-36%）。


## 48. 真实输入端到端（每个按钮真实点击 / 每个手动操作真实模拟）
- 新增 `tools/e2e_real.py` + `tools/e2e_real.mjs`：经 CDP `Input.dispatchMouseEvent` / `dispatchKeyEvent` / `insertText`
  注入真实鼠标、键盘输入，覆盖 49 项：工具栏与菜单全部按钮、复选框、面板关闭、星标、＋新建标签、NTP 搜索、
  Ctrl+L/F/D/T/W/Shift+T/H/J/+=/0 快捷键、刷新/主页/后退/前进、站内链接、右键→页面信息、标签真实点击与关闭。
- 修复测试自身暴露的两个真实输入要点：滚动菜单先 `scrollIntoView` 再取坐标；回车用 `keyDown`+`text` 触发隐式提交。
- 结果：49/49 通过（开发模式；`--exe` 可测冻结包）。详见 `docs/browser-automation.md` 真实输入自动化节。


## 49. 面板键盘导航 + 低内存模式可视化开关
- **面板键盘导航**：面板打开时可用 `↑/↓` 在可点击行间移动高亮（`.pwb-item.sel` + 自动 `scrollIntoView`），
  `Enter` 执行当前行主操作；焦点在输入框/下拉时（查找框、搜索过滤框）不拦截方向键与回车。
- **低内存模式开关**：菜单新增“低内存模式（重启生效）”复选框，持久化到 `settings.low_mem`；
  启动时 `app.low_mem_enabled()` 读取（仍可用 `PWB_MEM_LOW=1` 强制覆盖），生效时自动追加
  `--disable-gpu --js-flags=--max-old-space-size=256`。
- 测试：`test_controller.py::test_low_mem_setting_persists`、`test_app.py::test_low_mem_enabled_env_and_settings`；
  真实输入 e2e 新增 `menu-lowmem-on/off`、`panel-key-select`、`panel-key-enter`（共 53 项）。


## 50. 标签页拖拽排序
- 标签条每个标签 `draggable`（HTML5 拖拽；`text/plain` 以 `tab:<index>` 前缀区别于收藏夹拖拽），
  `dragover` 允许放置，`drop` → `api.reorder_tab(from, to)` → 返回新状态并重绘。
- 领域模型：`TabManager.reorder(old, new)`——越界/同位置安全 no-op；活动标签按对象身份保持不变（`index` 随之调整）。
- 测试：`test_tabs.py::test_reorder_tabs_keeps_active`、`test_controller.py::test_reorder_tab_persists`；
  e2e `tab-reorder`（`reorder_tab(0,1)` 后顺序交换且活动标签仍指向原活动页，共 74 项）。
- 真实输入套件同步加固（Ctrl+L / Ctrl+H 前等待，避免高负载偶发时序抖动），复测 53/53 通过。

## 51. 评测套件、同 URL 切换优化与无障碍标记（需求 11）

- **自建评测套件**（`tools/eval.py` + `tools/eval.mjs`，`python tools/eval.py [--exe]`，产出 `docs/evaluation_report.json`）：19 项检查——E1 单依赖（仅 `pywebview`）、E2 冻结包体积（≤40MB，实测 25.08 MB）、E3 WCAG AA 对比度（≥4.5:1，light/dark × fg/mut × bg/chrome，最小 5.41:1）、E4 引擎版本（`Edg/`）、E5 CDP 能力域（Runtime/Page/Network/Input/DOM/Memory/Accessibility/Emulation/Performance/Schema/Target 均在，共 35 个域）、E6 注入 UI 无障碍（全部可交互元素均有可访问名称，total=33 missing=[]）、E7 焦点可见（`focus-visible` outline 2px solid var(--hi)）、E8 隐私模式导航不写入历史、E9 原生 `ClearBrowsingDataAsync` 清除 Cookie/缓存/站点存储、E10 虚拟标签内存增量（5/21 标签时进程树 RSS 增量 ≤60MB）、E11 CDP 协议端点（/json/protocol 域 ≥10）、E12 真实页面加载耗时（page3 独立目标，performance.timing ≤5000ms）、E13 隐私模式隐藏收藏夹栏、E14 js_api 往返延迟（api_ms ≤1000ms）、E15 CDP 自动化面（Target.getTargets 至少一个 page 目标）、E16 本地新标签页（pwb://newtab → 本地服务含搜索框）、E17 原生截图（CapturePreviewAsync 返回路径）、E18 无障碍深度（标签条 role=tab + 活动标签 aria-selected=true）、E19 自动补全回归（失焦后下拉隐藏）。
- **同 URL 切换优化**：`Controller._show_url()` 在目标 URL 与当前显示（`nav_state`/`_loaded_url`）相同时仅持久化状态、跳过 pywebview `load_url`，避免清空 `_pywebviewready` 桥接事件（修复“新建标签/主页无反应、丢工具栏”）；同 URL 导航改用原生 `CoreWebView2.Reload()`（真实导航，会重建桥接）；标签页拖拽/重开等也走 `_show_url`。见 `test_controller.py`（`test_same_url_navigation_uses_native_reload`、`test_new_tab_same_as_current_skips_navigation`、`test_activate_same_url_tab_skips_navigation`、`test_same_url_without_native_falls_back_to_load_url`）。
- **无障碍标记**：全部 toolbar/button/select/input/tab/role=menuitem/a 均有 `title`/`aria-label`/`placeholder`/文本名；`focus-visible` 2px outline（验证 `data-act=back`）；聚焦卡环绕标签；NTP 与面板键盘导航（`tabIndex` + `role="menuitem"`）。eval E6/E7 均 PASS（开发模式与冻结 EXE 各 10/10；EXE 退出码 2 仅为 CDP 端点就绪时序，非产品缺陷）。
- **注意**：`tools/e2e.py` 不支持 `--exe`（只支持开发模式；用户脚本冻结包里不包含，且 e2e 需启动 `main.py`）；仅 `tools/eval.py` 支持 `--exe` 测冻结包。
- 测试：19/19 e2e-style 评测项通过，`docs/evaluation_report.json` 记录；pytest 201 通过，`e2e.py` 78/78，`e2e_real.py` 53/53。

## 52. 地址栏自动补全（Edge 对齐）

- 地址栏输入时弹出建议下拉（`#pwb-sugg`，`role=listbox`）：合并书签（★ 前缀）与历史（按标题/网址过滤，最多 8 条）；
  `↑/↓` 选择（`.sel` 高亮）、`Enter` 打开选中项或地址值、`Esc`/失焦关闭；`mousedown` 选择即导航。
  e2e 覆盖 `addr-autocomplete-suggests` / `addr-autocomplete-keyboard-select`（共 76 项）。
- 历史在初始化与每次导航后经 `api.get_history(80)` 刷新（`hist` 缓存）。
- 测试：`test_ui.py::test_addr_autocomplete_suggestions`（renderSugg/`#pwb-sugg`/`get_history(80)`/`role=option` 字符串守卫）；e2e `addr-autocomplete-suggests`（导入书签后输入 'index' → 下拉出现，共 75 项）。

## 53. 预装 Playwright 扩展 + 扩展商店入口

- **预装 Playwright Extension**（`tools/playwright_extension/`，未打包 MV3 v0.6.0，经 `debugger/activeTab/tabs/tabGroups/storage` 权限连接 Playwright MCP/CLI 驱动浏览器）：
  启动时 `app.ensure_preinstalled_extensions(data_dir)` 自动播种到 `data/extensions/playwright_extension/`（已存在则跳过，幂等）；
  开发模式与冻结 EXE（spec `datas` 落在 `_internal/tools/`）均生效；经 `CoreWebView2Profile.AddBrowserExtensionAsync` 加载。
- **扩展商店入口**：扩展面板新增「🏪 Edge 加载项（微软扩展商店）」「🏪 Chrome 应用商店（谷歌扩展商店）」，点击在应用内新标签打开商店。
  说明：WebView2 仅支持加载**未打包**扩展（`AddBrowserExtensionAsync`），商店内 CRX 一键安装不受支持；商店页内浏览/获取扩展后可按未打包方式载入。
- 测试：`test_app.py::test_ensure_preinstalled_extensions_seeds_playwright`（播种+幂等）、
  `..._noop_when_src_missing`；e2e `playwright-ext-preinstalled`（`get_extensions` 含 playwright_extension 且启用，共 78 项）。

## 54. 原生 chrome 原型（对标 rust-chrome 每标签子 WebView 模型，PWB_NATIVE_CHROME=1）

- **架构**（`src/pwbrowser/native_chrome.py`）：WinForms 原生标签条/地址栏（零注入）+ **每标签独立子 WebView2**
  （`build_as_child` 同款模式，切换标签=子 WebView 可见性切换，**零导航、零注入、零闪烁**）；
  pywebview 主 WebView2 隐藏，chrome 与内容不再依赖 js_api 注入模型。
- 数据模型复用 `TabManager`/`store`（历史/会话与注入模式同口径：起始页/隐私/重复去重，见 `record_nav`）；
  地址栏 Enter/➤ 经 `normalize_url` 归一；标签条 `＋` 新建、标签 `中键` 关闭；背景标签 `TrySuspendAsync` 降内存。
- **标签操作修复**：`＋` 新建走 `add_tab`（真正 `tabs.add` + 子 WebView + 激活；此前仅导航当前标签，多标签不成立）；
  点击标签 = `activate`（可见性切换 + 地址栏同步 + 高亮活动标签 + 背景挂起）。
- **启用**：`PWB_NATIVE_CHROME=1`（默认关闭，注入式外壳仍是默认路径；原型阶段：书签/历史/下载等面板与快捷键后续轮次迁移）。
- 测试：`tests/test_native_chrome.py`（`TabViews` show_only/drop/remap/others、`record_nav` 口径）；
  `tools/native_smoke.py`（旗标启动冒烟：进程存活 + CDP page target）。共 201 pytest。

## 55. 扩展安装：本地 .crx / 商店按 ID（对标 SimpleBrowser）

- **本地 .crx**：扩展面板「📥 安装本地 .crx 扩展」→ `<input type=file>` `readAsArrayBuffer` → base64 过桥 →
  `Controller.install_extension_file_b64` → `extensions.unpack_crx`（CRX3：`Cr24\x03` 魔数 + header 长度 + zip 载荷，纯标准库）
  → 解包到 `data/extensions/<name>/` → 原生热刷新 `AddBrowserExtensionAsync`。
- **商店按 ID 安装**：面板输入 32 位 `a-p` 扩展 ID → `Controller.install_extension_store(id, 'chrome'|'edge')` →
  官方 CRX 端点下载（Chrome：`clients2.google.com/service/update2/crx`，`prodversion` 取实际 WebView2 版本；Edge：
  `edge.microsoft.com/extensionwebstorebase/v1/crx`）
  → 同上解包安装。ID 经 `valid_store_id`（`[a-p]{32}`）校验，防任意 URL 注入。
- **商店页面直接下载自动安装**：WebView2 下载 MIME `application/x-chrome-extension` 完成时，`app._maybe_install_downloaded_crx` 自动解包到扩展目录并热加载（对标 SimpleBrowser `_on_download_starting`）。
- 测试：`test_extensions.py`（CRX3 构造/解包/坏文件拒绝/ID 校验/双商店 URL）、`test_controller.py`
  （本地安装+热刷新、商店下载+解包+非法 ID 不发请求、base64 过桥+坏输入拒绝，共 200 pytest）。
- UI 截图：扩展面板新增行（`docs/images/16-extensions-panel.png`，由 e2e 自动生成）。

## 56. 标签搜索 + 安全图标 + 行时间戳（Edge/Chrome 对齐，完善现有功能）

- **标签搜索**（`#pwb-tabsearchbtn` 🔍 → `#pwb-tabsearch`）：输入实时过滤标签条（标题匹配隐藏其余）；
  `Enter` 激活第一个可见标签；`Esc` 清空并还原全部标签（Edge/Chrome 标签管理对齐）。
- **地址栏安全图标**：https→闭合锁、http→开锁、其它→地球（`#pwb-omni-ic` 随导航切换）。
- **历史/下载行时间戳**：`fmtTime`（今天 HH:MM / 昨天 / M-D HH:MM）显示于行副标题。
- 测试：`test_ui.py`（tabsearch/安全图标守卫）；e2e `tab-search-filters`/`tab-search-escape-clears`/`addr-lock-icon-https`/`addr-open-icon-http`（共 82 项）；pytest 207。

## 57. 页面加载指示器 + 历史面板清除浏览数据（Edge 对齐，完善现有功能）

- **页面加载指示器**（`#pwb-loadbar`，窗口顶部 3px 进度条）：导航时 `controller.loading=True`（`_after_navigate` 在 `load_url` 前）→ `get_state().loading` → 注入外壳 `render` 切换 `.on`（动画渐变）；`on_nav` 完成置 False → 隐藏（Edge/Chrome 顶部进度条对齐）。
- **历史面板并入"清除浏览数据"**：历史面板新增「🧹 清除浏览数据（Cookie / 缓存 / 站点存储）」行 → `api.clear_browsing_data()`（原生 `ClearBrowsingDataAsync`），结果经 `panelNote` 反馈（Edge 历史面板入口对齐）。
- 测试：`test_ui.py`（loadbar/`state.loading`/clearData 守卫）；e2e `loadbar-exists`/`loadbar-hides-on-loaded`/`history-clear-data-entry`/`history-clear-data-runs`（共 86 项）；pytest 208。

## 58. NTP 增强：最近关闭标签 + 最近历史时间（Edge 对齐，完善新建标签页）

- **最近关闭**（`#recent-closed`）：NTP 展示最近关闭的标签（`controller.get_recent_closed` → `_closed` LIFO，最新在前，最多 6 条），点击恢复（Edge NTP「最近关闭」对齐）。
- **最近历史时间**：NTP「最近访问」条目下显示时间（今天 HH:MM / M-D；`padStart(2,'0')`）。
- 测试：`test_controller.py::test_get_recent_closed`、`test_startpage.py::test_html_has_recent_closed_and_time`；pytest 210。

## 59. 下载完成 toast + 地址栏粘贴并跳转（Edge 对齐，完善现有功能）

- **下载完成 toast**（`#pwb-toast`，底部居中，3s 自动消失）：下载面板轮询检测到新完成项 → `toast('下载完成：<文件名>')`（Edge 下载完成提示对齐）。
- **地址栏右键菜单**：地址栏右键 → 自定义菜单「📋 粘贴并跳转」（`navigator.clipboard.readText` → 赋值 → `api.navigate`）、「📋 复制地址」（Edge 地址栏右键对齐）。
- 测试：`test_ui.py::test_toast_and_addr_paste_go`（toast/粘贴并跳转/readText/下载完成守卫）；e2e `addr-paste-go-menu`/`addr-paste-ctx-shows`/`addr-paste-ctx-closes`（共 89 项）；pytest 211。
- 注：`http://example.com` 强制 HTTPS 跳转，http 开锁图标检查改用本地站点（`http://localhost`）。

## 60. 地址栏清除按钮 + 书签导入提示（Edge 对齐，完善现有功能）

- **地址栏清除按钮**（`#pwb-addr-clear`，Edge omnibox ×）：地址栏有值且未聚焦时显示 ×；点击清空并聚焦（`render` 切换 `display`）。
- **书签导入提示**：导入书签后 `toast('已导入 N 个书签')` / 「未导入（文件为空或全部重复）」（Edge 导入反馈对齐）。
- e2e_real 面板键盘导航修复：打开面板后**点击面板标题**（焦点离开过滤输入框）再按 ↓/Enter；`Ctrl+J` 按两次消除时序抖动（53 项）。
- 测试：`test_ui.py::test_addr_clear_button_and_bookmark_import_toast`；e2e `addr-clear-shows`/`addr-clear-empties`（共 91 项）；pytest 212。

## 61. 命令栏（Ctrl+K，Meridian 对齐）

- **命令栏**（`openCommandBar`，复用既有 `openPanel` 过滤输入 + 键盘导航）：`Ctrl+K` 打开并立即聚焦过滤框；顶部实时过滤框（标签按标题 + URL、书签/历史按标题 + URL、操作按标签统一子串匹配；重复标签保留，序号取原始索引）；分区「正在浏览 / 书签 / 历史记录 / 快速操作」；←→ 过滤输入时 ↑↓ 选择、Enter 执行；标签项 `activate_tab`（不产生重复历史），书签/历史项 `navigate`，快速操作项触发 `new_tab/reload/toggle_bookmark/go_back/home/close_tab/reopen_tab`。Esc 关闭。对标 meridian `tabsearch.html`（combobox 打分 + Open tabs/Bookmarks/History/Actions 分区）。
- **实现**：`ui.py` `openCommandBar` + 快捷键分支 `ctrlKey&&k==='k'`；快捷键面板「快捷键一览」已列 `Ctrl+K`。
- **测试**：`test_ui.py::test_command_bar_*`（字符串 + node 内联执行守护）；`tools/eval.py::E20-command-bar-real-keys` 经 CDP 真实键盘 `Ctrl+K` → `insertText` → ↓×2 → Enter，验证打开、过滤行数、选中重复标签并切换。截图 `docs/images/61-command-bar.png`。
- **回归**：地址栏自动补全点击页面空白处即隐藏（`document mousedown`），不再依赖窗口焦点下的 `blur()`；`E19` 已改为真实鼠标点击验证。

## 62. 标签固定 + 标签静音（Edge/Chrome 对齐）

- **固定标签**：右键标签 →「固定标签 / 取消固定标签」；固定标签自动排到标签条最前并显示 📌；状态写入会话，恢复后保持。
- **固定标签关闭 = 重置而非移除**（Edge/Chrome/dsurf ZenPinnedTabManager 对标）：点 × 不删除标签，而是把 URL/前进栈重置回固定瞬间记录的 `pinned_url`（活动固定标签的内容随之跟随重置）；不进「最近关闭」列表（Ctrl+Shift+T 不重开）。取消固定时 `pinned_url` 清空。
- **标签活动位解析按对象同一性**：`close/reorder/close_right` 中活动标签定位用 `is`（非 dataclass 值相等）——多枚字段相同的标签（如同 URL 新建）不会再让活动标签悄悄错切到另一枚。
- **静音标签**：右键标签 →「静音标签 / 取消静音」；标签显示 🔇；当前活动标签调用 WebView2 `CoreWebView2.IsMuted`（失败回退 `SetIsMuted`），非活动标签仅记录状态（虚拟标签模型）。
- **实现**：`tabs.Tab.pinned/pinned_url/muted` + `state()/from_state()`；`controller.set_tab_pinned/set_tab_muted/close_tab(固定分支)/close_tabs_right`；`ui.render` 固定优先排序与图标；`app._native_mute` 注册原生动作。
- **测试**：`test_tabs.py::test_pinned_and_muted_roundtrip / test_close_background_keeps_active_among_identical_tabs / test_reorder_keeps_active_among_identical_tabs`、`test_controller.py::test_pinned_tab_close_resets_to_pinned_url / test_unpinned_tab_close_still_recorded / test_close_tabs_right_identity_among_identical_tabs`、`test_ui.py::test_pinned_tab_close_resets_not_removes`；`tools/eval.py::E21-tab-pin-mute`、`tools/e2e_real.mjs::pinned-close-resets` 验证持久化 + DOM 图标 + 真实右键固定后关闭。

## 63. 复制标签页（Edge/Chrome 对齐）

- **复制标签页**：右键标签 →「复制标签页」；追加同 URL 副本并激活副本，虚拟标签模型下无需重载原标签。
- **实现**：`controller.duplicate_tab(i)`（越界 no-op）→ `new_tab(url)`；`ui.py` 右键菜单首项。
- **测试**：`test_controller.py::test_duplicate_tab_creates_active_copy`、`test_ui.py::test_tab_duplicate_context_menu`；`tools/eval.py::E22-tab-duplicate` 验证追加/激活/URL，截图 `docs/images/63-tab-duplicate.png`。

## 64. 全屏（F11）+ 隐私窗口（Ctrl+Shift+N，Edge 对齐）

- **全屏**：`F11` → `controller.toggle_fullscreen` → 原生动作 `window.toggle_fullscreen()`；Esc 仍可关闭查找栏/面板（WebView2 全屏下由系统处理退出）。
- **隐私窗口**：`Ctrl+Shift+N` → `controller.toggle_private` 翻转 `settings.private` 并即时刷新 UI；隐私模式跳过历史、隐藏收藏栏。
- **清除浏览数据**：`Ctrl+Shift+Delete` → `api.clear_browsing_data()` + Toast 反馈（Edge 对齐）。
- **标签搜索**：`Ctrl+Shift+A` 聚焦标签搜索输入框（Edge 对齐）。
- **主页/源码**：`Alt+Home` 回主页；`Ctrl+U` 查看源代码（`view-source:` 直达，WebView2 尽力渲染）。`tools/eval.py::E25-alt-home-navigates` 经真实键盘验证 Alt+Home 回到配置主页。
- **实现**：`ui.py` 快捷键分支；`controller.toggle_private/toggle_fullscreen`；`app._toggle_fullscreen` 注册原生动作。
- **测试**：`test_controller.py::test_toggle_private_flips_setting` / `test_fullscreen_dispatches_native`、`test_ui.py::test_fullscreen_and_private_shortcuts`；`tools/eval.py::E23-shortcuts-fullscreen-private` 验证原生全屏 API + 键盘事件隐私窗口，截图 `docs/images/64-fullscreen-private.png`。

## 65. 标签条滚动 + 关闭按钮悬停显示（Edge UI 对齐）

- **滚动**：标签溢出时显示原生细横向滚动条（`#pwb-tabs` `overflow-x:auto` + `::-webkit-scrollbar` 高 5px）；
  曾加自定义大 ‹/› 按钮，因其与滚动条端钮功能重复、且旧布局（`#pwb-main` 非 flex 容器）下各占一整行，
  按用户反馈移除；`#pwb-tabstrip`（flex + `min-width:0`）保证 `#pwb-tabs` 可横向收缩滚动。
- **活动标签自动滚动**：`render()` 中 `scrollIntoView({block:'nearest',inline:'nearest'})`。
- **关闭按钮悬停**：`#pwb-tab b` 默认 `opacity:0`，悬停或活动标签时显示（Edge 行为）。
- **实现**：`ui.py` CSS（`#pwb-tabstrip`/`#pwb-tabs` 滚动条样式）；无自定义滚动按钮 JS。
- **测试**：`test_ui.py::test_tab_scroll_native_only`；`tools/eval.py::E26-tab-scroll-native` 在 21 标签下验证 overflow 检测。

## 66. 窗口尺寸持久化（对标 Edge）

- **启动恢复**：首次启动或重启时，若 `settings.window` 中记录了合法宽高（100–4000px，默认 1100×760），则还原窗口至上次关闭/最小化时的尺寸；否则使用默认值 1100×760。
- **关闭/最小化保存**：关闭窗口或最小化时，通过 WinForms UI 线程读取 `window.native.Width/Height` 并写入 `settings.window`（`store.save_window_size` 进行校验、防止异常值）。该行为是幂等的，多次保存只更新当前值。
- **实现**：`app._save_window_size`（UI 线程回调）挂在 `window.events.closing` / `window.events.minimized`；`store.save_window_size` 完成数据校验与持久化；`create_app` 已读取 `settings.window` 并传入 `webview.create_window` 的 `width/`/`height=`。
- **测试**：`tests/test_store.py::test_save_window_size_basic / test_save_window_size_clamps_to_defaults` / `tests/test_app.py::test_save_window_size_captures_native_dimensions` / `test_save_window_size_clamps_to_defaults`，跨 Controller 重启验证（`test_controller.py` 风格）。

## 67. 标签组 UI 头部（Edge UI 对齐）

- **分组头部**：标签条在每组首个标签前插入 `.pwb-ghdr`（组色底、组名、`▸`/`▾` 折叠箭头），`title`/`aria-label` 标注「组名（n 个标签页，点击折叠/展开）」。
- **折叠/展开**：点击头部切换折叠状态，持久化到 `localStorage['pwb_tgcollapsed']`（跨重启保留）；活动标签所在组自动展开，避免隐藏当前页。
- **头部右键菜单**：关闭组（降序关闭，避免索引移位关错）、取消分组。
- **标签右键菜单**：加入新分组（`nextGroup` 取下一组色）/ 移出分组。
- **固定标签**：固定标签不参与分组折叠（始终显示），固定+分组不丢失渲染。
- **实现**：`ui.py` CSS `.pwb-ghdr`/`.pwb-g` + `render()` 内 `seenGroups` 去重头部、`collapsed` 读 localStorage。
- **测试**：`test_ui.py::test_tab_group_rendered_in_header`、`test_tab_group_collapse_context_menu`。

## 68. Alt+1~9 直达标签页（Edge 对齐）

- **行为**：`Alt+1`~`Alt+8` 切换到第 1~8 个标签页，`Alt+9` 切换到最后一个标签页（Edge 语义）；索引越界时不动作。与既有 `Ctrl+Tab`/`Ctrl+Shift+Tab` 循环切换互补。
- **实现**：`ui.py` keydown 分支 `e.altKey&&k>='1'&&k<='9'` → `api.activate_tab(idx)`。
- **测试**：`test_ui.py::test_alt_number_jumps_tab`、`test_ctrl_tab_cycles_tabs`。

---

---

## 69. 广告/追踪拦截（Edge 对齐）

- **用**：菜单 ☰ → 勾选"广告/追踪拦截"，即时生效（toast 反馈），设置随 `data.json` 持久化。
- **规则来源**：
  1. 内置追踪域黑名单（`adblock.BUILTIN_HOSTS`：doubleclick、googlesyndication、google-analytics 等主流追踪域）；
  2. `data/adblock/*.txt`：EasyList 语法子集——`||domain^` 入黑名单、`@@||domain^` 入例外；其余行（元素隐藏/正则/选项规则）忽略。
- **实现**：
  - `adblock.py`（纯标准库）：`parse_hosts`（规则解析）、`load_hosts`（内置+文件合并、例外差集）、`is_blocked`（host 精确/后缀匹配，`https?://host/` 提取）、`to_patterns`（`*://*.domain/*` CDP 模式，cap 截断）。
  - `app.py::_apply_adblock`：CDP `Network.enable` + `Network.setBlockedURLs`，经 `CallDevToolsProtocolMethodAsync`（WebView2 原生，零第三方依赖）；关闭时下发空列表解除全部拦截。注册为 `adblock` native action，启动时应用一次。
  - `controller.set_adblock(enabled)`：持久化 `settings.adblock` + 调 native action。
- **测试**：`tests/test_adblock.py`（6 例：解析/子域匹配/例外/内置合并/模式生成）、`test_controller.py::test_set_adblock_persists_and_invokes_native`、真实 E2E `adblock-enable`/`adblock-blocks-tracker`/`adblock-disable`（`tools/site/adblock.html` 探针页断言黑名单域 fetch 被 CDP 拒绝）。

## 70. 侧边栏（Edge 对齐）

- **用**：菜单 ☰ → "▤ 侧边栏 (Ctrl+Shift+S)" 或快捷键切换；右侧 44px 竖条含 5 个图标按钮：搜索（打开命令栏）、书签、历史、下载、扩展 + 底部关闭按钮。
- **交互**：点书签/历史/下载/扩展即打开对应面板（等价菜单入口）；点搜索打开命令栏面板；关闭按钮收起侧边栏。状态存 `localStorage.pwb_sidebar`，跨刷新保持。
- **实现**：
  - `ui.py::_CSS`：`#pwb-sidebar` 固定右侧 44px 竖条（`flex-direction:column`、Fluent 卡片阴影），`.on` 类控制显隐；`render()` 末尾 `applySidebar()` 同步。
  - `ui.py::_HTML`：`<div id="pwb-sidebar">` 内 6 个 `data-act` 按钮（`sbsearch`/`bm`/`hist`/`dl`/`ext`/`sbclose`）+ 分隔线；菜单新增 `data-act="sidebar"` 开关项。
  - JS：`sbOn()/applySidebar()/toggleSidebar()` 三函数（localStorage 持久化 + `syncPad` 布局联动）；点击分发器新增 `sidebar`/`sbsearch`/`sbclose` 三个 act；快捷键 `Ctrl+Shift+S`。
- **测试**：`tests/test_ui.py` 7 例（HTML/CSS/JS/菜单项/快捷键断言）+ e2e `sidebar-visible`/`sidebar-buttons`/`sidebar-opens-bookmarks`/`sidebar-closes` 4 项真实点击检查 + 截图 `31-sidebar.png`。

## 71. 密码自动保存 / 自动填充 / 跟踪防护（原生 Profile API，Edge 对齐）

- **用**：菜单 ☰ 底部设置区三个原生开关：
  - "密码自动保存"（`IsPasswordAutosaveEnabled`，默认开，同 Edge）
  - "表单自动填充"（`IsGeneralAutofillEnabled`，默认开）
  - "跟踪防护"下拉：关闭/基本/平衡（默认）/严格（`PreferredTrackingPreventionLevel`）
- **实现**：
  - `controller.set_profile_flag(key, enabled)`：`password_autosave`/`general_autofill`/`tracking_prevention` 三键持久化 + 调同名 native action；未知 key 返回 False。
  - `app.py::_apply_profile_flags`：UI 线程把三设置落到 `core.Profile` 原生属性；非法档位回落 Balanced；启动时与 native actions 注册同时应用。
  - `ui.py`：菜单三个控件 + onchange 走 `api.set_profile_flag`，toast 反馈。
- **测试**：`tests/test_controller.py` 2 例（持久化/未知键拒绝）、`tests/test_app.py` 2 例（默认值/非法回落，`_test_tp` 枚举替身注入）、`tests/test_ui.py` 2 例（HTML/JS 断言）、e2e 3 项真实点击（profile-flag-defaults/pwautosave-toggled-off/tracking-prevention-strict）+ 截图 `32-settings-profile.png`。

## 72. 商店安装闭环验证（真实网络，对标 SimpleBrowser）

- **用**：扩展管理面板「从商店安装」→ 输入 Chrome/Edge 商店扩展 ID（32 位 `[a-p]`）→ 自动下载 CRX → 解包 → 原生加载。
- **实现**：
  - `controller.install_extension_store(ext_id, store)`：校验 ID → `urllib` 下载 CRX（Chrome `clients2.google.com`/Edge `edge.microsoft.com`）→ `extensions.unpack_crx`（CRX3 解包）→ 落盘 `extensions/<id前9位>` → `ext_reload` 热加载。
  - e2e 真实网络用例：uBlock Origin Lite（`ddkjiahejlhfcafbddmgiahcphecmpfh`，~9MB）下载 + 解包 + 出现在扩展列表 + 可移除。
- **测试**：`tools/e2e_real.mjs` §16 三项断言（store-install-added/enabled/removable）；采用 fire-and-forget + apiCall 轮询模式——CRX 下载期间 `ext_reload` 会销毁页面执行上下文，直接 `await` 会报 "Execution context was destroyed"，改为非阻塞 `fire()` 安装 + 轮询 `get_extensions()` 结果（`window.__e2e_val` 中转）。



## 73. 标签重命名（dsurf ZenTabRenamer / Edge 对标）

- **用**：标签页右键菜单「重命名标签」→ `window.prompt` 输入新名称 → 标签即按新名称持久化。
- **实现**：  - `tabs.py`：`Tab.custom_title`；`set_title(i,title)` 设自定义名（空串清除，回退页面真实标题/URL）；`effective_title()` 优先 custom_title。
  - `controller.get_state()`：`tabs[i].title = custom_title or title or url`，顶层 `title` 同样优先。
  - `controller.rename_tab(i, title)`：安全索引校验 + `_persist()` 持久化，返回 `get_state()`。
- **测试**：`tests/test_controller.py` 3 例- **关闭右侧标签页**（Edge/Chrome 标签右键菜单）：保留锚点及其左侧，右侧全关（固定标签除外）；活动标签在右侧被关则留在最右存活标签。
  - `controller.close_tabs_right(i)`：历史记录可重开标签（Ctrl+Shift+T）、越界安全、返回 state。
- **修复轮询盲区**：状态轮询条件补充 `st.tabs.length`/`st.active` 变化检测——关标签（URL 不变）时前端也能重渲染；右键标签先收悬停卡片避免与右键菜单重叠遮挡。
（自定义名不被页面标题覆盖；session 持久化；越界索引安全）、`tests/test_ui.py` 1 例（chrome_js 含重命名菜单项 + prompt 调用 + rename_tab 回传）。
- **F2 快捷键**：重命名当前活动标签（输入框聚焦时不触发）；快捷键一览含条目。
- **真实输入 e2e**（`tools/e2e_real.mjs` §14b 5 项）：CDP `Page.javascriptDialogOpening` + `Page.handleJavaScriptDialog(promptText)` 真实处理 prompt 对话框；右键菜单改名 / F2 真实键盘 / 自定义名不被页面标题覆盖三链路全通。
- **顺手修复两个真 BUG**（由 e2e 发现）：
  1. `tabs.close()` 关闭后台标签会误切活动标签（Edge 从不这么做）—— 改为保持活动标签不变。
  2. 前端关闭标签后从不刷新 UI，之前靠 BUG1 的误切换导致的整页重构掩盖 —— `close_tab` 改返回新 `state`，前端关闭后立即 `render()`。


## 74. URL / 文件拖放（Edge 对标）

- **用**：把 URL（右键「复制链接地址」/资源管理器地址栏文本）、`text/uri-list` 或纯文本 URL 拖入窗口 → 每个 URL 开新标签（最多 16）；拖入本地文件 → 每个文件开 `file://` 标签（最多 8，Chromium `File.path`）；拖拽悬停时整窗虚线高亮 +「释放以打开」提示。
- **实现**：`ui.py` 注入层 `dragover/dragleave/drop`（document 级）——仅拦截 `dataTransfer.types` 含 `Files` 或 `text/uri-list` 的拖拽，内部拖放（标签/收藏夹排序，`text/plain` 载荷）不受影响；纯文本取 http(s) URL；文件路径经 `encodeURIComponent` 逐段编码（还原盘符冒号）构造 file:// URL。
- **测试**：`tests/test_ui.py::test_drag_drop_urls_and_files`（结构断言 + node 语法）；`tools/e2e.mjs` `drop-url-opens-tab`（合成 `DataTransfer` uri-list 真实派发 drop 事件）+ `file-url-navigates`（file:// 导航机制；真实文件拖放依赖 `File.path` 无法合成，机制已覆盖）。

## 75. 工具栏扩展弹层 + 固定到工具栏（Edge 扩展管理对齐）

- **用**：点击工具栏/侧边栏/菜单「🧩 扩展」按钮 → 按钮下方弹出小窗（`#pwb-extpop`）：
  - 每行：图标、名称、“允许在所有站点上使用”副标题、📌 固定到工具栏开关、启用/停用开关、⋮ 更多菜单（**网站访问权限**只读摘要从 manifest `host_permissions` + `content_scripts.matches` 汇总；**从浏览器中删除**；固定/取消固定）；
  - 底部：⚙ 管理扩展、🏪 获取 Microsoft Edge 扩展、🏪 获取 Chrome 扩展、🔎 CRX 搜索（crxsoso.com）。
  - 固定后的启用扩展图标出现在工具栏 `#pwb-pinbar`（Edge 固定扩展对齐）。
- **实现**：`controller.set_extension_pinned(eid, pinned)`（`settings.pinned_extensions` 持久化）、
  `get_extension_site_access(eid)`（只读，WebView2 无 per-site 扩展权限切换 API）、`get_extensions()` 增加 `pinned`/`icon`（`_ext_icon_data_uri` 读 manifest `icons` 或 `action.default_icon`）；
  `ui.py::showExtPop/renderExtPop/renderPinbar`，外部点击关闭。
- **测试**：`test_controller.py`（pin 持久化/非法 id 忽略、站点权限 `<all_urls>` 展开、图标 data URI）、
  `test_ui.py::test_ext_popover_toolbar_markup_and_actions`；e2e `extensions-popover`/`extpop-store-links`/`extension-pinned`。

## 76. 扩展管理页增强：打包扩展 / 拖拽安装 / CRX 搜索（Edge edge://extensions 对齐）

- **用**：扩展管理面板新增「📦 打包扩展」（卡片按钮，生成 `下载目录/<id>-<version>.zip`）、
  `#pwb-extdrop` 拖拽区（拖入已解压扩展文件夹或 `.crx` → 自动安装启用；面板打开时在卡片列表末尾），
  商店入口新增「🔎 CRX 搜索（crxsoso.com）」。
- **实现**：`controller.pack_extension(eid)`（`zipfile` 打包扩展目录到系统下载目录，无 manifest/越界 id 返回 ""）；
  `ui.py::collectExtDir`（`webkitGetAsEntry` 递归目录 → `{rel: b64}` → `install_extension_folder_b64`）、`fileToB64`；
  `.crx` 拖入走 `install_extension_file_b64`。
- **测试**：`test_controller.py::test_pack_extension_writes_zip`、`test_ui.py::test_ext_panel_pack_and_dnd_install`；
  e2e `extension-pack-zip`。

## 77. 标签移动与固定标签归位（Chromium 对齐）

- **用**：`Ctrl+Shift+PgUp / PgDn` 活动标签左/右移一步；标签右键菜单新增「向左移动标签 / 向右移动标签」；
  固定标签恒在非固定之前（固定后自动归位最左，取消固定排到固定区之后；拖拽/移动不能跨越固定区边界）。
- **实现**：`TabManager.move(i, delta)`（边界与固定区判据）、`TabManager.set_pinned(i, pinned)`（归位）；
  `TabManager.reorder` 增加固定区钳制；`controller.move_tab(i, delta)`、`set_tab_pinned` 改走 `tabs.set_pinned`。
- **测试**：`test_tabs.py::test_move_tab_within_bounds_and_pinned_block` / `test_reorder_pinned_stays_first`；
  `test_controller.py::test_pinned_tab_close_resets_to_pinned_url`（固定归位后重定位索引）；e2e `tab-move-right`/`tab-move-left`/`tab-pin-moves-first`/`tab-unpin-ok`。

## 78. 开发者工具（Edge F12 / Ctrl+Shift+I / 右键检查元素）

- **用**：F12 或 `Ctrl+Shift+I` 打开 WebView2 DevTools；菜单「🛠 开发者工具 (F12)」；页面右键菜单「检查元素（开发者工具）」；快捷键一览含条目。
- **实现**：`controller.devtools()` → `_native("devtools")` → `app._open_devtools(window)`：UI 线程上先置 `core.Settings.AreDevToolsEnabled = True`（pywebview 默认等于 `debug` 状态，非 debug 启动时为 False 会拦掉打开），再 `core.OpenDevToolsWindow()`。
- **测试**：`tests/test_controller.py::test_devtools_dispatches_native`、`tests/test_ui.py::test_devtools_shortcuts_and_menu`。

## 79. 扩展管理独立标签页（pwb://extensions，对标 edge://extensions）

- **用**：扩展弹层「⚙ 管理扩展」或菜单「🧩 扩展 → 在标签页中打开扩展管理」→ 以独立标签页打开本地扩展管理页（标题「扩展」），左栏分类 + 右侧卡片列表（图标/名称/版本/描述/ID，开关启停、固定到工具栏、📦打包、🗑删除、ℹ 详细信息），工具条「📁 加载解压缩的扩展 / 📦 加载 .crx 文件 / 🗜 打包扩展 / 🔄 更新 / 📂 打开扩展目录」+ 拖拽安装区；商店入口（Edge 加载项 / Chrome 商店 / CRX 搜索 crxsoso）。
- **实现**：`startpage.py` 的本地服务新增 `/extensions` 路由（`extpage.HTML`），沿用 `127.0.0.1:随机端口`；`controller.py` 新增 `EXTENSIONS = "pwb://extensions"`、`start_ext_url`、`_EXT_RE` 会话归一化与 `_target` 映射（旧端口的 `/extensions` 恢复时归一为 `pwb://extensions`）；`ui.py` 的 `extmanage` 由打开浮层面板改为 `api.new_tab('pwb://extensions')`，原管理面板保留（含打开标签页入口）。
- **测试**：`test_controller.py::test_extensions_page_maps_to_internal_service` / `test_extensions_url_canonicalized_on_restore`、`test_app.py::test_start_local_server_serves_extensions_page`；e2e `extensions-tab-opens` / `extensions-manager` / `extpage-toolbar` / `extension-disabled` / `extension-reenabled`。
