# 技能审计报告与核实结论

开发过程中对 `pywebview` 与 `pyinstaller` 两个技能做了批判性审查，并参考独立复核报告
（`D:\Loomy WorkSpace\技能审计报告核实与优化建议.md`）做了逐条**一手复核**（直接对回源码/文件）。
本节沉淀：核实结论、勘误、已修复项、仍成立项与可回填建议。

> 复核原则：只认一手源码与文件事实；区分「技能自带快照」与「pip 安装运行版」。

## 〇、关键前提：技能快照 ≠ 安装运行版

技能自带 `pywebview/pywebview/webview/` 为上游主干快照（manifest 记录 commit `696dfe67edc7`），
**新于** pip 安装的 6.2.1 发布版；本项目实际运行的是**安装版**。两者实测差异：

| 项 | 技能快照（上游主干） | pip 安装版 6.2.1（本项目运行） |
|---|---|---|
| `ALLOW_FILE_URLS` 默认 | `False` | `True` |
| `webview.settings` 键数 | **14** | **11** |
| `clear_data` / `WebsiteData` | 有 | **无** |
| `single_instance` / `events.started` | 有 | **无** |

→ 结论：审计中若干「文档与源码不符」实为**快照/发布漂移**，不是单纯笔误；引用官方 API 前须
先确认运行版是否具备（本项目不能依赖 `clear_data`/`single_instance`）。

## 一、核实结论总表（独立复核 + 一手复核）

| 项 | 原审计断言 | 一手复核（截至本次） | 结论 |
|---|---|---|---|
| py-1 | `ALLOW_FILE_URLS` 写反 | 快照=False；**当前 `references/03` 已写 False**（已修复）。属快照/安装版漂移 | 已修复 |
| py-2 | settings 字段数过时 | 快照 **14** 键（我的 14 正确；独立报告"13"有误）；安装版 11 键（旧文档"11 字段"对应安装版）。当前 `references/03` 已改为"以快照源码为准，不写死数字" | 已修复 |
| py-3 | `references/06` 引用不存在的脚本 | 当前 `references/06` 已不含 `ui_audit.py`；脚本清单与 `scripts/` 一致 | 已修复 |
| py-4 | 无多标签指引 | 仍无 tab 管理指引，仅有窗口/多窗口 | 成立 |
| py-5 | 未覆盖 `clear_data`/`WebsiteData` | 快照有、安装版**无**；自研文档仍未覆盖。对运行版不可用 | 部分成立 |
| py-6 | 未覆盖 `single_instance`/`events.started` | 同上 | 部分成立 |
| py-7 | 扩展能力缺口未说明 | `references/08-webview2-browser-extensions.md` 已源码级覆盖两后端与 `CoreWebView2Profile` 扩展 API | **不成立/过时** |
| py-8a | 热键示例缺 `import time` | `references/04` 用 `time.sleep`，import 段无 `import time` | 成立 |
| py-8b | `webbrowser.open` 标题残留反引号 | 当前 `references/03` 第 70 行确为 ``webbrowser.open`：…``（缺前引号） | 成立（独立报告"未复现"有误） |
| py-9 | `evaluate_js` 的 None/await 限制分散 | 建议性，仍可合并 | 成立（建议） |
| pi-1 | pywebview hidden-import 无集中配方 | 归属界定的确应放 pywebview 侧（07）；通用 pyinstaller 的"按栈传参"设计合理 | 部分成立（改交叉引用） |
| pi-2 | WebView2 运行时体积未量化 | `references/09` 有两条路线但无体积量化 | 部分成立 |
| pi-3 | smoke_test 模板缺 `import os`/`main()` | 当前 `references/08` 已有 `import os`、`def main()`、`__main__` | 已修复 |
| pi-4 | excludes 未点名排除非目标后端 | 有 excludes 详解，未点名 qt/gtk/cocoa/cef | 部分成立 |
| pi-5 | 前端产物场景偏薄 | 有 `web/dist` 判别，缺端到端示例 | 部分成立 |

## 二、仍成立 / 待办（供技能维护者参考）

### pywebview
- **py-4 多标签**：在 `references/01` 补「多窗口 vs 虚拟标签」取舍与本项目实测的注入式外壳做法。
- **py-8a**：`references/04` 热键示例补 `import time`。
- **py-8b**：`references/03` 第 70 行补回前引号。
- **py-9**：`references/02/03` 的 `evaluate_js` None 语义与顶层 await 限制合并为“硬限制”一节。
- **py-5 / py-6（仅快照版）**：应在文档注明「`clear_data`/`single_instance` 属上游主干，6.2.1 安装版不可用」。

## 三、运行时实测新增缺陷（针对安装版 6.2.1 / Windows WebView2，仍成立）

真实窗口 + `evaluate_js` 逐项验证，以下技能均未点明：

1. **`url="about:blank"` 不触发桥接注入**：`on_navigation_completed` 对 about:blank 不执行
   `inject_pywebview` → `window.pywebview` 永不存在、`events.loaded` 永不触发、`evaluate_js`
   超时报 "Main window failed to start"。→ 起始页用内联 `html=` 或真实 URL。
2. **`events.loaded/shown` 回调运行在工作线程（非 UI 线程）**：在其中调 `run_js`/`evaluate_js`
   会**死锁**（`webview.Invoke` + 无超时 `semaphore.acquire()`，且持 GIL 冻结全部线程）。
   → 回调只做状态更新/投递。
3. **`CoreWebView2` 仅允许 UI 线程访问**：工作线程取会抛
   `CoreWebView2 can only be accessed from the UI thread`。→ 用
   `window.native.Invoke(Func[Type](fn))`（pythonnet）投到 UI 线程。
4. **文档起始注入方法名为 `AddScriptToExecuteOnDocumentCreatedAsync`**（.NET WebView2 SDK）：
   经 `window.native.browser.webview.CoreWebView2` 取得并调用，是替代 `run_js` 定时注入的
   最可靠机制（每页自动重跑）。注：`references/03` 已提及该机制的安全风险（跨导航复用），
   但未给出「asyncio/线程/方法名」的落地细节。
5. **`api.*` 就绪晚于 document-start**：须轮询 `typeof api.get_state === 'function'`
   （或监听 `pywebviewready`）后再调用，否则 js_api 调用静默丢失。

## 四、可直接落地的改进（已实现，可回填技能）
- [x] `build.pywebview-browser.spec`：完整 pywebview hidden-import + 排除清单范例。
- [x] 虚拟标签注入 UI 方案：`ui.py`，可作为“无原生 tab”一节示例。
- [x] `storage_path` 显式设置：防 EXE 旁 WebView2 目录。
- [x] 本文件第三节 5 条运行时陷阱，可回填 `references/01/02/04`。


## 五、本轮（对标 Edge / EdgeWebView / dsurf）新增实测发现

### pywebview（针对安装版 6.2.1，全部实测）
6. **`webview.start()` 默认 `private_mode=True`** → WebView2 用 InPrivate Profile，
   `AddBrowserExtensionAsync` 返回成功但**内容脚本不注入**（静默失效）。
   → 用扩展必须 `private_mode=False, storage_path=...`。
7. **技能 ref08 的“edgechromium 后端无扩展开关入口”不完整**：`CoreWebView2CreationProperties`
   确无 `AreBrowserExtensionsEnabled`，但可**子类化** `edgechromium.WebView2` 重写
   `EnsureCoreWebView2Async(env)`，在 `env is None` 时用
   `CoreWebView2Environment.CreateAsync(None, props.UserDataFolder, Options{AreBrowserExtensionsEnabled=True,
   AdditionalBrowserArguments=props.AdditionalBrowserArguments})` 再交回基类——实测 MV3 内容脚本成功注入
   （`data-pwb-ext=1`）。另：安装版 6.2.1 **没有 winui3 后端**（技能以 winui3 为推荐路径不成立）。
8. **读取扩展对象须在 UI 线程**：在工作线程访问 `Task.Result` 的 `CoreWebView2BrowserExtension`
   属性抛 `InvalidCastException E_NOINTERFACE`；经 `window.native.Invoke(Func[Type](fn))` 在 UI 线程
   读取/`GetBrowserExtensionsAsync` 才正常。
9. **导航会清空 `_pywebviewready/loaded/before_load`**（`window.py` `load_url`）：js_api 结果回调线程
   `util._call → evaluate_js` 会 `event.wait(20)`，若导航在途则 20s 后抛
   `WebViewException: Main window failed to start`（无害日志但拖慢）；JS 侧**不要 await**
   触发导航的 js_api Promise（new_tab/navigate/activate_tab/close_tab）。
10. **SDK 漂移**：安装版自带 SDK 1.0.3856.49，技能快照为 1.0.4402.50（对应运行时 159）；
    在本机实测 1.0.3856 仍可加载扩展（UI 线程读结果），升级 SDK 时注意 net462 与 net6 资产差异。
11. **噪声**：pywebview 无障碍探测会在控制台输出巨量 `window.native.AccessibilityObject.Bounds.Empty...`
    告警（非致命），脚本化启动时建议重定向 stderr。

### browser-automation 技能（批判摘要）
- **A1** WebView2 篇在 SKILL 路由/域 README 不可达（只提 Electron）→ 补入口与触发词。
- **A2** `connectOverCDP` 示例自相矛盾（http:// 与 ws:// 混用，且 127.0.0.1 可能 404）→ 统一 ws://。
- **A3** `cdp.mjs`/`daemon.mjs` 默认写死 `127.0.0.1:9222` → 默认 localhost、端口现读。
- **A4** 强制终检 `postflight-tabs-cleanup.mjs --ext-id` 不适用 WebView 应用 → 定义豁免与替代收尾。
- **A5** 版本钉死与 SOURCES.json、detect 装 @latest 三处不一致 → 以 detect/SOURCES 为准。
- **A6** detect 指引含不存在脚本路径（`scripts/detect.py`、`scripts/pw.mjs`）→ 修正可达性。
- **A7** Windows 编码/参数传递薄弱（无 UTF-8 reconfigure；cdp eval 仅 argv）→ 加 `--file`、reconfigure。
- **A8** `cdp.mjs` 无截图落盘；`waitForResponse` 示例 await 错位；缺窗口最小化截图黑屏提示。
- **A9** detect 不探测已开 CDP 端口 → 加 `--cdp-port` 与 attach-cdp 分支。
- **A10** “四件套/七件套共享 Playwright 引擎”表述不严谨 → 分矩阵说明。
- **A11** 安全边界缺 js_api（页面可调宿主 API）风险与 `--remote-allow-origins=*` 硬约束。
- **A12** 文档体量失衡 → 提供一页“桌面 WebView 快速路径”与可运行模板。
- **本项目落地**：`tools/e2e.py` + `tools/e2e.mjs`（零依赖 CDP 断言/截图）、`docs/browser-automation.md`。


## 六、本轮（Edge 对标功能）新增 pywebview 实测发现

12. **js_api 内省在每次导航执行且会递归进任意公开属性**：`util.get_functions(window._js_api)`
    对非可调用、带 `__module__` 的公开属性递归 `dir()+getattr`；`Controller.window` →
    `window.native`（.NET BrowserForm）→ 触发海量 COM 属性异常（`AccessibilityObject.Bounds.Empty...`
    噪音即由此而来）与注入变慢，偶发桥接函数未挂全。
    → **解法**：给重对象打 `_serializable = False`（`window`、`tabs`），桥接生成即快且稳定。
13. **起始页导航竞态**：pywebview 在 `NavigationCompleted` 起线程注入桥接并置 `_pywebviewready`；
    若此时立刻 `load_url` 会清空 `_pywebviewready/loaded/before_load`，与新页注入交错。
    → **解法**：初始导航前在后台线程 `window.events._pywebviewready.wait(5)`。
14. **第二个 WebView2（分屏）** 必须在 **UI 线程内**实例化（`native.Invoke(Func[Type](fn))` 里
    `ec.WebView2()` + `Dock=Right` + `EnsureCoreWebView2Async(None)`），在 js_api 线程创建不会初始化；
    用独立 UDF（如 `EBWebView_split`）最稳；共享主 UDF 需完全一致的 EnvironmentOptions，易失败。
15. **原生能力落地**（均为安装版 6.2.1 实测）：
    - `CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, MemoryStream)`
      （UI 线程发起，工作线程 `Task.Wait(5000)` + `stream.ToArray()` 写 PNG）→ 网页截图可用；
    - `CoreWebView2.ShowPrintUI(CoreWebView2PrintDialogKind.Browser)` → 打印对话框；
    - `core.DownloadStarting += handler` 与 pywebview 自带处理器可共存（pywebview 先注册，
      其 `SaveFileDialog` 后 `ResultFilePath` 已定，我们读最终值并订阅 `DownloadOperation.StateChanged`）；
    - WebView2 无内置翻译 API，整页翻译可用 Bing 网页翻译代理 URL（`translatetheweb.com`）。
16. **技能 ref08 的“edgechromium 无扩展开关入口”应更新**：子类拦截 + `private_mode=False`
    已实测可加载 MV3 扩展并注入内容脚本（详见第五节 6-8）。


### 补充（启动“未响应”根因与修复，重要）
`Controller.window` 是在 `webview.create_window()` **之后**才赋值的（构造时为 `None`），
早期只在 `__init__` 里给 `window._serializable=False` 打标 **不生效**；pywebview 每次导航的
`get_functions` 仍递归进 `window.native` 的 .NET 对象图 → 触发海量 COM 异常（标题栏“未响应”）。
→ 修复：把 `window` 做成 property，在 **setter** 里给被赋值的窗口对象打 `_serializable=False`
（同时给 `tabs` 打标）。验证：冻结 EXE 启动到工具栏就绪 ~2.7s，`Error while processing` 日志 0 行。


## 七、真实导航历史实现要点（补充实测）
17. `CoreWebView2.HistoryChanged` / `SourceChanged` 可经 pythonnet `+=` 在 UI 线程订阅，
    回调里读 `sender.Source`、`sender.CanGoBack/CanGoForward` 即得真实导航态；`GoBack()/GoForward()/Reload()`
    为同步方法（需先判 `CanGoBack/CanGoForward`）。页内链接、SPA `pushState` 均可被捕获，
    解决“注入外壳只知 api.navigate 而不知页内跳转”的同步盲区。
18. 由于事件回调在 UI 线程、不能在其中调用 `run_js`（死锁），把状态推给注入外壳采用
    轻量轮询（800ms `api.get_state()` + 差异才重绘）最稳；也可在 `loaded`/文档起始注入时首帧同步。


## 八、持续审查记录（安全与状态一致性）
19. **js_api 暴露面**：pywebview 的 `window.pywebview.api` 对任意加载页面可见可调（无 origin 隔离），
    注入式外壳又必须让任意页面能调 api。对策：把危险方法做参数白名单/根目录约束
    （如 `open_in_folder` 仅限数据/下载目录、`remove_extension` 正则+限定目录），并避免暴露
    `evaluate_js`/`run_js` 等能力（`_` 前缀方法自动隐藏）。
20. **随机端口 + 会话持久化**：本地起始页若把 `127.0.0.1:<随机端口>` 写入会话，重启后失效；
    应在持久层存逻辑别名（`pwb://newtab`）并在启动时解析。


## 九、持续审查记录（标签元数据与下载进度）
21. `CoreWebView2.FaviconChanged` + `GetFaviconAsync(CoreWebView2FaviconImageFormat.Png)`（UI 线程发起、
    工作线程 `Task.Wait(2000)` 读流）；`IsDocumentPlayingAudioChanged` + `IsDocumentPlayingAudio` 可做静音标记。
22. `CoreWebView2DownloadOperation` 的 `BytesReceivedChanged` 高频触发，只更新内存、状态变化才持久化；
    `Pause()/Resume()/Cancel()` 为同步方法，需经 `window.native.Invoke(Func[Type](fn))` 在 UI 线程调用。


## 十、原生能力升级要点（缩放 / PDF / 清数据）
23. `window.native.browser.webview.ZoomFactor`（WinForms 控件属性）可直接设原生缩放（UI 线程）。
24. `CoreWebView2.PrintToPdfAsync(path, core.Environment.CreatePrintSettings())`：UI 线程发起、工作线程
    `Task.Wait(15000)`；`CoreWebView2Environment.CreatePrintSettings()` 生成默认打印设置。
25. `CoreWebView2Profile.ClearBrowsingDataAsync(kinds)`：位标志枚举用 `System.Enum.ToObject(K, bits)` 组合
    （`int(K.Cookies)|...`），UI 线程发起、工作线程等待；`closing` 事件在 GUI 线程可直接发起（不等待）。


## 十一、持续审查记录（外链/新窗口行为）
26. **pywebview 默认 `OPEN_EXTERNAL_LINKS_IN_BROWSER=True`**：`NewWindowRequested`（`target=_blank`、
    `window.open`）会被 `webbrowser.open` 交给系统默认浏览器；浏览器型应用必须置 False（pywebview 改为
    当前窗加载），并在注入脚本中拦截 `_blank`/Ctrl+点击/`window.open` 改为应用内新标签。


## 十二、持续审查记录（扩展启停）
27. 扩展对象（`Task.Result` 的 `CoreWebView2BrowserExtension`）须在 **UI 线程**读取并缓存；
    `EnableAsync(bool)` 为异步任务（发起即可），停用状态需自持久化（下次启动跳过加载），
    重新启用走 `Profile.AddBrowserExtensionAsync(dir)`。


## 十三、持续审查记录（历史记录与 NTP）
28. `SourceChanged/HistoryChanged` 钩子记录历史时不能只判 `url != tab.url`（首次加载 URL 与标签初始值相同会漏记）；
    应以“首次或 URL 变化 + 连续去重”为准（用 `_last_hist_url` 去重），起始页与隐私模式跳过。
29. NTP 最近访问用 `api.get_history(8)` 并过滤 `/newtab` 自身，避免把本地起始页写入最近列表。


## 十四、持续审查记录（书签互通与 e2e 超时）
30. 书签互通选 Netscape Bookmark HTML（Edge/Chrome/Firefox 通用），解析用标准库 `html.parser`（处理嵌套 DL、
    实体、无标题项），导入合并按 URL 去重；导出落盘到数据目录可由 `open_in_folder` 打开（受允许根约束）。
31. 端到端脚本总超时需留足余量（步骤多、偶发慢启动/重试累加）；e2e 全局超时设为 180s 并在 PASS 行打印耗时，
    便于定位慢步骤，避免把偶发慢跑误判为挂死。


## 十五、持续审查记录（MHTML / 面板输入 / e2e 选择器）
32. `CoreWebView2.CallDevToolsProtocolMethodAsync("Page.captureSnapshot", '{"format":"mhtml"}')` 返回 JSON
    字符串 `{"data": "...mhtml..."}`，UI 线程发起、工作线程 `Task.Wait`，可原生生成单文件网页（MHTML）。
33. 注入面板多个输入行不能共用同一 `id`（`document.getElementById` 只取首个）；首行保留 `#pwb-filter`、
    其余用 class，避免历史搜索与编辑表单冲突。
34. e2e 选择器避免“第一个按钮”式脆弱定位（新增 ✎ 后第一个 `.pwb-act` 变了）；按 `title`/`aria-label`
    精确选择，功能按钮的可访问性属性同时服务于自动化。


## 十六、edge-developer 研读要点（需求 10）
35. `concepts/browser-features.md`：WebView2 只含引擎，Edge 外壳（地址栏/标签/收藏夹/历史/下载/扩展商店/
    翻译/账户等）均需宿主自建；`edge://` 内部 URL 在 WebView2 中被屏蔽 → 内部页须自建（本项目本地 NTP + 面板）。
36. `how-to/context-menus.md`：原生 `ContextMenuRequested` 可改默认菜单或完全自建；本项目在注入层用
    `contextmenu` 捕获实现自绘菜单，原生 API 可作为后续“混合菜单”备选。
37. `concepts/performance.md`：Evergreen 运行时、初始 UI 不经重型 WebView 页面、合理 UDF、避免多余
    WebView2 实例、共享环境 —— 本项目起始内联 HTML → 本地 NTP、UDF=data/EBWebView、分屏才按需建第二实例。


## 十七、严重缺陷修复：同 URL `load_url` 导致桥接永久失联（pywebview 6.2.1，实测）
38. `Window.load_url` 会先清空 `_pywebviewready/loaded/before_load`（window.py:283-285）；若目标 URL 与
    当前页相同，WebView2 设置相同 `Source` 不产生新导航 → `inject_pywebview` 不再执行 → 事件永不恢复、
    `evaluate_js/run_js`（及 js_api 结果回投线程 `_call`）全部挂起/超时，表现为“按钮无反应、丢工具栏”。
    → 解法：导航前比较当前实际 URL（`HistoryChanged/SourceChanged` 记录的 `nav_state.url`），相同则改走
    原生 `CoreWebView2.Reload()`（真实导航，仍触发 NavigationCompleted → 桥接重建）。
39. 回归陷阱：e2e 的隔离数据把 `settings.home` 覆盖为本地测试页，断言「主页」时不能假设会回到 `/newtab`；
    同 URL 回归应显式重复 `navigate('pwb://newtab')`（映射为当前 start_url）。


## 十八、性能审查记录（需求 11）
40. pywebview `Window.load_url` 会清空事件并需等待起始页桥接就绪；初始导航直接用原生 `CoreWebView2.Navigate`
    可省去等待与事件清理（与同 URL 必须用 `Reload()` 的结论配套）。
41. 注入脚本中的 `MutationObserver(subtree=true, childList+characterData)` 在 DOM 高频页面每批变更都触发回调；
    把 `document.title` 同步并入已有的低频状态轮询可去掉该常驻开销。
42. 性能基准应固化工具（`tools/perf.py --exe`）并每轮复测：本轮页面加载 -38%、新建标签 -39%；同时记录
    `cdp_ms` 等外部下限指标，避免把 PyInstaller/WebView2 启动底噪误判为代码回归。


## 十九、持续审查记录（快捷键 / 自动化鲁棒性 / 计时口径）
43. 自动化探针的 CDP `send` 必须带超时：偶发 `Page.captureScreenshot`/`Runtime.evaluate` 不回包时，
    无超时会把整个脚本拖到全局超时；加 10s reject 后能快速暴露并重试。
44. 外壳「提前插入 DOM」后，“就绪”判定不能再只看 `#pwb` 存在：须要求标签条已渲染（或 api 就绪 + 渲染完成），
    否则自动化会点到尚未启用的按钮（本轮 `back_ms=-1` 即由此暴露并修正）。


## 二十、持续审查记录（写放大与数据格式）
45. 高频事件链（api.navigate → _after_navigate → load_url → NavigationCompleted on_nav）会触发多次 `_persist`
    原子写；在 `_after_navigate` 预置 `nav_state` 与 `_last_hist_url`，让 `on_nav` 对无变化的回调跳过写盘，
    可将每次导航的持久化收敛为 1 次。
46. `data.json` 采用紧凑 JSON（无缩进）在 2000 条历史上序列化 4.9→4.0ms、体积 -29%；如需人工可读，
    可用外部工具格式化，不影响程序行为。


## 二十一、内存审查记录（需求 12）
47. WebView2 原生内存 API：`CoreWebView2.MemoryUsageTargetLevel`（Low/Normal）、`TrySuspendAsync()`/`Resume()`/
    `IsSuspended`。最小化挂起后内存逐步释放，约 3–4 秒才稳定（基准须多秒采样取最小，1–2 秒会误判无效）。
48. 进程树内存分解：GPU 进程通常最大（~173MB）；`--disable-gpu` + `--js-flags=--max-old-space-size=256` 可显著降内存
    （正常 -29%、最小化 -36%），代价是软件渲染 —— 应以 `PWB_MEM_LOW=1` 可选模式提供而非默认。
49. 长会话内存卫生：完成/中断的下载操作对象需从缓存字典移除（COM 引用）；标签前后退栈应封顶（200），
    否则内存与会话 JSON 随导航次数线性增长。


## 二十二、browser-automation 技能补充审计（真实输入 / 桌面 WebView2）
50. 技能对 WebView2 自动化的示例多为 Playwright/JS 级操作；**真实输入**（`Input.dispatchMouseEvent`/`dispatchKeyEvent`/
    `insertText`）在桌面壳验证中的要点未覆盖：目标需在视口内（滚动容器先 `scrollIntoView`）、
    右键用 `button:'right'`、回车隐式提交需 `keyDown`+`text=CR`（`rawKeyDown` 不触发默认行为）。
51. 建议技能补“JS `.click()` vs 真实 Input”的判别矩阵：前者绕过命中测试/遮挡/disabled/滚动，易假绿；
    每个可见按钮的验收集应默认用真实坐标点击。
52. 真实输入套件应与截图流水线（`tools/e2e.py`）分离：本项目的 `e2e.py` 断言 73 项 + 截图，`e2e_real.py` 49 项真实输入，
    两者共用隔离数据目录与 CDP 端口约定。
