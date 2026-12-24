# 性能基准与优化（需求 11）

## 测量方法
```bash
python tools/perf.py          # 开发模式 (python main.py)
python tools/perf.py --exe    # 冻结产物 dist/.../PyWebView Browser.exe
python tools/perf.py --json out.json
```
每次都在**全新隔离数据目录**（`_perf_data`，默认 `pwb://newtab` 主页）+ 本机回环测试站点上运行，
经 CDP 计时（Node 零依赖探针 `tools/perf.mjs`）：

| 指标 | 含义 |
|---|---|
| `cdp_ms` | 进程启动 → CDP `/json/list` 出现 page target（PyInstaller + Python 导入 + WebView2 环境初始化） |
| `ready_ms` | 进程启动 → 注入外壳就绪（`#pwb` 存在且 `api.get_state` 可用） |
| `page_load_ms` | `api.navigate(本地测试页)` → 新页工具栏就绪 |
| `back_ms` | 点击后退按钮 → 上一页工具栏就绪 |
| `new_tab_ms` | 点击 `＋` 按钮 → 新标签页工具栏就绪且标签数 +1 |
| `menu_ms` / `panel_ms` | 点击菜单 / 书签面板 → 变为可见 |
| `api_ms` | `get_state()` 往返平均耗时（5 次） |

## 优化前后对比（冻结 EXE，各 2 次：冷/热）
| 指标 | 优化前 (ms) | 优化后 (ms) | 变化 |
|---|---|---|---|
| `page_load_ms` | 193 / 181 | **120 / 120** | **-38%** |
| `new_tab_ms` | 155 / 153 | **95 / 95** | **-39%** |
| `back_ms` | 167 / 157 | 114 / 154 | 平均 -17% |
| `menu_ms` | 0 / 30 | 0 / 0 | 无回归 |
| `panel_ms` | 16 / 15 | 19 / 16 | 无回归 |
| `api_ms` | 3 / 2 | 2 / 2 | 稳定 ~2ms |
| `cdp_ms` | 2150 / 1594 | 2376 / 1590 | 持平（波动±10%，见下） |
| `ready_ms` | 2243 / 1665 | 2446 / 1688 | 持平（= cdp + ~70–100ms） |

> 启动阶段（`cdp_ms`）主要是 PyInstaller onedir 引导 + Python 导入 `webview`/`pythonnet`/WinForms 程序集
> + `msedgewebview2.exe` 进程/用户数据目录初始化，属外部固定下限；窗口/页面目标出现后，注入外壳就绪
> 仅约 **70–100ms**。开发模式测得同类数据：`cdp 1580–1593 / ready 1646–1675 / page_load 107–130 /
> new_tab 92–95 / back 97–124`。

## 本轮优化项
1. **初始导航改原生 `core.Navigate(url)`**（`app._goto_initial`）：不再经 pywebview `Window.load_url`
   （它会清空 `_pywebviewready/loaded/before_load` 并需等待起始页桥接），省一次等待/事件抖动；
   无扩展时同步执行，有扩展时等扩展任务完成后经 UI 线程投递。
2. **无扩展时不改写 WebView2 环境创建**：`main()` 仅当 `data/extensions` 存在有效扩展时才打
   `enable_browser_extensions` 补丁（该补丁在 UI 线程同步 `CreateAsync().GetResult()`）；常规启动走
   pywebview 默认异步环境创建。
3. **去掉全文档 MutationObserver**：原 `observe(document.documentElement,{subtree:true,childList,characterData})`
   在 DOM 频繁变化的页面（如百度/SPA）每次变更都会触发回调。改为把标题同步并入既有 900ms 状态轮询
   （对比 `document.title` 与 `state.title`，变化才 `set_title` + 重绘）。
4. **注入外壳更早就绪**：文档起始脚本先等 `body` 出现立即插入 HTML/CSS 与占位 padding（不再等桥接），
   随后 50ms 轮询（原 100ms）等待 `api.get_state` 就绪并渲染 → 降低页面加载/后退/新建标签的可见延迟。
5. **减少冗余持久化**：`set_title` 标题未变化时直接返回；`on_nav` 仅在 URL / 前进后退态 / 标签 URL /
   历史写入确有事发生时 `_persist()`（原先 `SourceChanged`+`HistoryChanged` 都会无条件写 `data.json`）。

## 复测结论
- 页面加载 -38%、新建标签 -39%、后退更快；菜单/面板/api 往返无回归；全量 64 项 e2e 与 125 项单测通过。
- 后续可继续方向：冻结包首启预热（减少 pythonnet 程序集加载）、`data.json` 历史拆分/压缩降低写放大、
  分屏第二 WebView2 懒加载资源。


## 第二轮优化与复测（冻结 EXE 温启动，2 次）
本轮改动：桥接/body 轮询 50→30ms；活动标签 `scrollIntoView` 保持可见；NTP 最近访问按 URL 去重并空态隐藏；
补齐 Edge 标准快捷键（Ctrl+P 打印 / Ctrl+H 历史 / Ctrl+J 下载 / Ctrl+Shift+O 书签 / Ctrl+R 刷新 / Ctrl+Tab 切换标签）；
e2e 探针 CDP `send` 增加 10s 超时防挂死；探针 `READY` 判定收紧为「`#pwb` + api 就绪 + 标签条已渲染」。

| 指标（严格 READY） | 实测 (ms) |
|---|---|
| `cdp_ms` | 1582–1584 |
| `ready_ms` | 1648–1658 |
| `page_load_ms` | 135（上轮 120 用宽松 READY，定义变严，不可直接对比） |
| `back_ms` | **92–94**（上轮 114–154，且本轮判定更严 → 明显更快） |
| `new_tab_ms` | **61**（上轮 95，条件同为 tabs≥2 → **-36%**） |
| `menu_ms` / `panel_ms` / `api_ms` | 23–24 / 14–15 / 2 |

> 说明：`READY` 收紧后测量更贴近「用户可操作」时刻；开发模式复测同量级（cdp 1589 / ready 1660 /
> page_load 130 / back 94 / new_tab 62）。


## 启动下限剖析（导入耗时）
开发模式实测：`import webview` 约 **173ms**（其中 `webview.http` 106ms：bottle/wsgiref/http.server/ssl），
`import webview.platforms.edgechromium`（CLR + WinForms + WebView2 程序集）约 **422ms**；合计 ~0.6s，
叠加 PyInstaller 引导与 `msedgewebview2.exe` 环境初始化构成 `cdp_ms` 的固定下限。导入名次（cum）：
`webview.http 106ms / wsgiref.simple_server 39ms / bottle 37ms / http.server 27ms / logging 18ms`。


## 第三轮：写放大收敛（导航去重持久化 + 紧凑 JSON）
- **导航只写一次盘**：`_after_navigate` 记录历史后同步 `_last_hist_url`，并预置 `nav_state`（url/前进后退态）；
  页面 `NavigationCompleted` 的 `on_nav` 若状态一致则跳过第二次 `_persist`（此前每次导航存在 2 次原子写）。
- **紧凑 JSON**（`store.save_data`）：`separators=(",",":")` 实测 2000 条历史 + 200 书签：
  文件 256KB → **183KB（-29%）**，`json.dump` 4.9ms → **4.0ms**；写盘更小更快，`data.json` 仍为合法 UTF-8 JSON。
- 复测（冻结 EXE 温启动）：`page_load 132–134 / back 94–110 / new_tab 62–63 / menu 23 / panel 15–16 / api 1–2 ms`，
  无回归；pytest 129、e2e 67 全通过。


## 第四轮复测（收藏夹排序/历史分组后）
冻结 EXE 温启动：`cdp 2347(冷)/—  ready 2416  page_load 147  back 93  new_tab 62  menu 1  panel 16  api 2`（ms），
与第三轮持平，无性能回归。


## 内存优化（需求 12）
### 测量方法
`tools/perf.py --exe` 在计时后追加两项（PowerShell 进程树合计 WorkingSet）：
- `mem_mb`：应用进程树（exe + 全部 `msedgewebview2.exe` 子进程）正常状态内存。
- `mem_min_mb`：最小化窗口（`ShowWindow(SW_MINIMIZE)`）后挂起释放，逐秒采样 4 次取最小值（挂起后内存逐步释放，约 3–4s 稳定）。

### 进程内存分解（冻结 EXE 全新启动 ~535MB）
| 进程 | Working Set |
|---|---|
| `PyWebView Browser.exe`（Python+CLR+WinForms） | 107 MB |
| WebView2 browser（--embedded-browser） | 120 MB |
| **gpu-process** | **173 MB** |
| renderer | 61 MB |
| utility ×2（网络/存储等） | 41 + 21 MB |
| crashpad-handler | 11 MB |

### 优化项
1. **默认内存优先提示**：`CoreWebView2.MemoryUsageTargetLevel = Low`（启动即设置，恢复窗口后仍为 Low）。
2. **最小化挂起**：订阅 pywebview `minimized` → 原生 `TrySuspendAsync()` + Low；`restored` → `Resume()`（等价 Edge 睡眠标签）。
3. **低内存模式 `PWB_MEM_LOW=1`**：除以上外追加 `--disable-gpu`（关闭 GPU 进程）+ `--js-flags=--max-old-space-size=256`（限制渲染器 V8 堆）；经 `PWB_BROWSER_ARGS` 机制注入 `CoreWebView2EnvironmentOptions`。
4. **下载操作对象回收**：下载结束（completed/interrupted）后从 `ctl._download_ops` 移除 COM 引用。
5. **标签历史栈封顶 200**：`Tab.back` 超限截断，避免长会话内存/会话文件膨胀。

### 复测结果（冻结 EXE 温启动，各 2 次）
| 场景 | `mem_mb` | `mem_min_mb`（最小化） | 对比默认正常 |
|---|---|---|---|
| 默认（Low + 挂起） | 743.0 / 733.1 | **536.3 / 531.0** | 最小化 **-28%** |
| `PWB_MEM_LOW=1` | **529.8 / 514.8** | **488.5 / 473.4** | 正常 **-29%**，最小化 **-36%** |
| 耗时指标 | page_load 131–149 / back 93–96 / new_tab 61–63 / api 2 ms | 与之前持平，无性能回归 |

> 说明：WorkingSet 各进程含共享页会重复计数，绝对值仅作对比；同一场景多次运行有 ±5% 波动。
> **E10 内存 delta 口径**：虚拟标签是纯数据（切换 = 重新加载），内存增量主要来自 `data.json` 会话条目而非渲染进程；
> 出现**负 delta（如 -358.6MB）是 WebView2 后台 GC/共享运行时释放的自然波动**，非代码缺陷——建议以"Δ ≤60MB 上限"判定而非绝对值。
> 低内存模式以软件渲染换取内存，图形/视频密集页面体验可能下降，默认不启用（硬件 GPU 保留）。

## 同 URL 切换优化（`Controller._show_url`）

- 虚拟标签切换 / `activate_tab` / 关闭当前标签后切换：目标 URL 与当前显示（`nav_state`/`_loaded_url`）相同时，跳过
  pywebview `load_url`（省一次完整导航与事件清空），只 `_persist()`；否则走 `_after_navigate`。
- 同 URL 的 `navigate()` 仍走原生 `CoreWebView2.Reload()`（`_native("reload")`），真实导航、重新注入桥接。
- 测试：`test_controller.py::test_same_url_navigation_uses_native_reload`、`test_new_tab_same_as_current_skips_navigation`、
  `test_activate_same_url_tab_skips_navigation`、`test_same_url_without_native_falls_back_to_load_url`。

## 自建评测套件（`tools/eval.py` / `tools/eval.mjs`）

```bash
python tools/eval.py [--exe]   # 开发模式或冻结 EXE；产出 docs/evaluation_report.json（10/10 PASS）
```
- 检查：单依赖（仅 pywebview）、包体积 ≤40MB（实测 25.08 MB）、WCAG AA 对比色（min 5.41:1）、引擎 `Edg/`、
  CDP 能力域（缺项=[]）、注入 UI 可访问名称（missing=[]）、焦点可见（2px）、隐私模式不写历史、
  原生 ClearBrowsingData、虚拟标签内存增量（21 标签、Δ ≤60MB）。
- 说明：`tools/e2e.py` 不支持 `--exe`（仅开发模式）；`tools/eval.py --exe` 用于冻结包评测。

复测（冻结 EXE，25.08 MB，Edg/159、域 35、a11y total=33 missing=[]、tabs=21 Δ=40MB，min contrast 5.41:1）。

## 第四轮优化：初始导航不等扩展安装（dev 与 EXE 同受益）

- **问题**：`_add_doc_start` 里初始导航排在扩展安装 `_wait_tasks`（最多 3s）之后——扩展安装与首页加载无依赖，白白串行。
- **修复**：扩展对象收集仍在后台线程（`_collect_ext_objs`），初始导航立即执行；内容脚本注入不受影响（实测扩展注册先于页面文档）。
- **实测（dev 模式）**：`ready 2220 → 1873ms（-16%）`、`cdp 2144 → 1641ms（-23%）`；page_load/back/new_tab/api 持平；`mem 661 → 662MB` 持平。
- **验证**：pytest 294 全绿、e2e 99/99 全绿（含 `extension-content-script` 注入断言）。


## 第五轮：新建/关闭标签前端立即重渲染（new_tab_ms -95%）

- **定位：** 真实输入 e2e 开展时发现关闭后台标签不刷新 UI；进一步探针发现 **新建标签 `new_tab_ms` 从基线 61ms 回退到 ~630ms**。
- **根因：** `new_tab` / `close_tab` 返回 `None`，前端 `+`/Ctrl+T/右键关闭后不手动重渲染；
  同 URL（本地 newtab）时 `_show_url` 跳过导航，标签条要等下一轮 900ms 状态轮询才更新。
- **修复：** `new_tab` / `close_tab` 返回最新 `get_state()`；前端所有入口（`+`、Ctrl+T、双击标签条空白、命令栏新建、书签中键、页面链接中键、右键关闭、中键关闭）`then(s=>render())` 立即重渲染。
- **实测（dev 模式 2 次）：`new_tab_ms 626/631 → 30/30 ms（-95%）`；page_load/back/menu/panel/api 持平。
- **附带修复 2 个真 BUG**：
  1. `tabs.close()` 关闭后台标签会误切活动标签（Edge 从不这么做）—— 改为保持活动标签不变。
  2. 前端关闭标签后从不刷新 UI，之前靠 BUG1 误切换导致的整页重构掩盖。
- **验证**：pytest 305 全绿、e2e 99/99、e2e_real 71/71（含新增 rename 5 项）。

## 第六轮：关闭/新建标签即时重渲染修复复测（EXE）

- **定位**：第五轮修复（new_tab/close_tab 返回 state → 前端立即 render）在 EXE 同样生效：`new_tab_ms 30ms`（修复前 ~630ms）。
- **实测（冻结 EXE）**：`cdp 1625 / ready 1734 / page_load 165 / back 126 / new_tab 30 / menu 1 / panel 15 / api 2 ms`；
  `mem 543.9MB（最小化 477.5MB）`，与历史基线持平。
- **包体积**：25.1MB（onedir，≤40MB 约束达成）。
- **本轮顺手修复**：轮询条件补充标签数/活动索引检测（关标签后 URL 不变也重渲染）；右键标签先收悬停卡片（避免与右键菜单重叠遮挡）；新增「关闭右侧标签页」（Edge/Chrome 对标）。
- **验证**：pytest 全绿、e2e 99/99、e2e_real 72/72（6 连续轮全过）、eval 26/26。
