# Edge 对标与体验对齐（含 edge-developer 研读）

> 研究对象：MicrosoftDocs/edge-developer（`concepts/browser-features.md`、`how-to/customize-ui.md`、
> `how-to/context-menus.md`、`concepts/performance.md`）与本机 Microsoft Edge / EdgeWebView 运行时。

## 1. edge-developer 关键结论 → 本项目落地
| 文档观点 | 本项目落地 |
|---|---|
| WebView2 不含 Edge 外壳（地址栏/标签/收藏夹/历史/下载/扩展商店/翻译/账户同步等），需宿主自建；`edge://` 内部 URL 在 WebView2 中**被屏蔽** | 自建注入式外壳 + 本地内部页：`pwb://newtab`（127.0.0.1 本地服务）、书签/历史/下载/扩展/快捷键面板 |
| 浏览器扩展需环境选项 `AreBrowserExtensionsEnabled` 且用 `Profile.AddBrowserExtensionAsync` 安装未打包目录 | 子类化 `edgechromium.WebView2` 拦截 `EnsureCoreWebView2Async` 开启开关；`private_mode=False`；支持启用/停用/移除 |
| 右键菜单推荐 `ContextMenuRequested` API 自定义；WebView2 默认菜单与快捷键可裁剪 | 采用注入层 `contextmenu` 捕获实现 Edge 风格右键菜单（返回/前进/刷新/链接/选区搜索/翻译/截图/打印/复制地址），并在文档中记录原生 API 作为后续备选 |
| 性能最佳实践：使用 Evergreen 运行时；初始 UI 不要依赖 WebView2 重量页面；合理放置 UDF；避免多余 WebView2 实例 | 不随包分发运行时；起始页为内联轻量 HTML → 立即切到本地 NTP；UDF = `data/EBWebView`；分屏才按需创建第二个 WebView2（独立 UDF） |
| 快捷键（`AcceleratorEnabled`）可关闭/定制 | 注入层 `keydown` 捕获实现 Edge 常用快捷键并在“快捷键一览”展示 |

## 2. 功能对齐矩阵（对标 Edge）
| Edge 能力 | 状态 | 说明 |
|---|---|---|
| 多标签 / 标签组 / 悬停卡片 | ✅ | 右键标签分组（彩色组标）、悬停显示标题+URL、Ctrl+Shift+T 重开、重命名（F2）、关闭右侧标签页、Ctrl+Shift+PgUp/PgDn 移动标签、固定标签恒最左归位 |
| 地址栏 + 搜索回退 + 收藏星标 | ✅ | 胶囊地址栏（锁图标）、内联 ☆ 星标、拒绝 `javascript:`/`data:` |
| 收藏夹栏 / 书签管理 / 导入导出 | ✅ | Ctrl+Shift+B、编辑/删除/导入导出 Netscape HTML |
| 历史记录 | ✅ | 真实导航历史 + 搜索过滤 + 单删/清空 + NTP 最近访问 |
| 下载管理器 | ✅ | 进度% / 进度条、暂停/继续/取消、清除已结束、打开目录 |
| 扩展管理 | ✅ | 工具栏扩展弹层（固定到工具栏/启停/删除/站点权限只读/管理/商店）、原生 EnableAsync 启停、移除、打开目录、打包扩展 zip、拖拽文件夹/.crx 安装、Edge/Chrome/CRX 搜索入口 |
| 隐私模式 | ✅ | 不记历史 + 徽章 + 原生 `ClearBrowsingDataAsync`（开启/关闭时） |
| 翻译 | ⚠️ | Bing 网页翻译代理打开译文（WebView2 无内置翻译 API） |
| 分屏 | ⚠️ | 同窗体第二个 WebView2 显示页面（无注入外壳/js_api） |
| 截图 / 打印 / PDF / MHTML | ✅ | `CapturePreviewAsync` / `ShowPrintUI` / `PrintToPdfAsync` / CDP `Page.captureSnapshot` |
| 查找 / 缩放 | ✅ | Ctrl+F（Edge 原生 CDP `FindInPage` 会话式高亮 + DOM 计数）/ 原生 `ZoomFactor` |
| 右键与悬停菜单 | ✅ | 自绘 Edge 风格右键菜单与标签悬停卡片 |
| 垂直标签 | ✅ | 菜单开关，左侧垂直标签栏（持久化） |
| URL / 文件拖放 | ✅ | 整窗拖放：URL/uri-list/纯文本 URL → 新标签（≤16）；文件 → file:// 标签（≤8，`File.path`）；虚线高亮提示；内部拖放（标签/收藏夹排序）不受影响 |
| 广告/追踪拦截 | ✅ | CDP `Network.setBlockedURLs` 原生拦截：内置追踪域黑名单 + `data/adblock/*.txt` EasyList 子集规则（`||domain^`/`@@` 例外），菜单开关、即时生效、可持久化 |
| 侧边栏 | ✅ | 右侧 44px 图标竖条（搜索/书签/历史/下载/扩展），菜单或 Ctrl+Shift+S 开关，localStorage 持久化 |
| 密码自动保存 / 自动填充 / 跟踪防护 | ✅ | 原生 `Profile.IsPasswordAutosaveEnabled` / `IsGeneralAutofillEnabled` / `PreferredTrackingPreventionLevel`（4 档），菜单设置区 |
| 账户同步 / 密码库 UI | ❌ | WebView2 无密码库枚举 API（仅开关）；属宿主级大功能，列入后续路线 |
| 自动更新 / 安装器 | ❌ | 当前提供 onedir 包 + NSIS 脚本，在线更新未做 |

## 3. 界面视觉对齐（Edge Fluent 风格）
- 配色：浅色 `--chrome:#f3f3f3` / `--surface:#fff` / `--hi:#0f6cbd`（Edge 蓝）；深色 `--chrome:#202020` / `--surface:#2b2b2b` / `--hi:#4da3ff`。
- 工具栏：SVG 图标（后退/前进/刷新/主页）、胶囊形地址栏（锁图标 + 内联星标收藏）、右侧“⋯”菜单、圆角活动标签页。
- 查找栏改为右上浮动卡片；菜单/面板/右键菜单/悬停卡片统一为阴影浮层卡片。
- 新标签页：居中搜索胶囊 + 书签磁贴卡片 + 最近访问条目。
- 下拉菜单与面板保持既有 `data-act` 语义，自动化断言不受视觉改版影响（55 项 e2e 全通过）。
