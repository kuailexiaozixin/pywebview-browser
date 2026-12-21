# 架构设计

## 分层与依赖方向

依赖严格单向：`main → app → controller → {tabs, store, url} → 标准库`。
`ui`（注入 JS 模板）由 `app` 装配，仅被 `app` 引用。
**只有 `app.py` import `webview`**，其余模块零 pywebview 依赖，
故 100% 纯逻辑可单测（窗口对象以 stub duck-type 替换）。

```
        ┌───────────┐
        │  main.py  │  入口
        └─────┬─────┘
        ┌─────▼─────────────────────────────┐
        │ app.py  (唯 webview 依赖层)        │
        │  create_app / attach_events / start │
        └─────┬───────────────┬──────────────┘
        ┌─────▼──────┐  ┌──────▼──────┐
        │ ui.py      │  │ controller.py│  js_api 唯一回调面
        │ 注入 JS/HTML│  │  (单一Controller)
        └────────────┘  └──┬───┬───┬──┬┘
                 ┌─────────┘   │   │  └────────┐
           ┌──────▼───┐ ┌──────▼──┐ ┌────────▼────────┐
           │ tabs.py  │ │ store.py │ │ url.py (+ENGINES)│
           │ 标签状态机 │ │ JSON持久 │ │ 规范化/搜索       │
           └──────────┘ └──────────┘ └─────────────────┘
                              全部纯函数/纯数据，可单测
```

## 数据流（一次导航）

1. JS 侧 `api.navigate(raw)`（地址栏回车 / 点标签 / 菜单）。
2. `Controller.navigate` → `url.normalize_url`（URL 或搜索回退）。
3. `TabManager.navigate` 更新当前标签栈 + 历史。
4. `store.record_history` + `_persist`（原子写 `data.json`）。
5. `window.load_url(url)` → WebView2 导航。
6. 外壳由 **文档起始脚本** 在每个新文档自动注入（见下）。

## 注入式 UI（关键设计，经实测修正）

pywebview **无原生标签条**（技能审计确认）。外壳（工具栏/标签/菜单）由 `ui.py`
生成的 JS 注入每个页面。**但不能靠 `loaded` 事件里 `run_js`**——实测 `loaded` 回调
在工作线程执行，调用 `run_js`/`evaluate_js` 会死锁（见 `docs/skill-audit.md` 第四节）。

可靠机制（对照 SimpleBrowser 的 document_start 注入）：
1. 窗口以**内联 `html=` 起始页**启动（不能 `about:blank`，否则桥接不注入）。
2. 首个 `loaded` → `_add_doc_start`：经 `window.native.Invoke(Func[Type](fn))`
   投递到 **UI 线程**，取 `CoreWebView2` 调
   `AddScriptToExecuteOnDocumentCreatedAsync(外壳JS)`，再 `load_url(初始页)`。
3. 之后每个新文档自动执行外壳 JS（`__pwb_injected` 每文档守卫）。
4. JS 轮询到 `api.get_state` 已挂上（`pywebviewready`）且 `body` 存在后再渲染，
   经 `window.pywebview.api.*` 回调 Python（单一 Controller）。

## 标签模型

`Tab = {url, title, back:[], forward:[]}`；`TabManager` 持有 `index`。
导航统一走 `navigate()`，清空 forward 栈使“非法状态不可构造”
（对齐 UncleBob “Model the Domain”）。会话经 `state()/from_state()` 序列化。

## 线程与安全

- js_api 方法只做**投递**（改状态/触发 load_url/写文件），不做阻塞计算
  （对齐 pywebview 技能 SOP“投递而不求值”）。
- 任何 `CoreWebView2` 访问必须经 `Invoke(Func[Type](...))` 投到 UI 线程。
- 用户脚本与外壳同经文档起始注入，运行于页面上下文（不可信）。


## 扩展与环境拦截（EdgeWebView 能力利用）

```
app.main()
  ├─ enable_browser_extensions(): 子类化 edgechromium.WebView2
  │    └─ EnsureCoreWebView2Async(None) → CoreWebView2Environment.CreateAsync(
  │         None, UserDataFolder, Options{AreBrowserExtensionsEnabled=True,
  │         AdditionalBrowserArguments=props.AdditionalBrowserArguments})
  ├─ webview.start(private_mode=False, storage_path=data_dir)   # 持久 Profile，InPrivate 不注入扩展
  └─ 首个 loaded → UI 线程 _do():
       ├─ CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(外壳+用户脚本)
       ├─ start_extensions(core, data/extensions): Profile.AddBrowserExtensionAsync(dir) 每项
       └─ 等扩展任务完成 → load_url(初始页)
```

- 为什么用子类拦截：pywebview 6.2.1 edgechromium 只构造 `CoreWebView2CreationProperties`，
  不暴露 `CoreWebView2EnvironmentOptions`；`CreationProperties` 无扩展开关属性。
- 为什么必须 `private_mode=False`：实测 InPrivate Profile 下 `AddBrowserExtensionAsync`
  返回成功但内容脚本不注入。
- 新增模块：`extensions.py`（扫描 `data/extensions/*/manifest.json`）。


## 原生能力（Edge 对标：截图/打印/分屏/下载管理）

`app._add_doc_start` 的 UI 线程 `_do()` 里安装 `ctl._native_actions = {screenshot, print, split}`
并订阅下载钩子；`controller.screenshot/print_page/toggle_split` 仅做 `_native(action)` 分发
（便于单测以 stub 替换）。

- **截图** `CapturePreviewAsync(Png, MemoryStream)`（UI 线程发起）→ 工作线程 `Task.Wait(5000)` → 写文件。
- **打印** `ShowPrintUI(CoreWebView2PrintDialogKind.Browser)`（UI 线程）。
- **下载管理** `core.DownloadStarting += handler`：因 pywebview 先注册（弹保存框并写 `ResultFilePath`），
  我们的处理器在其后运行即可拿到最终路径；再订阅 `DownloadOperation.StateChanged` 更新状态。
- **分屏** 第二个 `WebView2` **必须在 UI 线程内创建**（在 js_api 线程创建 WinForms 控件不会初始化），
  `Dock=Right` 加到同一 `BrowserForm`；独立 UDF 避免与主环境选项冲突。
- **桥接内省优化**：`Controller.__init__` 给 `window` 与 `tabs` 打 `_serializable=False`，
  阻止 pywebview 每次导航时对 `.NET` 对象图做递归内省（曾导致注入慢、异常噪声、偶发桥接不全）。
- **启动时序**：首个 `loaded` 后导航前等待 `window.events._pywebviewready`（内部事件）就绪，
  避免 `load_url` 清空事件与 pywebview 起始页桥接注入竞态。


## 稳定性要点（启动未响应修复）
- `Controller.window` 为 property，setter 中对窗口对象打 `_serializable = False`（`tabs` 同样），
  阻止 pywebview 桥接内省递归进 `window.native` 的 .NET 对象图（否则 UI 线程被 COM 调用卡死 → “未响应”）。
- 初始导航在后台线程等 `_pywebviewready` 后再 `load_url`，避开事件被清空的竞态。
- 冻结态启动实测：CDP 2.5s、工具栏 2.7s 就绪、无异常日志。


## 本地新标签页（startpage.py）
- `app.start_local_server()`：`ThreadingHTTPServer(("127.0.0.1", 0), startpage.Handler)`，
  仅回环随机端口，返回 `http://127.0.0.1:<port>/newtab`；`ctl.start_url` 记录，`get_state()["start"]` 下发。
- `pwb://newtab` 为内部别名，`Controller._target()` 统一映射到 `start_url`（所有导航入口共用）。
- 默认 `settings.home = "pwb://newtab"`；主页按钮/新标签均立即打开本地页，离线可用。


## 真实导航历史（native nav）
- `CoreWebView2.HistoryChanged += on_nav` 与 `SourceChanged += on_nav`（UI 线程回调）→ 更新
  `ctl.nav_state`、当前标签 `url`、去重写历史；`GoBack/GoForward/Reload` 经 `_native_nav` 投递到 UI 线程执行。
- 状态回显给注入外壳用 800ms 轮询 `get_state()`（UI 线程事件里不可 `run_js`，轮询规避死锁）。
- `Controller._native_actions` 新增 `back/forward/reload`；无原生动作时回退 `tabs.py` 的虚拟栈，测试可替换。
