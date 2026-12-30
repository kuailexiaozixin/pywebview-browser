# PyWebView Browser

[![CI](https://github.com/kuailexiaozixin/pywebview-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/kuailexiaozixin/pywebview-browser/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20WebView2-0078D4.svg)](#)

基于 **pywebview + Edge WebView2** 的极简多标签浏览器：对标 Microsoft Edge 与
`meridian` / `rust-chrome` / `median-browser` / `dsurf` 的“最小完备功能集”，
参照 `SimpleBrowser` 的扩展实践，用**尽量少的代码**实现**完善的功能**。

- 内核：WebView2（Edge 159 同源 Chromium，随系统 Evergreen 运行时，不随包分发）
- 依赖：仅 `pywebview` + Python 标准库（零第三方额外依赖）
- 平台：Windows（WebView2）

## 快速开始

```bash
pip install pywebview
python main.py
```

数据目录（设置/书签/历史/会话/扩展）默认在项目 `data/`；打包后在 EXE 同级 `data/`。

## 功能

| 功能 | 说明 | 快捷键 |
|---|---|---|
| 多标签 / 垂直标签页 | 水平标签条或左侧垂直标签栏（菜单勾选“垂直标签页”，持久化）；**标签可拖拽排序**、`Ctrl+Shift+PgUp/PgDn` 左/右移动；固定标签恒最左；右键标签：关闭/复制地址/关闭其他/分组 | `Ctrl+T` / `Ctrl+W` |
| 本地新标签页 | 默认主页 `pwb://newtab`：本地 127.0.0.1 瞬时页，搜索框 + 书签快捷方式，离线可用 | 新标签/主页 |
| 前进/后退/刷新/主页 | 优先 WebView2 原生 `GoBack/GoForward/Reload`（真实导航历史，页内点击也同步地址栏/按钮）；无原生时回退标签栈 | `Alt+←/→`、`F5` |
| 真实导航历史 | `HistoryChanged/SourceChanged` 钩子同步 URL、前进后退态与历史记录 | — |
| 标签图标/静音标记 | `GetFaviconAsync` 显示 favicon；`IsDocumentPlayingAudio` 显示 🔊 | — |
| 新标签打开链接 | `target=_blank`、Ctrl+点击、`window.open` 在应用内新标签打开（不逃逸系统浏览器） | Ctrl+点击 |
| 重开关闭的标签页 | 关闭标签记入 LIFO 栈（上限 20），一键恢复 URL 与标题 | `Ctrl+Shift+T` / 菜单 |
| 地址栏 + 搜索回退 + 星标 | Edge 风格胶囊地址栏（锁图标 + 内联 ☆ 星标收藏）；非 URL 走默认引擎；拒绝 `javascript:`/`data:`/`vbscript:` | `Ctrl+L` |
| 页内查找 | Edge 原生 CDP `FindInPage` 高亮（`findFirst`/`findNext`/`findPrev`/`stop` 会话式）+ 匹配计数 + 大小写切换（Aa，作用于计数）+ 无结果红框提示 | `Ctrl+F` |
| URL / 文件拖放 | 拖入 URL/uri-list/纯文本 URL → 新标签（≤16）；拖入本地文件 → `file://` 标签（≤8）；悬停时整窗高亮提示（Edge 对标） | — |
| 缩放 | 原生 `WebView2.ZoomFactor`（50%–300%，本地记忆） | `Ctrl+ + / - / 0` |
| 书签 / 历史 / 扩展 / 下载 面板 | 菜单 ☰ 面板：书签搜索/编辑/删除/导入/导出、历史按天分组/搜索/单删/清空、扩展可启用/停用/**热刷新**/移除、下载可暂停/继续/取消/清除已结束；**面板内 ↑↓ 选择、Enter 执行** | 书签 `Ctrl+D` |
| 收藏夹栏 | 书签以胶囊条展示于地址栏下方，可点击导航、**拖拽排序** | `Ctrl+Shift+B` 开关 |
| 选项卡组 | 右键标签 → 加入新分组（彩色组标）/ 移出分组，随会话持久化 | 右键标签 |
| 右键菜单 / 悬停卡片 | 页面右键：新标签打开/复制链接/复制 Markdown 链接/搜索所选/后退前进/查找/翻译/截图/打印/**页面信息**；悬停标签显示标题+URL | 右键、悬停 |
| 翻译此页 | Bing 网页翻译代理打开整页译文（新标签） | 菜单 / 右键 |
| 网页截图 | 原生 `CapturePreviewAsync` 存 `data/screenshots/*.png` | 菜单 / 右键 |
| 打印 / 另存为 PDF / MHTML | 原生 `ShowPrintUI`、`PrintToPdfAsync` 存 `data/pdf/*.pdf`、CDP `Page.captureSnapshot` 存 `data/mhtml/*.mhtml` | 菜单 / 右键 |
| 分屏 | 同窗体右侧停靠第二个 WebView2 显示当前页；再点关闭 | 菜单 ◫ |
| 侧边栏 | Edge 风格右侧图标竖条（搜索/书签/历史/下载/扩展快捷入口），持久化 | `Ctrl+Shift+S` / 菜单 |
| 隐私模式 | 不记录历史 + 徽章 + 隐藏收藏夹栏；开启/退出时原生 `ClearBrowsingDataAsync` 清 Cookie/缓存/站点存储 | 菜单 |
| 密码保存 / 自动填充 / 跟踪防护 | 原生 Profile API：`IsPasswordAutosaveEnabled` / `IsGeneralAutofillEnabled` / `PreferredTrackingPreventionLevel`（4 档） | 菜单设置区 |
| 广告/追踪拦截 | CDP `Network.setBlockedURLs` 原生拦截：内置追踪域 + `data/adblock/*.txt` EasyList 子集规则（`||domain^` / `@@||domain^` 例外） | 菜单开关 |
| 浏览器扩展（原生） | 工具栏 🧩 弹层（固定到工具栏/启停/删除/站点权限/管理/商店/CRX 搜索）；管理页打包 zip、拖拽文件夹或 .crx 安装；`AddBrowserExtensionAsync` 原生加载 | 菜单 🧩 |
| 用户脚本 | `data/user_scripts/*.js` 文档起始注入 | — |
| 下载 | 原生保存对话框；菜单打开下载目录 | 菜单 |
| 设置 | 主页 / 搜索引擎 / 隐私 / 深色模式 / UA / **低内存模式（重启生效）** | 菜单 |
| 会话恢复 | 标签 + 活动索引持久化 | — |
| 内存优化 | 默认内存优先提示 `MemoryUsageTargetLevel=Low`；最小化自动挂起 `TrySuspendAsync`（-28%）；`PWB_MEM_LOW=1` 低内存模式（`--disable-gpu`+V8 堆上限，-29%～-36%） | 最小化 / 环境变量 |
| CDP 自动化 | `PWB_CDP_PORT=9333` 开远程调试，供 e2e 驱动 | 环境变量 |

## 截图（由 `tools/e2e.py` 自动生成）

| 主页 + 工具栏 | 菜单 | 扩展面板（含 Demo Ext 注入徽章） |
|---|---|---|
| ![home](docs/images/01-home.png) | ![menu](docs/images/02-menu.png) | ![ext](docs/images/05-extensions-panel.png) |
| **书签面板** | **历史面板** | **深色模式** |
| ![bm](docs/images/03-bookmarks-panel.png) | ![hist](docs/images/04-history-panel.png) | ![dark](docs/images/07-dark.png) |
| **页内查找栏** | **多标签** | **缩放** |
| ![find](docs/images/06-find-bar.png) | ![tabs](docs/images/08-two-tabs.png) | ![zoom](docs/images/09-zoom.png) |

## 架构（分层，高内聚低耦合）

```
src/pwbrowser/
  url.py        URL 规范化 + 搜索引擎 + 危险 scheme 拒绝（纯函数）
  store.py      JSON 持久化 + 纯数据操作（原子写、深拷贝防污染）
  tabs.py       标签状态机（每标签独立前进/后退栈，可序列化）
  extensions.py 未打包扩展发现/校验（纯逻辑）
  startpage.py  本地新标签页（标准库 http.server 托管，离线可用）
  （原生能力：截图/打印/分屏/下载钩子 在 app.py 装配，经 controller._native_actions 暴露）
  ui.py         注入式界面（工具栏/标签/面板/查找/缩放，HTML/CSS/JS 模板）
  controller.py  js_api 单一控制器（JS 唯一回调面）
  app.py        窗口创建 + 事件装配 + WebView2 环境拦截（pywebview 依赖仅在此层）
main.py         入口
tools/          自动化验证：e2e.py（编排）+ e2e.mjs（CDP）+ site/ + demo_ext/
```

关键机制（详见 `docs/architecture.md`）：
- 外壳经 WebView2 **文档起始脚本** `AddScriptToExecuteOnDocumentCreatedAsync` 注入，每页自动重跑。
- 扩展经**子类化** `edgechromium.WebView2` 拦截 `EnsureCoreWebView2Async`，以
  `AreBrowserExtensionsEnabled=True` 创建环境；`private_mode=False` 持久 Profile 下扩展才注入。
- 所有 `CoreWebView2` 访问都经 `window.native.Invoke(Func[Type](fn))` 投递到 UI 线程。

## 测试与验证

```bash
python -m pytest        # 150 用例（含同 URL 导航重载修复、书签编辑/导入导出、MHTML、快捷键、历史搜索/单删、扩展启停、原生缩放/PDF/清数据、favicon、下载、分组、隐私、原生导航、对比度 AA）
python tools/eval.py    # 18 项自建评测（单依赖/包体积/对比度/E 引擎/CDP 域/无障碍/隐私/清数据/虚拟标签内存）→ docs/evaluation_report.json；--exe 测冻结包
python tools/e2e.py     # 95 项 CDP 断言型端到端检查 + 31 张界面截图 → docs/images/（不支持 --exe；--exe 仅用于 eval.py）
python tools/e2e_real.py # 53 项真实输入（CDP Input 鼠标/键盘/右键）端到端 → 覆盖每个按钮与手动操作
```

## 性能与基准

```bash
python tools/perf.py        # 开发模式
python tools/perf.py --exe  # 冻结 EXE（全新数据目录 + CDP 计时 + 进程树内存）
```

实测（冻结 EXE）：页面加载 ~131–149ms、新建标签 ~61–63ms、后退 ~93–96ms、菜单/面板 <31ms、`get_state` 往返 ~2ms；
进程树内存：默认正常 **733–743MB**、最小化挂起 **531–536MB（-28%）**、低内存模式 `PWB_MEM_LOW=1` **515–530MB**（最小化后 473–489MB，-36%）。详见 [docs/performance.md](docs/performance.md)。

## 打包

```bash
build.cmd               # 等价于: python -m PyInstaller --clean --noconfirm build.pywebview-browser.spec
```

产物 `dist/PyWebView Browser/PyWebView Browser.exe`（onedir，**25.09 MB**，较初始 37.0 MB 减 32%）。
体积解剖与裁剪依据见 `docs/packaging.md`。

## 已知限制
- 虚拟标签：切换=重新加载，页内 JS 状态不保留（pywebview 无原生多标签/hide 窗口）。
- 扩展：仅支持未打包 MV3/MV2 的声明式内容脚本等；不支持 Chrome 商店一键安装/CRX3 签名校验（dsurf 路线，需更多代码）。
- 浏览器自动化/e2e 方案见 `docs/browser-automation.md`。


## 参与贡献 / Contributing
- 开发与提交规范见 [CONTRIBUTING.md](CONTRIBUTING.md)；变更历史见 [CHANGELOG.md](CHANGELOG.md)；
  安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。
- Edge 对标矩阵与界面视觉对齐见 [docs/edge-parity.md](docs/edge-parity.md)；
- 架构要点与踩坑记录见 [docs/architecture.md](docs/architecture.md)、
  [docs/skill-audit.md](docs/skill-audit.md)（pywebview / pyinstaller / browser-automation 三技能审计）。

## License
[MIT](LICENSE) © 2026 kuailexiaozixin
