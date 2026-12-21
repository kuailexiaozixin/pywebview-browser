# 评价浏览器的角度和维度有哪些，分别有哪些开源测试集
## —— 针对 kuailexiaozixin/pywebview-browser 的重写版

> **重写口径**：本文件把「浏览器评价维度与开源测试集」这套通用方法论，以 `https://github.com/kuailexiaozixin/pywebview-browser` 为**唯一锚点**重新组织。回答的仍是两个原始问题：①评价浏览器的角度和维度有哪些；②每个维度分别有哪些开源测试集（附仓库地址）。差别在于，每个维度都追加一节「**本项目的落点 / 该不该跑**」，并在末尾给出针对该仓库的评测映射与可复制索引。核验时点 2026-12-21。

---

## 摘要：维度体系要先于测试集，而锚点决定了「哪些测试集不必跑」

**第一，"浏览器的好坏"不是可测量量，而是 14 个不可互相替代的维度。** 引擎能力（标准符合、JS 符合性、运行时性能、响应/应用性能、图形、网络、内存功耗）、产品体验（外壳交互、扩展生态、隐私、无障碍、i18n）、工程生态（CI 回归、安全健壮性、许可证可维护性）三条线上的指标彼此正交甚至冲突。把多维压成单一总分只是决策启发式，不是技术结论。

**第二，三类常被混为一谈的东西必须分开。** ①测试集/基准；②评测平台与结果看板；③兼容性与真实用户数据集。第 2 类不产生新判据，只是第 1 类的运行与展示层；第 3 类根本不是测试，而是"业界实际支持到什么程度"的统计观测。用 caniuse 当测试集、用 wpt.fyi 当基准，是最常见的口径错误。

**第三，锚点一换，大半测试集立刻失去区分度。** `pywebview-browser` 是 **pywebview `edgechromium` 后端 + 系统 Evergreen WebView2 的薄壳**，不自带 Chromium。于是 WPT、test262、JetStream、Speedometer、MotionMark、WebGPU CTS 这些"引擎基准"跑出来反映的是**随 Edge 更新的系统运行时**，不是这个项目的代码；它们只能用来确认"运行时版本没退化"。真正测这个项目的是产品级/外壳维度，以及它自建的 132 pytest + 69 项 CDP 断言 + 9 项性能计时。

**第四，符合性 ≠ 互操作性，基准分 ≠ 体验。** Interop 2025 各家 98–99 而"共同通过"列从 25 升到 95；Octane 退役、SunSpider/Kraken 停更；Speedometer 3 由多厂商联合开发正是为抑制刷分[1][2][3]。

**第五，分发体积小 ≠ 运行时占用小。** 该项目 PyInstaller onedir 24.92 MB 属**分发/磁盘口径**；系统共享运行时省的是下载与磁盘，不省每应用的 Chromium 进程树。上一轮记录的 Wisp「外壳 14 MB + 引擎 226 MB」是**运行时口径**；两者不可直接相减[30][31]。

---

## 第 1 章 方法论总纲：先分清「测什么、怎么测、拿什么比」

### 1.1 三种被测体

| 被测体 | 评的对象 | 适用基准 | 本项目属于 |
|---|---|---|---|
| **引擎/内核级**（Blink+V8、Gecko+SpiderMonkey、WebKit+JSC） | 渲染与脚本流水线本身 | WPT、test262、Speedometer、MotionMark、JetStream、WebGPU CTS | ❌ 引擎由 Edge 提供 |
| **完整浏览器产品级**（Chrome/Edge/Firefox/Safari） | 引擎 + 外壳 + 扩展生态 + 隐私默认项 + 更新通道 | 上述基准 + 产品级自建 | ⚠️ 介于两者之间 |
| **薄壳/宿主级**（WebView2 / WKWebView / Electron / Tauri 壳） | 外壳代码 + 集成方式 + 策略配置 | **增量口径**：同机、同 WebView2 版本下，A 壳 vs 纯净宿主 vs 对照浏览器 | ✅ **本项目** |

pywebview 自述是 *a lightweight native webview wrapper*，冻结应用不捆绑 GUI 工具包或渲染器、依赖系统组件，故 exe 体积小巧[38]；微软的 WebView2 简介同样把 WebView 放在"网站/PWA → 混合应用 → 本机应用"光谱的中间，并列出常青分布、已修复版本分布、增量采用三项[39]。这两份文档一起定义了本项目的被测体边界：**引擎是外部共享运行时，被测体其实是外壳与集成方式。**

### 1.2 三类资料的角色划分（贯穿全文）

| 类别 | 角色 | 典型成员 | 能回答 | 不能回答 |
|---|---|---|---|---|
| 测试集 / 基准 | 产生判定与分数 | WPT、test262、Speedometer 3、MotionMark、JetStream 2.2、WebGPU CTS、WebGL conformance、axe-core、badssl.com、privacy-test-pages | 某项能力过没过、分数多少 | 真实用户体感、市场支持度 |
| 评测平台 / 看板 | 运行、聚合、展示 | wpt.fyi、Interop 仪表盘、Perfherder、WebPageTest、sitespeed.io/Browsertime、Lighthouse、AreWeFastYet | 趋势、跨版本回归、可复现运行 | 不产生新判据 |
| 兼容性与 UX 数据集 | 统计观测 | MDN BCD、caniuse、HTTP Archive、CrUX、webstatus.dev | 业界支持到哪、真实用户多快 | 不是测试，不能当通过率 |

### 1.3 口径六要素

任何一次评测必须同时交代：①引擎/产品版本与通道（Stable/Beta/Nightly/STP；**本项目是随 Edge 更新的 Evergreen，须写明运行时版本**）；②是否禁用扩展、无痕、实验特性；③硬件（CPU/GPU/内存）、OS、电源策略；④网络条件（有线/限速/代理/DNS）；⑤预热次数与统计次数、中位数还是几何均值；⑥缓存与 Cookie 状态（冷/热缓存）。缺一项，两次跑分差异无法归因。

### 1.4 本项目的锚点事实（后文每章都会回指）

| 字段 | 核验值 |
|---|---|
| 仓库 | https://github.com/kuailexiaozixin/pywebview-browser |
| 版本 / 许可 | `0.2.0`（2026-12-21）/ **MIT** |
| 依赖 | 仅 `pywebview`（BSD-3-Clause）+ Python ≥3.10 标准库 |
| 平台 / 内核 | Windows + WebView2（Edge 159 同源 Chromium，Evergreen，不随包）[27] |
| 代码规模 | `src/pwbrowser/` 10 模块约 2,274 行；`tests/` 8 文件约 1,476 行；合计约 3,791 行 |
| 分发 | PyInstaller onedir **24.92 MB**（`docs/packaging.md` 另一轮为 24.85 MB），NSIS 逐用户安装[31] |
| 自建验证 | 132 pytest、69 项 CDP 端到端断言（failed=0）、30 张截图、9 项 CDP 计时、CI 40 MB 体积阈值[27][35] |
| 星数 | **未查到**（API 限流），不作估算 |

> 顺带说明：官方 Edge DevTools 文档源码在 `MicrosoftDocs/edge-developer` 的 `microsoft-edge/devtools/` 目录（活跃，Latest commit 27368c6 · Dec 10, 2026），其中 `protocol/` 仅 1 篇 Edge DevTools Protocol 主文档，中文由 Learn 本地化流水线生成、不在 GitHub[40]。它与本项目的 `PWB_CDP_PORT` 属不同层面的东西，不要混为一谈。

---

## 第 2 章 三类「开源测试集」的辨析：别把看板和数据集当考试

用户问"分别有哪些开源测试集"，最容易踩的就是把下面三类都算进去。

### 2.1 真正的测试集 / 基准（会产出判定）

判据：**存在可执行的用例或负载，能产出 pass/fail 或分数，且源码/用例数据可获取**。本报告主表收录 55 行、去重后 43 个 GitHub 仓库与 8 个非 GitHub 地址，分六族：

- 符合性族：WPT、test262、WebGL conformance、WebGPU CTS、WPT WebDriver、WPT 安全/a11y/i18n/网络子目录
- 性能族：JetStream、ARES-6、SunSpider、Kraken、Octane、Speedometer、MotionMark、WebXPRT
- 审计族：Lighthouse、axe-core、pa11y
- 端点/数据真值族：badssl.com、privacy-test-pages、PrivacyTests.org、EasyList、uAssets、adblock-rust、Codec Support Dataset
- fuzz 基础设施族：ClusterFuzz、OSS-Fuzz、domato、Fuzzilli、funfuzz、grizzly/FuzzManager（**严格说是"找 bug 的基础设施"，不是基准**）
- 协议定义族：`ChromeDevTools/devtools-protocol`（pdl/JSON/TS 定义，**产出的是规格而非判定**）

### 2.2 评测平台与结果看板（不产出新判据）

`wpt.fyi`、Interop 仪表盘、Perfherder、WebPageTest、Browsertime/sitespeed.io、AreWeFastYet、webstatus.dev、Lighthouse（兼审计工具）。它们的价值是**把第 1 类的运行标准化、聚合、可复现**，但不能自己发明判据。例如 wpt.fyi 的通过率来自 WPT，Interop 列来自 WPT 焦点区的"全浏览器同通过"计数[2]。

### 2.3 兼容性与现场数据集（是观测，不是考试）

MDN BCD、caniuse、HTTP Archive、CrUX。用 BCD/caniuse 回答"某特性在目标版本能不能用"；用 wpt.fyi/Interop 回答"实现质量与一致性如何"；用 CrUX/HTTP Archive 回答"真实世界跑成什么样"。三者相加才构成兼容性结论。Lighthouse 官方文档与社区一致建议：实验室分与 CrUX 现场数据冲突时以 CrUX 为准、用 Lighthouse 定位原因[14]。

> **对本项目的意义**：`docs/edge-parity.md` 那份"Edge 功能对齐矩阵"本质是**第 3 类 + 人工判定**，不是跑分；而 `tools/e2e.py` 的 69 项断言是**自建测试集**（第 1 类，但不在公共开源测试集里）。评这个项目时，两者要分开署名。

---

## 第 3 章 维度一：Web 标准符合性与互操作性

**这是唯一有"官方答案"的维度。** 定义：对 HTML、CSS、DOM、Web API、URL、编码、事件等规范的实现与规范文本的一致程度，以及跨实现行为的一致程度。为什么重要：它是所有其它维度的地基，符合性不足直接表现为站点破坏、需要 polyfill 与 UA 嗅探。

**可量化指标**：WPT 文件级/子测试级通过率（两者口径不同）、Interop 联合评分、reftest 像素比对差异、testharness 断言失败数、Acid3 的 0–100（历史）。

### 开源测试集详解

| 名称 | 仓库 / 地址 | 维护方 | 许可 | 状态 | 类型与指标 | 运行方式 | 局限 |
|---|---|---|---|---|---|---|---|
| **web-platform-tests (WPT)** | https://github.com/web-platform-tests/wpt | WPT 社区（Apple/Google/Mozilla/Igalia/Bocoup） | 混合（Apache-2.0 与 BSD/MPL，按目录核对） | 极高活跃，每日大量 PR，三引擎源码树均有 vendored 副本[5] | 符合性测试；testharness.js、reftest、testdriver、WD 子集；覆盖几乎全部 Web 平台面 | `./wpt run chrome\|firefox\|webkit [路径]`（需 Python + 浏览器宿主）；或 `wpt serve`；或 wpt.live 单测 | 用例质量不均，部分"照着某实现写"；reftest 像素容差可能掩盖渲染差异；对 commit 敏感 |
| **wpt.fyi** | https://github.com/web-platform-tests/wpt.fyi （看板 https://wpt.fyi ） | WPT 项目 | Apache-2.0（仓库级） | 活跃 | **结果看板**，按 browser[-version[-os]] 查通过率与趋势 | 网页 / API | 不产生新判据 |
| **Interop** | https://github.com/web-platform-tests/interop （看板 https://wpt.fyi/interop-2025 ） | Apple/Bocoup/Google/Igalia/Microsoft/Mozilla | 以仓库为准 | 活跃（2026 已启动，20 焦点区 + 4 调查区）[1][6] | 联合改进项目 + 计分口径；Interop 列 = 所有浏览器同时通过的测试百分比 | 年度滚动，看板读取 | 非焦点区不计分；明确排除"在标准场地争论特性该不该有"[7] |
| **Acid3** | https://www.webstandards.org/action/acid3/ | Web Standards Project | 未查到 | 停更 / 历史 | 演示型，100 子测 + 渲染比对 + 平滑度速度项 | 浏览器打开 | 官方自述"得 100 分不等于通过 Acid3"[4] |
| HTML5test 类 | 非开源、非规范驱动、评分主观 | — | — | — | 仅历史提及，**不入主表** | — | — |

**易刷分程度**：低（但 Interop 焦点区存在"为分补测"动机）。**测的是引擎。**

**口径陷阱**：①pass rate 必须声明 file 级还是 subtest 级——一个文件含 10 条断言挂 1 条，file 级算 1 失败，subtest 级算 9 通过 1 失败；②`*-tentative.html` 对应规范未定稿，不代表稳定标准；③必须锁定 WPT commit 或写明日期。

### 本项目的落点

**不必跑。** 引擎是系统 Evergreen WebView2（README 自述 Edge 159 同源 Chromium），版本由 Edge 更新而非项目掌控[27]。跑 WPT 只能确认运行时没退化，对"这个外壳好不好"没有区分度。Interop 2025 的"分数好但行为不一致"（CSS Anchor Positioning、Navigation API）归因于**测试缺失**与**测试与规范矛盾**[1]，这类裂隙同样落在 Edge 引擎层，与本项目的注入式外壳无关。若确实要做"版本没退化"的确认，锁定 WPT commit 跑一次即可，并在报告里注明"仅作运行时体检"。

---

## 第 4 章 维度二：JavaScript 引擎符合性

**唯一有"官方试卷"的子维度，应与 JS 性能彻底切开。** 定义：对 ECMA-262（语言）、ECMA-402（Intl）、ECMA-404（JSON）可观察行为的符合程度。为什么重要：JS 语义偏差最隐蔽也最致命，往往只在精度、原型链、时序、Unicode 等极端边界暴露。

**可量化指标**：test262 通过率（按 strict/non-strict、features、ECMA 版本分档）、失败用例的特性分布、features.txt 覆盖度。

| 名称 | 仓库 | 维护方 / 许可 | 状态 | 类型与指标 | 运行 | 局限 |
|---|---|---|---|---|---|---|
| **test262** | https://github.com/tc39/test262 | TC39（Ecma 国际）/ 见仓库 LICENSE | 活跃，2025-05 已超 50,000 个测试文件，覆盖 ECMA-414 套件大部分伪代码算法与文法产生式[8] | 官方符合性测试（ECMA TR/104） | 需 runner，官方不绑定实现；各引擎自带 runner（V8/JSC/SpiderMonkey 均在 CI 内跑） | 不测性能、不测 DOM/Web API、不覆盖宿主 API；用例对规范草案有滞后 |
| **test262-harness** | https://github.com/tc39/test262-harness | TC39 社区 / 以仓库为准 | 活跃 | Node runner[9] | `npm` 后指向 test262 目录 | 测 JS 引擎，不对完整浏览器 |
| **test262-harness-py** | https://github.com/test262-utils/test262-harness-py | 社区 | 活跃 | Python runner | 同上 | 同上 |
| **test262-web-runner** | https://bakkot.github.io/test262-web-runner/ | 社区 | 活跃 | 浏览器内 runner | 网页打开 | 同上 |

**口径陷阱**：①strict 与 non-strict 分别计数，合并会虚高；②`features.txt` 里 Stage 3/4 提案用例失败不应计入"规范不符合"；③Intl（ECMA-402）结果依赖 ICU/CLDR 版本，跨浏览器比较要锁定数据包版本，否则测的是数据而非引擎。

### 本项目的落点

**不必跑，且项目也没有引擎级构建可跑。** 它不编译 V8，只是通过 pywebview 调用系统 WebView2；连 `d8` shell 都没有。这条维度在评测报告里应直接标"**引擎维度，随 Edge 运行时**"，而不是留空或给个猜测分数。项目自己的 132 pytest 测的是 `url.py` 规范化、`store.py` 原子写、`tabs.py` 状态机、`extensions.py` 发现逻辑这类**纯 Python 逻辑**，与 ECMA-262 符合性完全不是一回事[28]。

---

## 第 5 章 维度三：JS/DOM 运行时性能（微基准族）

**这一族测"引擎执行代码的快慢"，不是"页面好不好用"，二者相关性有限。** 定义：纯计算、JIT 优化、GC、启动与稳态执行、Wasm 执行的吞吐与延迟。它是引擎团队的主要回归信号，也最容易拿来做营销。

**可量化指标**：JetStream 分数（几何均值，越大越好）、SunSpider/Kraken 毫秒（越小越好）、Octane 分数（已退役）、ARES-6 分数、V8 自家基准得分。

| 测试集 | 仓库 | 维护方 | 类型 | 状态 | 核心指标 | 局限 |
|---|---|---|---|---|---|---|
| **JetStream 2 / 2.2** | https://github.com/WebKit/JetStream （官网 browserbench.org/JetStream2.0；树内副本 https://github.com/WebKit/WebKit/tree/main/PerformanceTests/JetStream2 ） | WebKit | JS+Wasm 综合基准 | 活跃（2.2 修了定时器分辨率 0 与任务队列竞态） | 64 子项几何均值；单项等权综合 startup/worst/average 三态[10] | 含 SunSpider/Octane/ARES-6/Web Tooling 老代码，代表性受年代限制；版本间分数不可比 |
| **ARES-6** | https://github.com/WebKit/WebKit/tree/main/PerformanceTests/ARES-6 （独立镜像 https://github.com/bmeurer/ARES-6 ） | WebKit | 长期运行 JS 基准 | 低活跃 | 分数（200 迭代 × 10 样本，首迭代/最差/几何均值等权） | 子项少、偏 JIT 优化路径 |
| **SunSpider** | https://github.com/WebKit/WebKit/tree/main/PerformanceTests/SunSpider | WebKit | 微基准 | 停更 / 历史 | 毫秒 | 不能代表现代负载，易过拟合 |
| **Kraken** | https://github.com/mozilla/krakenbenchmark.mozilla.org （镜像 https://github.com/mozilla-it/krakenbenchmark.mozilla.org ） | Mozilla | 微基准 | 停更（仓库自述 DEPRECATED - NOT MAINTAINED） | 毫秒，基于 SunSpider harness | 同上；上游 hg 源 hg.mozilla.org/projects/kraken/[26] |
| **Octane 2** | https://github.com/chromium/octane （WebKit 树内副本 `PerformanceTests/Octane`） | Google | 微基准 | **退役/EOL** | 分数 | 官方停止维护，因其优化已不产生真实收益；只可做历史曲线 |
| **V8 基准** | https://chromium.googlesource.com/v8/v8/+/main/test/ | Google | 引擎内测 | 活跃 | 内部指标 | 强绑定 V8，需 v8 构建，跨引擎不可跑 |
| **AreWeFastYet** | https://arewefastyet.com/ | 社区 | **结果看板** | 低活跃 | 跨引擎历史分数 | 非测试集 |

**运行方式共性**：大多可直接用浏览器打开 index.html（JetStream 另提供 `cli.js`/`wasm-cli.js` 对 d8、SpiderMonkey shell 跑）。依赖极低，这也正是它们被滥用的原因。

**易刷分程度：高（本族最大方法论缺陷）**。代码形态固定、热点集中，引擎可为特定循环模式专门优化而不改善真实站点。JetStream 2 的设计本身已承认这点——用几何均值 + 等权 + 三态稀释单点过拟合，并声明"对某基准的激进专门优化可能拖慢另一基准"[10]。

> **仓库地址核验说明**：BrowserBench 系列官方源码**并不在一个 `browserbench` GitHub 组织下**。上述地址已用 GitHub API / codeload 逐一复核：`WebKit/JetStream`、`WebKit/MotionMark`、`WebKit/Speedometer`、`chromium/octane`（192 stars）、`mozilla/krakenbenchmark.mozilla.org` 与 `WebKit/WebKit` 的 `PerformanceTests/` 子目录（含 `SunSpider`、`ARES-6`、`Octane`、`Speedometer`、`Speedometer2.1`、`JetStream`、`JetStream2`、`MotionMark`、`Intl`、`LaunchTime` 等）。`browserbench.org` 是托管站点而非 GitHub 组织；本轮已剔除 6 个不存在的 `browserbench/*` 组织式地址[25][26]。

### 本项目的落点

**不必跑。** JetStream 的分数会几乎完全由系统 WebView2 的 V8 决定，换一个同样基于 pywebview 的壳分数不变，因此**区分度为零**。这条维度在评测表里应标"引擎维度（随 Edge）"并留空，而不是填一个从别处抄来的 Chromium 分数。真正能区分这类薄壳的是第 8 章（内存/启动）与第 18 章（产品外壳）——项目自建的 `tools/perf.py --exe` 正是走这条路线[30]。

---

## 第 6 章 维度四：页面响应与真实应用性能

**与用户体感相关性最高的一族。** 定义：处理用户交互、渲染更新、加载与滚动的端到端响应能力。

**可量化指标**：Speedometer 分数（runs/min）、MotionMark 分数（复杂度拐点）、WebXPRT 各项分、Lighthouse Performance 0–100、CWV（LCP/INP/CLS/Speed Index）。

| 名称 | 仓库 / 地址 | 维护方 / 许可 | 状态 | 类型与指标 | 运行 | 关键局限 |
|---|---|---|---|---|---|---|
| **Speedometer 3.x** | https://github.com/WebKit/Speedometer | Apple/Google/Mozilla/Intel 等联合 / 以仓库为准 | 活跃（3.0 于 2024-03） | 应用级响应基准，几何均值分数；同步段测在 rAF 回调、异步段测在第二个 rAF 里排的 0ms 定时器，把渲染工作纳入计时；负载含 Canvas/SVG 图表、CodeMirror、TipTap、Next.js/Nuxt.js 新闻阅读，TodoMVC 框架版本按 HTTP Archive 选取[3][11] | 浏览器打开，或 `npm` / `cli.js` 无头跑 | 仍是固定应用集合，框架版本会过时；跨机不可直接比 |
| **MotionMark 1.3.x** | https://github.com/WebKit/MotionMark | WebKit/BrowserBench | 活跃（1.3.1） | 图形吞吐；以帧率拐点（分段线性回归变点）为分数，几何均值 + bootstrap 置信区间；Small/Medium/Large 三档 | 浏览器打开 | Safari 在 120Hz 屏上 rAF 仍按 60Hz 触发，其他浏览器按 120Hz，系统性影响结果；要求桌面全屏、关自动休眠[12] |
| **WebXPRT 4** | https://www.webxprt.org/ | Principled Technologies / **非标准开源**（源码可看但保留衍生作品控制权[13]） | 活跃 | 跨场景综合基准（照片增强、AI、文档、数据） | 网页 / 本地部署 | 引用分数须注明许可证限制、不可自行改名发布衍生版 |
| **Lighthouse** | https://github.com/GoogleChrome/lighthouse | Google / Apache-2.0 | 活跃 | **审计工具**：Performance/Accessibility/Best Practices/SEO/PWA 五类；Performance 由 FCP 10% + LCP 25% + TBT 30% + CLS 25% + SI 10% 加权，其余为审计项通过率 | `npx lighthouse <url> --output=json\|html`，或 DevTools 面板 / PSI | **实验室数据**、模拟节流与冷缓存；90 分不代表现场体验，与 CrUX 冲突时以 CrUX 为准[14] |
| **WebPageTest** | https://github.com/catchpoint/WebPageTest | Catchpoint / 以仓库为准 | 活跃 | 评测平台；瀑布图、TTFB、Speed Index、LCP、视觉进度 | 可自建私有实例 | 不产生新判据；多地点/多次数需固定 |
| **Browsertime** | https://github.com/sitespeedio/browsertime | sitespeed.io / Apache-2.0 | 活跃（26.x） | 测量引擎，sitespeed.io 核心；页面加载、资源时序、交互脚本、WebPageReplay 回放、视频与 Speed Index[22] | CLI / Docker | 依赖浏览器驱动；口径需固定 |
| **sitespeed.io** | https://github.com/sitespeedio/sitespeed.io | sitespeed.io | 活跃 | 评测平台，趋势与页面指标 | Docker / npm | 同上 |

### 本项目的落点

**通用基准仅作"运行时体检"，真正该看的是自建 CDP 计时。** Speedometer/Lighthouse 分数主要反映 WebView2 里的 Chromium；但项目自带的 `tools/perf.py` + `tools/perf.mjs` 测的恰好是**外壳自己的延迟**（在全新隔离数据目录 + 本机回环测试站点上经 CDP 计时）[30]：

| 指标 | 实测（冻结 EXE，温启动） |
|---|---|
| `cdp_ms` | 1,582–1,584 ms（冷启动可到 2,347–2,376） |
| `ready_ms` | 1,648–1,658 ms（= cdp + 70–100 ms 外壳就绪） |
| `page_load_ms` | 120–147 ms（优化前 181–193，-38%） |
| `new_tab_ms` | 61–63 ms（优化前 153–155，-39%） |
| `back_ms` | 92–110 ms（优化前 157–167） |
| `menu_ms` / `panel_ms` / `api_ms` | 0–24 / 14–19 / 1–2 ms |

启动下限剖析很诚实：`import webview` ~173 ms（其中 `webview.http` 106 ms），`import webview.platforms.edgechromium` ~422 ms（CLR + WinForms + WebView2 程序集），叠加 PyInstaller 引导与 `msedgewebview2.exe` 环境初始化构成 `cdp_ms` 固定下限——**这部分不是项目代码能优化的**，正是口径六要素里"运行时底噪"的具体化[30]。四轮复测还给了优化项清单：初始导航改原生 `core.Navigate`、无扩展时不改写环境创建、去掉全文档 MutationObserver（标题同步并入 900ms 轮询）、导航去重持久化 + 紧凑 JSON（2000 条历史 256 KB → 183 KB，写盘 4.9 → 4.0 ms）。

> **这正是"基准分数 ≠ 用户体验"的正面样本**：通用基准给不出 `new_tab_ms` 这种产品级数字，只有自建脚本能。

---

## 第 7 章 维度五：图形、GPU 与渲染/编解码

**正确做法是"符合性 + 性能"两条腿，且必须记录 GPU 与驱动指纹。** 定义：2D/3D 图形 API 的正确性与吞吐、媒体编解码与容器格式支持、字体与图像解码。为什么重要：GPU 栈是浏览器崩溃与跨设备差异最大的子系统。

**可量化指标**：CTS 通过/失败用例数与失败分类、MotionMark 分数、帧时间与掉帧率、`canPlayType`/`isConfigSupported` 矩阵、图像解码耗时与内存。

| 测试集 | 仓库 | 类型 / 维护方 | 许可 / 状态 | 运行要点 | 局限 |
|---|---|---|---|---|---|
| **WebGL conformance** | https://github.com/KhronosGroup/WebGL （`conformance-suites/`、`sdk/tests/`） | 符合性 / Khronos | MIT，活跃 | `git clone --recursive`；`serve_localhost.py` 或官方 live 套件 | 侧重 API 语义与边界，不测性能；驱动差异导致同机不同 GPU 结果不同 |
| **WebGPU CTS** | https://github.com/gpuweb/cts | 符合性 / W3C GPU for the Web CG | 活跃 | TypeScript + Yarn：`yarn install && npx grunt pre`；`grunt serve` → `localhost:8080/standalone/`；可 `out-wpt/` 导出为 WPT 的 `webgpu/`；Chromium 侧 `run_gpu_integration_test.py webgpu_cts` | 体量大、对 GPU/驱动/后端（Vulkan/Metal/DX12）敏感；无头与软件光栅结果不可比 |
| **MotionMark** | https://github.com/WebKit/MotionMark | 图形性能 / BrowserBench | 活跃 | 见第 6 章 | 仅覆盖 Canvas/CSS/SVG，不覆盖 WebGL/WebGPU 计算 |
| **WebCodecs 相关 WPT** | WPT 内 `webcodecs/`、`media-source/`、`webm/` 等目录 | 符合性 / WPT | 活跃 | 随 WPT 跑 | 覆盖 API 语义，不测真实设备编解码器能力 |
| **Codec Support Dataset** | https://doi.org/10.5281/zenodo.19187466 | 真实世界数据集 / 社区 | 活跃（2026 更新） | 查 Parquet/CSV，2,434,549,264 行编解码测试[15] | 源自单一站点用户群，存在选择偏差 |

**口径陷阱**：①必须记录 GPU 型号、驱动版本、是否硬件加速、是否远程桌面/虚拟机；②WebGPU 不同后端的失败项不可合并统计；③图像格式（AVIF/WebP/JPEG XL）评测应区分解码支持/编码支持/内存占用，三者常不对称。

### 本项目的落点

**符合性/性能基准不必跑；但"原生能力是否真的工作"该用行为断言测。** 项目把截图（`CapturePreviewAsync(Png, MemoryStream)`）、打印（`ShowPrintUI`）、PDF（`PrintToPdfAsync`）、MHTML（`CallDevToolsProtocolMethodAsync("Page.captureSnapshot", '{"format":"mhtml"}')`）、分屏（UI 线程内创建第二个 WebView2、`Dock=Right`、独立 UDF `data/EBWebView_split`）都做成了**外壳功能**而非引擎能力[28][33]。`report.json` 里对应 `page-screenshot`、`save-pdf`、`save-mhtml`、`split-second-view`/`split-closed` 等断言[35]。这类"功能在不在、产物落盘没有"属于产品级行为断言，比跑一遍 WebGL CTS 更能说明这个壳的质量；但**GPU 与驱动指纹仍须记录**，否则截图/分屏的失败无法归因。

---

## 第 8 章 维度六：网络协议与加载

**坑在于"你测的是浏览器还是网络"。** 定义：HTTP/1.1、HTTP/2、HTTP/3/QUIC、TLS 握手与证书校验、缓存语义、Service Worker/PWA 离线、预连接与预加载的实现正确性及性能。

**可量化指标**：协议版本协商成功率、握手时延、连接复用率、缓存命中率、SW 生命周期事件序列正确性、TLS 用例的接受/拒绝是否正确。

| 名称 | 仓库 / 地址 | 类型 / 维护方 | 许可 / 状态 | 覆盖与运行 | 局限 |
|---|---|---|---|---|---|
| **WPT 网络子目录** | https://github.com/web-platform-tests/wpt （`fetch/`、`xhr/`、`service-workers/`、`cookies/`、`http/`、`tls/`、`websockets/`、`webtransport/`、`resource-timing/`） | 符合性 / WPT | 混合，活跃 | 唯一能同时覆盖缓存语义 + SW + Fetch + 证书 + 协议的成套用例；跑法同 WPT | 引擎维度 |
| **badssl.com** | https://github.com/chromium/badssl.com （站点 https://badssl.com ） | 故意配错的 TLS 端点集合 / Chromium 社区（含 Mozilla 贡献） | Apache-2.0，活跃 | 过期、自签、弱算法（RC4/SHA1）、缺 SAN、无效 SCT、HSTS、混合内容；直接访问子域或本地 Docker + `make serve`（需信任测试 CA） | **在线外部依赖、无 SLA、证书可能变动**，不宜作 CI 唯一真源；离线应自建 fork 或容器化[16] |
| **WebPageTest** | https://github.com/catchpoint/WebPageTest | 评测平台 / Catchpoint | 以仓库为准 | 瀑布图、TTFB、Speed Index、LCP、视频与视觉进度 | 不产生新判据 |
| **sitespeed.io** | https://github.com/sitespeedio/sitespeed.io | 评测平台 | 活跃 | 页面指标、趋势 | 同上 |
| **Browsertime** | https://github.com/sitespeedio/browsertime | 测量引擎 | Apache-2.0，活跃 | WebPageReplay 离线回放、资源时序 | 口径需固定 |

**口径陷阱**：①TLS/证书测试不要在生产信任库里装 badssl 测试根 CA；②HTTP/3 评测需确认 QUIC 未被中间设备降级，分别报告首次连接与 0-RTT 复用；③SW 用例有状态残留，每轮之间须清站点数据或开全新 profile。

### 本项目的落点

**引擎语义不必跑，外壳的网络行为该用自建断言测。** 项目有两处自己的网络层，值得用 badssl 类端点 + WPT SW 子项做行为核对：
- **本地 NTP**：`startpage.py` 用 `ThreadingHTTPServer(("127.0.0.1", 0), Handler)` 起回环随机端口，`pwb://newtab` 别名由 `Controller._target()` 映射；会话持久层只存逻辑别名以免端口漂移[28][33]。这是"离线可用"的实现基础，不是引擎能力。
- **下载钩子**：`DownloadStarting` 在 pywebview 自带保存框处理器**之后**运行读 `ResultFilePath`，再订阅 `BytesReceivedChanged`/`StateChanged` 更新进度，暂停/继续/取消经 UI 线程调 `op.Pause()/Resume()/Cancel()`；进度只更新内存、状态变化才落盘[28]。

`report.json` 里已有 `downloads-panel`、`nav-link-sync`、`nav-back-native`、`blank-opens-new-tab`、`window-open-new-tab`、`same-url-nav-keeps-bridge` 等断言，覆盖导航与外链拦截的产品行为[35]；**缺的是 TLS 错误判定与 Service Worker 专项**。另有一个安全相关设置：`webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"]=False`，避免 `target=_blank`/`window.open` 逃逸到系统浏览器[29]。

---

## 第 9 章 维度七：内存、启动与功耗

**"薄壳浏览器"最关心、也最缺统一开源基准的维度。** 定义：进程内存占用（私有/共享/提交量）、冷启动与热启动耗时、标签打开延迟、后台标签冻结与唤醒、CPU 占用与能耗。

**可量化指标**：冷启动到可交互毫秒、打开 N 个标签后的进程树内存（工作集/私有字节）、单标签增量、后台标签 5 分钟后回收比例、冻结标签唤醒延迟、单位时间能耗。

| 工具链 | 仓库 / 地址 | 类型 | 能力 | 局限 |
|---|---|---|---|---|
| **Chromium Catapult / Telemetry** | https://github.com/catapult-project/catapult | 性能测量框架 | 跨平台启动浏览器、导航、经 CDP 取数据、Web Page Replay 可重复回放、TBMv2/TBMv3(Perfetto) trace 度量 | 面向 Chromium 开发者，学习曲线陡；非 Chromium 浏览器不可直接跑 |
| **Mozilla Perfherder / Raptor / Talos** | https://perfherder.mozilla.org/ （源码在 mozilla-central `testing/raptor/` 与 https://github.com/mozilla-mobile ） | 回归看板 + 驱动 | 同版本多次回归检测 | 适合回归而非跨产品对比 |
| **Browsertime / sitespeed.io** | 见第 8 章 | 测量引擎 | 采 CPU、内存、布局与绘制时序，跨浏览器可比 | 口径需固定 |
| **自测脚本口径（强烈建议）** | — | — | CDP `Performance.getMetrics`、`Memory`、`Runtime.evaluate` 取 `performance.measureUserAgentSpecificMemory()`（需跨域隔离）；Windows 用 ETW/Process Explorer 取进程树私有字节；启动用 `--trace-startup` 或 `chrome://tracing` 的 Startup 段 | 需自己写，无现成开源基准 |

**口径陷阱（本维度最容易出假结论）**：①**共享常青运行时的内存归属**——`msedgewebview2.exe` 多进程被多个应用共用，把全部进程树算到某一个薄壳头上是高估、只算外壳工作集是低估，正确做法是给「仅外壳 / 外壳+共享运行时 / 独立对照浏览器」三个数；②"冷启动"要区分进程是否已常驻（Edge 预启动后 WebView2 首窗极快，但不是你的壳的功劳）；③后台标签挂起策略各家不同（超时、是否冻结定时器与网络），先声明策略再报数。

### 本项目的落点

**这是它最大的评测空白，也是最值得补的一项。** 项目已有 9 项 CDP 计时（第 6 章），但 **docs 里没有任何内存数字**：没有进程树私有字节、没有每标签增量、没有后台标签回收比例。而它恰恰是"虚拟标签（切换 = 重新加载）"架构[27]——这种设计对内存的影响与真实多标签浏览器完全不同，必须实测才能下结论。

对照前面几轮的口径：median-browser 做后台标签超时挂起（默认 5 分钟，可选 1/5/15/30）、限制渲染进程、OneTab 一键收起；Akauan 做闲置标签冻结 + 遮挡时停止绘制；Wisp 自测「外壳 14 MB + 引擎 226 MB」[30][37]。**pywebview-browser 没有这类治理功能**（`docs/edge-parity.md` 未列），因此预期"每标签增量"会明显、且叠加一份 Python 运行时（python313.dll 5.87 MB + libcrypto/libssl 9.0 MB 在磁盘上，运行时另计）[31]。

补测方案见第 20 章：1/5/20 个固定离线页面、完整进程树（python.exe + 所有 `msedgewebview2.exe`）、三点对比（仅外壳 / 外壳+共享运行时 / 纯净 pywebview 宿主）、切走 5 分钟与切回延迟。这是把第 9 章口径落到这个项目最直接的动作。

---

## 第 10 章 维度八：安全与健壮性

**要分开"策略正确性"与"内存安全"。** 定义：安全策略（CSP、混合内容、Referrer-Policy、权限策略、CORP/COOP/COEP、SRI、HSTS）的实现正确性；进程隔离与沙箱强度；解析与 JIT 层对恶意输入的健壮性。

**可量化指标**：WPT 安全子目录通过率、badssl 判定正确率、CSP 违规上报完整度、fuzz 的崩溃数/唯一崩溃数/代码覆盖率、ASAN/UBSAN/MSAN 报告数。CVE 计数是**产出统计**不是能力指标。

| 工具 | 仓库 | 维护方 / 许可 | 定位 | 备注 |
|---|---|---|---|---|
| **WPT 安全子目录** | https://github.com/web-platform-tests/wpt （`content-security-policy/`、`mixed-content/`、`referrer-policy/`、`permissions-policy/`、`trusted-types/`、`fetch/metadata/`、`html/cross-origin-embedder-policy/`） | WPT | 策略符合性测试 | 跑法同 WPT；测引擎 |
| **badssl.com** | https://github.com/chromium/badssl.com | Chromium / Apache-2.0 | TLS 与证书错误处理的真值集 | 见第 8 章 |
| **ClusterFuzz** | https://github.com/google/clusterfuzz | Google / Apache-2.0 | 可扩展 fuzz 基础设施 | 支持 libFuzzer/AFL/AFL++/Honggfuzz，崩溃去重、自动提单、bisect；v2.6.0（2023-02）[17] |
| **OSS-Fuzz** | https://github.com/google/oss-fuzz | Google / Apache-2.0 | 开源项目持续 fuzz | Skia、libwebp 等浏览器组件大量在此 |
| **domato** | https://github.com/google/domato | Google / Apache-2.0 | HTML/DOM 语法 fuzz 生成器 | 生成式，配合覆盖率反馈 |
| **Fuzzilli** | https://github.com/googleprojectzero/fuzzilli | Google Project Zero / Apache-2.0 | JS 引擎 JIT fuzz | 生成语义有效的 JS，专打 JIT |
| **jsfunfuzz** | https://github.com/MozillaSecurity/funfuzz | Mozilla Security / MPL 2.0 | JS 引擎 fuzz | SpiderMonkey 传统主力 |
| **grizzly / FuzzManager** | https://github.com/MozillaSecurity/grizzly 、https://github.com/MozillaSecurity/FuzzManager | Mozilla Security / MPL 2.0 | 浏览器 fuzz 框架与用例管理 | 支持多浏览器、崩溃归约 |

**口径陷阱**：①"跑了多久 fuzz"比"发现多少崩溃"更有意义，须同时报 CPU 时与覆盖率；②CVE 数量与代码规模、披露策略强相关，跨产品比较基本无效；③沙箱强度无法用开源测试集量化，只能看架构文档与平台安全公告。

### 本项目的落点

**WPT 安全子目录与 fuzz 工具测的是引擎，不必跑；该评的是它自己的 js_api 攻击面。** `docs/skill-audit.md` 明确承认一条结构性风险：**pywebview 的 `window.pywebview.api` 对任意加载页面可见可调，无 origin 隔离**，而注入式外壳又必须让任意页面能调 api[29]。项目的收敛对策是：

- 危险方法参数白名单：`open_in_folder(path)` 只允许数据目录、系统下载目录及已记录下载所在目录（`test_open_in_folder_allowlist`）；`remove_extension(name)` 正则校验防路径穿越（`test_remove_extension_safe`）；
- 不暴露 `evaluate_js`/`run_js`（`_` 前缀方法自动隐藏）；
- `url.normalize_url` 拒绝 `javascript:`/`data:`/`vbscript:`；
- 扩展目录限定、下载目录从注册表取真实路径并回退 `~/Downloads`。

这比 dsurf 那种「不向任何视图暴露 Tauri IPC、只有私有 `https://dsurf.localhost` 视图能调单一 `/api`」的架构**攻击面更宽**[37]。因此本报告的建议是：不要跑 ClusterFuzz，而是**做一次 js_api 暴露面审计**（枚举所有 api 方法、逐个标注参数来源与可达路径、用恶意页面做越权尝试），并把结果写进口径卡。另外 `PWB_CDP_PORT` 是 opt-in 环境变量，未做 loopback + token + Host/Origin 校验 + 审批门，长期开着有本地端口风险[33]——CDP 官方也明确它不是公开且受支持的稳定 API[21]。

---

## 第 11 章 维度九：隐私与反追踪

**根本困难是"保护强度"与"站点破坏率"是一对需要同时报告的量。** 定义：跟踪器阻断能力、指纹可辨识度、存储分区、Cookie 策略、权限提示、WebRTC 本地地址泄露、GPC/DNT 信号。

**可量化指标**：被拦截的跟踪请求占比、指纹熵/唯一性比特数、跨站存储是否隔离、WebRTC 是否泄露内网 IP、GPC 是否正确发送、breakage 报告数。

| 名称 | 仓库 / 地址 | 维护方 / 许可 | 状态 | 覆盖与运行 | 局限 |
|---|---|---|---|---|---|
| **DuckDuckGo Privacy Test Pages** | https://github.com/duckduckgo/privacy-test-pages （live https://privacy-test-pages.site ） | DuckDuckGo / 见 LICENSE.md | 活跃 | tracker blocking、storage partitioning、fireproofing、autofill、script injection、CNAME cloaking、ad attribution；多套测试域名模拟一三方关系，结果可下载 JSON[18] | 不接受外部新增页面贡献（只收 bug）；对 localhost 有特例，部分用例需真实域名与 HTTPS |
| **PrivacyTests.org** | https://github.com/arthuredelstein/privacytests.org | 社区 | 活跃 | 可自动化脚本，`node test --browser=firefox --out=out.json`；指纹抗性、站点间分区逐项 pass/fail | 支持 Mac/Linux/iOS/Android，Windows 覆盖有限 |
| **WPT 隐私相关** | WPT 内 `storage-access-api/`、`permissions/`、`cookie-store/`、`client-hints/`、`private-click-measurement/` | WPT | 活跃 | 跑法同 WPT | 引擎维度 |
| **uAssets** | https://github.com/uBlockOrigin/uAssets | uBlock Origin | 活跃 | 过滤规则 + breakage 集 | 规则数据集，非通用拦截率基准 |
| **EasyList** | https://github.com/easylist/easylist | EasyList | 活跃 | ABP 兼容规则数据集 | 同上 |
| **adblock-rust 测试数据** | https://github.com/brave/adblock-rust | Brave | 活跃 | 规则解析与匹配单测数据 | 项目自身单测，非通用基准 |

**口径陷阱**：①"拦截率高"≠"体验好"，必须同时给 breakage 数；②指纹测试页多用自身实现估算唯一性，不同页面结论常冲突；③启用严格模式、开启扩展、登录状态都会改变结果，须固定。另需注意：用商店扩展规则集做产品评测要核对各自许可证与再分发条款。

### 本项目的落点

**这是第二个明确空白，且最好量化。** `docs/edge-parity.md` 的对齐矩阵把**广告拦截标 ❌**、侧边栏/账户同步/密码库/自动更新也标 ❌[32]；项目实现的隐私能力是：隐私模式（不写历史 + 徽章 + 隐藏收藏夹栏）、开启/关闭时 `Profile.ClearBrowsingDataAsync` 清 `Cookies|DiskCache|AllDomStorage|IndexedDb|ServiceWorkers|CacheStorage`、UA 设置[28][33]。

因此用 `privacy-test-pages` 逐项跑出 JSON，预期是**跟踪器拦截率接近 0**——这正好量化它与 Meridian（Brave 引擎）、Wisp（汇编规则匹配）、Apage（子串索引 ABP 兼容引擎）的差距[37]。同时用 EasyList + uAssets 自建"应拦截/不应拦截"URL 清单报拦截率与 breakage。注意项目已有 `privacy-badge` e2e 断言，但那只验证"徽章出现"，不验证"是否真的阻断"。

---

## 第 12 章 维度十：无障碍（a11y）

**自动化能覆盖的比例最清楚的一个维度。** 定义：对 WCAG/Section 508/EN 301 549/ARIA 的符合程度，以及浏览器自身 UI 与内核对辅助技术的可访问性。

**可量化指标**：violations 数（critical/serious/moderate/minor）、按 WCAG 成功准则映射的失败项、incomplete 项数、WPT a11y 子测试通过率。

| 名称 | 仓库 | 维护方 / 许可 | 状态 | 覆盖与运行 | 局限 |
|---|---|---|---|---|---|
| **axe-core** | https://github.com/dequelabs/axe-core | Deque / MIT | 活跃（4.x，约 90 条规则） | `npm i axe-core` → `axe.run()` 返回 violations/incomplete/inapplicable/passes；覆盖 WCAG 2.0/2.1/2.2 的 A/AA/AAA、Section 508、best-practice | 官方明确平均只能自动发现约 **57%** 的 WCAG 问题[19]；**测的是页面 a11y，不是浏览器 a11y** |
| **WPT a11y 子目录** | WPT 内 `accname/`、`aria/`、`a11y/`、`html-aam/` | WPT | 活跃 | 可访问名称计算、ARIA 反射、无障碍树实现正确性；Interop 2024 把 Accessibility 列为焦点区，Apple 曾牵头新增 1,100+ 子测试[1] | 测内核，需要引擎构建 |
| **pa11y** | https://github.com/pa11y/pa11y | pa11y | 活跃 | CLI 批量审计包装（底层可用 axe/htmlcs），适合 CI 多 URL | 同 axe 的自动化上限 |
| WAVE / Accessibility Insights | 工具，非开源测试集 | — | — | Windows 下评浏览器自身 UI 可用 UIA 树检查 | 作交叉验证 |

**口径陷阱**：①"0 violations" ≠ 无障碍，alt 文本是否有意义、阅读顺序、焦点逻辑须人工；②对比度计算对字体渲染与系统缩放敏感，跨 OS 比较会漂移；③评浏览器要把"内核 a11y（WPT accname/aria）"与"外壳 UI a11y（自建 UIA 检查）"分开报告。

### 本项目的落点

**第三个空白，但对它尤其值得做。** 它的整个外壳都是**注入式 HTML/CSS/JS**（`ui.py` 生成工具栏、标签条、面板、查找栏、右键菜单、悬停卡片），这意味着外壳 UI 的 a11y 恰好是 axe-core 能直接测的对象——比评原生 Win32 UI 更容易。CHANGELOG 里已有「accessible action buttons（`title`/`aria-label`）」一条，且其初衷是**服务 CDP 自动化选择器**而非无障碍[34]：`docs/skill-audit.md` 第 34 条明确写"e2e 选择器避免'第一个按钮'式脆弱定位……按 `title`/`aria-label` 精确选择，功能按钮的可访问性属性同时服务于自动化"[29]。

建议：对 `pwb://newtab` 与注入外壳跑一次 `axe-core`，报 violations 分级与 incomplete 数；再单独做一次 Windows UIA 树检查评浏览器自身 UI。WPT accname/aria 属引擎维度，不必跑。

---

## 第 13 章 维度十一：扩展 / API / 自动化兼容（含 CDP）

**核心风险不是"不支持"，而是"支持的是将要变的接口"。** 定义：WebExtension API 覆盖度与行为一致性、MV2/MV3 差异、自动化协议（WebDriver BiDi、CDP）的实现完整性与稳定性。

**可量化指标**：WebExtension API 用例通过率、扩展示例可运行数、WebDriver WPT 通过率、CDP domain/command 覆盖数与差异项、Playwright/Puppeteer 套件通过率。

| 名称 | 仓库 | 维护方 / 许可 | 状态 | 类型与运行 | 局限 |
|---|---|---|---|---|---|
| **MDN webextensions-examples** | https://github.com/mdn/webextensions-examples | MDN/Mozilla / MPL 2.0（以仓库为准） | 活跃 | 示例集合（非测试集），`web-ext run` 临时加载，手工烟雾测试 | 以 Firefox Nightly 为准，部分示例有域/页限制，默认不在隐私浏览窗口运行[20] |
| **web-ext** | https://github.com/mozilla/web-ext | Mozilla | 活跃 | 扩展开发/运行/打包工具，可参与 CI | 非测试集 |
| **WPT WebDriver 子集** | https://github.com/web-platform-tests/wpt （`webdriver/`、`webdriver/tests/`） | WPT | 活跃 | 唯一"协议层符合性"套件（经典 + BiDi） | 引擎/驱动维度 |
| **devtools-protocol** | https://github.com/ChromeDevTools/devtools-protocol | Chrome DevTools | 活跃（**非稳定 API**） | CDP 的 `.pdl` 镜像与 `json/`、`types/`（`protocol.d.ts`、`protocol-mapping.d.ts`、`protocol-tests-proxy-api.d.ts`），每日从 Chromium 生成并发布 npm 包 | **产出规格而非判定，不验证浏览器行为**；官方明确 CDP 不是公开且受支持的稳定 API、不保证向后兼容，第三方应改用 Puppeteer/ChromeDriver；真源在 Chromium/V8 的 `browser_protocol.pdl`、`js_protocol.pdl`，亦可从 `localhost:9222/json/protocol` 取当前 schema[21] |
| **Playwright** | https://github.com/microsoft/playwright | Microsoft / Apache-2.0 | 活跃 | 三引擎大规模测试套件 | 通过率可作自动化兼容性代理，但测的是库 |
| **Puppeteer** | https://github.com/puppeteer/puppeteer | Google | 活跃 | 自带测试套件 | 同上 |

**口径陷阱**：①**把 CDP 版本当稳定接口做产品依赖，是薄壳浏览器最大的长期维护风险**；②MV3 行为差异（service worker 生命周期、规则集限制）在不同引擎实现不一致，须分别记录；③"能装上"与"功能正常"是两件事，需要行为级用例。

### 本项目的落点

**这是它最强、也最该被评测的一维。** 前面几轮的结论曾是「WebView2 只有 BYO 解包扩展、那批迷你浏览器实际都没做」「pywebview 做不了浏览器级功能」「CDP 有开关但缺成品」——**这个仓库把三件事同时做掉了**[27][28]：

1. **原生扩展**：子类化 `edgechromium.WebView2` 重写 `EnsureCoreWebView2Async`，在 `env is None` 时以 `Options{AreBrowserExtensionsEnabled=True}` 调 `CoreWebView2Environment.CreateAsync` 再交回基类；`webview.start(private_mode=False, storage_path=...)` 用持久 Profile；UI 线程内 `Profile.AddBrowserExtensionAsync(dir)` 逐项加载；原生 `EnableAsync(bool)` 启停 + 自持久化 `extensions_disabled`；移除用正则校验防路径穿越。README 明确"**不支持 Chrome 商店一键安装 / CRX3 签名校验**"，与微软官方 BYO 口径一致，不像 SimpleBrowser/dsurf 那样存在自述冲突[29][36]。
2. **CDP**：`PWB_CDP_PORT=9333` → `webview.settings['REMOTE_DEBUGGING_PORT']`；`tools/e2e.py` + `tools/e2e.mjs` 用 Node 24 原生 WebSocket 连 `/json/list` 的 `webSocketDebuggerUrl`，`Runtime.evaluate` 断言、`Page.captureScreenshot` 落盘；`tools/perf.py`/`perf.mjs` 做计时；`docs/browser-automation.md` 明确 CDP **够不到原生保存对话框、系统托盘、`os.startfile` 打开目录**等宿主行为，用 pytest 与 `smoke.py` 兜底[33]。
3. **可复现断言**：`docs/images/report.json` 实测 **69 项、failed=0**，含 `extension-content-script`、`extension-disabled`/`extension-reenabled`、`extensions-manager`、`same-url-nav-keeps-bridge`、`blank-opens-new-tab`、`window-open-new-tab`、`save-mhtml`、`zoom-applied` 等[35]。

**仍缺的评测**：把 `localhost:9333/json/protocol` 的 domain 清单与 `ChromeDevTools/devtools-protocol` 的 `pdl/`、JSON 做差分；用 `mdn/webextensions-examples` 做烟雾测试，明确"MV3 声明式内容脚本可用、`chrome.*` 特权 API 与商店签名不可用"的边界。项目文档自己记的 CDP 非稳定 API 风险、`--remote-allow-origins=*` 硬约束、js_api 攻击面，都应写进口径卡[29][33]。

---

## 第 14 章 维度十二：国际化、文本、字体与输入

**最容易被忽略、又最容易在真实用户身上爆雷的维度。** 定义：文字方向与排版（bidi、vertical writing）、断行与断词、字形与字体回退、emoji 呈现、输入法与组合文本、日期数字格式化（Intl/ICU/CLDR）。

**可量化指标**：WPT i18n 子测试通过率、W3C i18n 测试页通过项、文本度量差异、Intl 输出与 CLDR 期望一致性、emoji 序列支持矩阵。

| 名称 | 地址 | 类型 / 维护方 | 覆盖 | 口径 |
|---|---|---|---|---|
| **WPT i18n 相关目录** | https://github.com/web-platform-tests/wpt （`css/css-text/`、`css/css-writing-modes/`、`css/css-ruby/`、`html/rendering/`、`intl402/`） | 符合性 / WPT | 与 test262 的 ECMA-402 有交集 | 跑法同 WPT，测引擎 |
| **W3C i18n Tests** | https://www.w3.org/International/i18n-tests | 测试与结果页 / W3C i18n WG | 分"文本方向、字形与字符、标点与行内、行与段"四类仓库；部分用例不测符合性而是探索 UA 行为差异[24] | 许可/仓库细节以页面为准 |
| **ICU** | https://github.com/unicode-org/icu | 数据集合 / Unicode | 决定 Intl 行为 | 比较 Intl 结果前须锁定 |
| **CLDR** | https://github.com/unicode-org/cldr | 数据集合 / Unicode | 本地化数据 | 须同时报 ICU 与 CLDR 版本 |
| emoji 测试页 | Unicode 官方及各家渲染对照页 | 人工核对 | emoji 序列支持 | 非开源测试集 |

**口径陷阱**：①文本渲染差异很大一部分来自系统字体与字体回退配置，而非浏览器本身；②断行/换行点差异受语言包与字典影响；③Intl 结果必须同时报 ICU 与 CLDR 版本。

### 本项目的落点

**引擎维度不必跑；外壳的中文与编码处理值得记一笔但无需基准。** 项目是中文界面（工具栏中文悬停提示、自绘圆角弹窗、主菜单），`data.json` 用紧凑 UTF-8 JSON（`separators=(",",":")`）[30]；UA 可配置；书签导入导出用标准库 `html.parser` 解析 Netscape Bookmark HTML 的嵌套 DL 与实体，按 URL 去重合并[33]。这些属于产品级数据互通，用功能断言（项目已有 `bookmark-export`/`bookmark-import`/`bookmark-imported-listed` 等 e2e）比跑 i18n 测试集更贴切[35]。

---

## 第 15 章 维度十三：兼容性与特性覆盖数据（非测试集，但几乎人人拿来当评分）

**这一类是"观测"，不是"考试"；把它当考试用，就会得出"浏览器分数"这种伪结论。**

| 数据集 | 地址 | 维护方 / 许可 | 类型 | 核心用途 | 不能做什么 |
|---|---|---|---|---|---|
| **MDN BCD** | https://github.com/mdn/browser-compat-data | MDN（Mozilla）/ CC0（以仓库为准） | 兼容性数据集 | 以 `api.AbortController` 等路径查支持版本；驱动 MDN 兼容性表格，并构建 npm 包供编程访问[23] | 不是通过率；不含实现质量与行为一致性 |
| **caniuse** | https://github.com/Fyrd/caniuse （npm `caniuse-db`） | Alexis Deveria / CC-BY-4.0 | 兼容性数据集 | 特性支持矩阵 + 全球/地区使用率 | 使用率是统计估计，非精确测量；更新有滞后 |
| **wpt.fyi** | https://wpt.fyi 、https://github.com/web-platform-tests/wpt.fyi | WPT 项目 / Apache-2.0 | 结果看板 + API | 查各引擎 WPT 通过率与历史 | 不产生新判据 |
| **Interop 仪表盘** | https://wpt.fyi/interop-2025 | Interop 联合 | 计分看板 | 年度焦点区互操作进度 | 只覆盖焦点区 |
| **webstatus.dev** | https://webstatus.dev | Google 等 | 特性状态看板 | Baseline 新近可用特性列表 | 与 WPT 分数是两套口径 |
| **HTTP Archive** | https://httparchive.org | HTTP Archive 社区 | 真实页面语料库 | 技术采用率、页面体重趋势；Speedometer 3 用它选框架版本[3] | 抓取样本偏差，非全量 |
| **CrUX** | https://developer.chrome.com/docs/crux | Google / 数据使用条款 | 真实用户 UX 数据集 | LCP/INP/CLS/FCP 现场分布 | 仅 Chrome 用户；与实验室分数不可互换 |

**正确用法**：用 BCD/caniuse 回答"某特性在目标版本范围能不能用"；用 wpt.fyi/Interop 回答"实现质量与一致性如何"；用 CrUX/HTTP Archive 回答"真实世界跑成什么样"。三者相加才构成兼容性结论。

### 本项目的落点

**别用 BCD/caniuse 给这个项目打分。** 它不控制引擎版本，"特性支持率"由用户机器上的 Edge 决定；同一份 0.2.0 在两台机器上可能对应不同 Chromium。正确做法是在口径卡里写"**引擎版本：系统 Evergreen WebView2，随 Edge 更新，项目不可控**"，把 BCD/caniuse 只用于查"某个待实现的外壳功能所依赖的 Web API 在目标 WebView2 版本上是否可用"。

---

## 第 16 章 维度十四：产品级 / 外壳体验维度（无统一基准，须自建）

**这是"迷你浏览器"最该看、却最没有现成测试集的一维。** 定义：分发与磁盘体积、冷启动体感、多标签管理与分屏、后台标签内存治理、密码库与凭据保护、同步与备份、用户脚本与广告过滤、DevTools/CDP 可用性、扩展生态接入、许可证与可维护性。

**为什么没有统一开源基准**：高度依赖产品形态（多窗口、分屏、侧边栏、标签组）、平台（Windows DPAPI、Keychain、KWallet）、分发方式（商店包、绿色版、winget）与商业模式，标准化成本高于收益。可行做法是"**标准测试集 + 自建脚本**"的拼装。

### 可执行评测清单（10 项，每项给数值 + 口径 + 复现命令）

1. **体积与分发**：安装包字节数、解压后占用、增量更新包大小、依赖运行时是否外置。`du -sh`、`7z l`、MSIX/NSIS 清单。
2. **启动**：冷启动（进程全新）与热启动（进程常驻）到首帧、到可交互；`chrome://tracing`/ETW 或高精度计时；**分别报"外壳启动"与"首个页面可交互"**。
3. **多标签与内存治理**：打开 1/5/20/50 个固定离线页面，测进程树私有字节、每标签增量、切走 5 分钟后回收比例、切回恢复延迟；`performance.measureUserAgentSpecificMemory()` + 系统计数器。
4. **后台标签挂起策略**：冻结超时、是否被冻结、冻结后定时器与网络行为、唤醒耗时；WPT `page-lifecycle`/`background-fetch` 用例 + 自建计时页。
5. **密码库与凭据**：是否用系统凭据存储（DPAPI/Credential Manager、Keychain、Secret Service）、是否可导出、主密码与加密方案、是否明文落盘；**审计项而非跑分**。
6. **同步与备份**：同步数据项清单、冲突策略、备份格式可读性、是否可离线迁移；手工用例矩阵。
7. **广告过滤与用户脚本**：规则集来源与许可证、过滤引擎、MV3 `declarativeNetRequest` 规则上限与代价、注入点；privacy-test-pages + 自建"应拦截/不应拦截"URL 清单，报拦截率与 breakage 数。
8. **DevTools/CDP**：暴露的 domain 清单与 `localhost:9222/json/protocol` 对比、DevTools 前端版本、远程调试、扩展调试能力；用 `devtools-protocol` 的 pdl/JSON 做差分[21]。
9. **扩展生态**：兼容类型（MV2/MV3）、可用商店、侧载方式、BYO 解包扩展加载路径与签名校验；`web-ext` + 扩展示例集烟雾测试[20]。
10. **许可证与可维护性**：依赖许可证清单（含 WebView2 Runtime、Evergreen SDK、Chromium 补丁）、构建可复现性、上游合并成本；`syft`/`cyclonedx` 生成 SBOM 后人工核对兼容性。

**对外发布评分榜的最小诚实做法**：明示每一项是实测、引用还是主观判定；给版本号与日期；给复现命令；不要把主观体验项伪装成客观分数。

### 本项目的落点

**它把这份清单自己实现了一大半。** 三层验证：

```bash
pip install pywebview pytest pyinstaller
python -m pytest              # 132 用例（纯逻辑，stub 替换窗口对象）
python tools/e2e.py           # 69 项 CDP 端到端断言 + 30 张界面截图 + report.json
python tools/perf.py --exe    # 冻结 EXE，全新隔离数据目录 + 9 项 CDP 计时
build.cmd                     # PyInstaller onedir
```

CI 里还有 `node --check` 检查生成的注入 JS 语法，以及 `if ($size -gt 40) { throw }` 的体积回归阈值[34]。`docs/images/report.json` 的 69 项断言覆盖工具栏注入、扩展内容脚本（`data-pwb-ext=1`）、favicon 同步、三面板、查找栏、深色、垂直标签、收藏夹栏、书签导入导出与编辑、标签右键与分组、悬停卡片、下载面板、截图/PDF/MHTML、扩展启停、快捷键、隐私徽章、缩放、重开标签、分屏、原生导航、`_blank`/`window.open`、`same-url-nav-keeps-bridge`、书签重排等，**failed=0**[35]。

**体积解剖**（24.85 MB，另一轮 24.92 MB）：python313.dll 5.87 / exe 5.04 / libcrypto+libssl 9.0 / base_library.zip 1.34 / unicodedata 0.67 / WebView2 Core.dll 0.62 / msvcp140 0.55 MB；裁剪靠 `excludes`（cryptography -9.9 MB、decimal/lzma/bz2/xml/pydoc -1.2 MB）、过滤 `Python.Runtime.xml`、清 dist 残留；并记录了两次**回退**（删 win-arm64 加载器触发 `interop_dll_path` FileNotFoundError；排 `unicodedata` 会让 bottle 导入失败）。Evergreen 不随包，改 Fixed Version 自述代价约 +150 MB[31][36]。

**仍未实现亦未测**：侧边栏、账户同步、密码库、广告拦截、自动更新/在线更新；分屏第二视图已注入外壳（CSS+HTML，桥接仍单窗口）；翻译靠 Bing `translatetheweb.com` 代理而非内置 API；虚拟标签切换 = 重新加载、页内 JS 状态不保留[27][32]。这几项落在清单第 3、5、6、7 项。

---

## 第 17 章 主表：维度 × 测试集全字段（55 行）

> 状态为 2026-12 快照；许可证标"以仓库为准"表示未逐文件核对，不应据此做合规决策；stars 未标注即不提供。

| 维度 | 名称 | 仓库 URL | 类型 | 维护方 | 许可 | 状态 | 核心指标 | 适用对象 |
|---|---|---|---|---|---|---|---|---|
| 标准符合 | web-platform-tests | https://github.com/web-platform-tests/wpt | 符合性测试 | WPT 社区 | 混合，以仓库为准 | 活跃 | file/subtest pass rate | 引擎、完整浏览器 |
| 标准符合 | wpt.fyi | https://github.com/web-platform-tests/wpt.fyi | 结果看板 | WPT 项目 | Apache-2.0（仓库级） | 活跃 | 跨版本/跨浏览器通过率 | 全部 |
| 标准符合 | Interop | https://github.com/web-platform-tests/interop | 联合计分 | Apple/Google/Mozilla/Igalia/Bocoup/MS | 以仓库为准 | 活跃（2026 已启动） | Interop 列（全浏览器同通过%） | 引擎 |
| 标准符合 | Acid3 | https://www.webstandards.org/action/acid3/ | 演示型符合性 | WaSP | 未查到 | 停更/历史 | 0–100（≠通过） | 引擎 |
| JS 符合性 | test262 | https://github.com/tc39/test262 | 官方符合性 | TC39 | 以仓库 LICENSE 为准 | 活跃（>5 万用例） | 通过率（strict/非 strict） | JS 引擎 |
| JS 符合性 | test262-harness | https://github.com/tc39/test262-harness | runner | TC39 社区 | 以仓库为准 | 活跃 | — | JS 引擎 |
| JS 符合性 | test262-harness-py | https://github.com/test262-utils/test262-harness-py | runner | 社区 | 以仓库为准 | 活跃 | — | JS 引擎 |
| JS/DOM 性能 | JetStream 2.x | https://github.com/WebKit/JetStream | JS+Wasm 基准 | WebKit 等 | 以仓库为准 | 活跃 | 几何均值分数 | 引擎、产品 |
| JS/DOM 性能 | ARES-6 | https://github.com/WebKit/WebKit/tree/main/PerformanceTests/ARES-6 | JS 基准 | WebKit | 以仓库为准 | 低活跃 | 分数 | 引擎 |
| JS/DOM 性能 | SunSpider | https://github.com/WebKit/WebKit/tree/main/PerformanceTests/SunSpider | 微基准 | WebKit | 以仓库为准 | 停更 | 毫秒 | 历史对照 |
| JS/DOM 性能 | Kraken | https://github.com/mozilla/krakenbenchmark.mozilla.org | 微基准 | Mozilla | 以仓库为准 | 停更 | 毫秒 | 历史对照 |
| JS/DOM 性能 | Octane | https://github.com/chromium/octane | 微基准 | Google | 以仓库为准 | EOL/退役 | 分数 | 历史对照 |
| JS/DOM 性能 | AreWeFastYet | https://arewefastyet.com | 看板 | 社区 | — | 低活跃 | 跨引擎历史分 | 引擎 |
| 响应/应用性能 | Speedometer | https://github.com/WebKit/Speedometer | 应用响应基准 | WebKit/Google/Mozilla/Intel 等 | 以仓库为准 | 活跃（3.x） | runs/min 几何均值 | 引擎、产品 |
| 响应/应用性能 | WebXPRT | https://www.webxprt.org | 综合基准 | Principled Technologies | **源码可见但非标准开源**[13] | 活跃 | 各场景分数 | 产品 |
| 响应/应用性能 | Lighthouse | https://github.com/GoogleChrome/lighthouse | 审计工具 | Google | Apache-2.0 | 活跃 | 5 类评分（Perf 加权） | 页面/产品 |
| 响应/应用性能 | WebPageTest | https://github.com/catchpoint/WebPageTest | 评测平台 | Catchpoint | 以仓库为准 | 活跃 | Speed Index/LCP/瀑布 | 产品 |
| 响应/应用性能 | Browsertime | https://github.com/sitespeedio/browsertime | 测量引擎 | sitespeed.io | Apache-2.0 | 活跃（26.x） | 时序/视觉指标 | 产品、薄壳 |
| 图形/GPU | WebGL conformance | https://github.com/KhronosGroup/WebGL | 符合性 | Khronos | MIT | 活跃 | 通过/失败用例 | 引擎 |
| 图形/GPU | WebGPU CTS | https://github.com/gpuweb/cts | 符合性 | W3C GPU for the Web CG | 以仓库为准 | 活跃 | 通过/失败用例 | 引擎 |
| 图形/GPU | MotionMark | https://github.com/WebKit/MotionMark | 图形性能 | BrowserBench | 以仓库为准 | 活跃（1.3.x） | 复杂度拐点分数 | 引擎、产品 |
| 图形/编解码 | Codec Support Dataset | https://doi.org/10.5281/zenodo.19187466 | 真实数据集 | 社区 | 以 Zenodo 页面为准 | 活跃 | 编解码支持率 | 产品 |
| 网络/加载 | WPT(fetch/sw/cookies/tls…) | https://github.com/web-platform-tests/wpt | 符合性 | WPT | 混合 | 活跃 | 通过率 | 引擎 |
| 网络/加载 | badssl.com | https://github.com/chromium/badssl.com | 错误 TLS 端点集 | Chromium（含 Mozilla 贡献） | Apache-2.0 | 活跃 | 判定正确率 | 引擎、产品、客户端 |
| 网络/加载 | sitespeed.io | https://github.com/sitespeedio/sitespeed.io | 评测平台 | sitespeed.io | 以仓库为准 | 活跃 | 页面指标、趋势 | 产品 |
| 内存/启动/功耗 | Catapult/Telemetry | https://github.com/catapult-project/catapult | 测量框架 | Chromium | 以仓库为准 | 活跃（TBMv3/Perfetto 演进中） | 内存、启动、trace 指标 | Chromium 系 |
| 内存/启动/功耗 | Perfherder/Raptor | https://perfherder.mozilla.org | 回归看板+驱动 | Mozilla | MPL（以仓库为准） | 活跃 | 回归差值 | Gecko、通用 |
| 安全/健壮 | WPT 安全子目录 | https://github.com/web-platform-tests/wpt | 符合性 | WPT | 混合 | 活跃 | 通过率 | 引擎 |
| 安全/健壮 | ClusterFuzz | https://github.com/google/clusterfuzz | fuzz 基础设施 | Google | Apache-2.0 | 活跃（v2.6.0 2023-02） | 崩溃/覆盖率 | 引擎、组件 |
| 安全/健壮 | OSS-Fuzz | https://github.com/google/oss-fuzz | 持续 fuzz | Google | Apache-2.0 | 活跃 | 崩溃/覆盖率 | 组件 |
| 安全/健壮 | domato | https://github.com/google/domato | 生成式 fuzz | Google | Apache-2.0 | 低活跃 | 崩溃数 | 引擎 |
| 安全/健壮 | Fuzzilli | https://github.com/googleprojectzero/fuzzilli | JIT fuzz | Google Project Zero | Apache-2.0 | 活跃 | 崩溃/覆盖率 | JS 引擎 |
| 安全/健壮 | funfuzz/jsfunfuzz | https://github.com/MozillaSecurity/funfuzz | JS fuzz | Mozilla Security | MPL 2.0 | 活跃 | 崩溃数 | JS 引擎 |
| 安全/健壮 | grizzly / FuzzManager | https://github.com/MozillaSecurity/grizzly | 浏览器 fuzz 框架 | Mozilla Security | MPL 2.0 | 活跃 | 崩溃归约 | 引擎、产品 |
| 隐私/反追踪 | Privacy Test Pages | https://github.com/duckduckgo/privacy-test-pages | 测试页集合 | DuckDuckGo | 以 LICENSE.md 为准 | 活跃 | 逐项 pass/fail、JSON | 产品、扩展 |
| 隐私/反追踪 | PrivacyTests.org | https://github.com/arthuredelstein/privacytests.org | 可自动化脚本 | 社区 | 以仓库为准 | 活跃 | 指纹抗性/分区 | 产品 |
| 隐私/反追踪 | uAssets | https://github.com/uBlockOrigin/uAssets | 规则+breakage 集 | uBlock Origin | 以仓库为准 | 活跃 | 拦截/破坏 | 过滤器、产品 |
| 隐私/反追踪 | EasyList | https://github.com/easylist/easylist | 规则数据集 | EasyList | 以仓库为准 | 活跃 | — | 过滤器 |
| 隐私/反追踪 | adblock-rust | https://github.com/brave/adblock-rust | 单测数据+引擎 | Brave | 以仓库为准 | 活跃 | 规则匹配 | 过滤器 |
| 无障碍 | axe-core | https://github.com/dequelabs/axe-core | 审计引擎 | Deque | MIT | 活跃 | violations 数/分级 | 页面（内核 a11y 用 WPT） |
| 无障碍 | pa11y | https://github.com/pa11y/pa11y | CLI 审计包装 | pa11y | 以仓库为准 | 活跃 | violations | 页面 |
| 无障碍 | WPT(accname/aria/a11y) | https://github.com/web-platform-tests/wpt | 符合性 | WPT | 混合 | 活跃 | 通过率 | 内核 |
| 扩展/自动化 | webextensions-examples | https://github.com/mdn/webextensions-examples | 示例集 | MDN | MPL 2.0（以仓库为准） | 活跃 | 可运行数 | 扩展宿主 |
| 扩展/自动化 | web-ext | https://github.com/mozilla/web-ext | 开发/运行工具 | Mozilla | 以仓库为准 | 活跃 | — | 扩展宿主 |
| 扩展/自动化 | WPT WebDriver | https://github.com/web-platform-tests/wpt | 协议符合性 | WPT | 混合 | 活跃 | 通过率 | 自动化层 |
| 扩展/自动化 | devtools-protocol | https://github.com/ChromeDevTools/devtools-protocol | 协议定义镜像+类型 | Chrome DevTools | 以仓库为准 | 活跃（非稳定 API） | domain/命令差异 | CDP 客户端、薄壳 |
| 扩展/自动化 | Playwright | https://github.com/microsoft/playwright | 自动化库+三引擎测试 | Microsoft | Apache-2.0 | 活跃 | 套件通过率 | 产品、薄壳 |
| 扩展/自动化 | Puppeteer | https://github.com/puppeteer/puppeteer | 自动化库+测试 | Google | Apache-2.0 | 活跃 | 套件通过率 | 产品 |
| i18n/文本 | WPT(css-text/writing-modes/intl402) | https://github.com/web-platform-tests/wpt | 符合性 | WPT | 混合 | 活跃 | 通过率 | 引擎 |
| i18n/文本 | W3C i18n Tests | https://www.w3.org/International/i18n-tests | 测试与结果页 | W3C i18n WG | 以页面为准 | 低活跃 | 通过项 | 引擎 |
| i18n/文本 | ICU / CLDR | https://github.com/unicode-org/icu 、https://github.com/unicode-org/cldr | 数据集合 | Unicode | ICU/CLDR 许可 | 活跃 | 版本对齐 | Intl 行为基准 |
| 兼容数据 | MDN BCD | https://github.com/mdn/browser-compat-data | 数据集 | MDN | CC0（以仓库为准） | 活跃 | 支持版本查询 | 全部（非测试） |
| 兼容数据 | caniuse | https://github.com/Fyrd/caniuse | 数据集 | Alexis Deveria | CC-BY-4.0 | 活跃 | 支持率、使用率 | 全部（非测试） |
| 兼容数据 | HTTP Archive | https://httparchive.org | 语料库 | HTTP Archive | — | 活跃 | 技术采用率 | 生态分析 |
| 兼容数据 | CrUX | https://developer.chrome.com/docs/crux | 现场数据集 | Google | 数据条款 | 活跃 | CWV 现场分布 | 真实体验 |

主表共 **55 行**（WPT 在多维度复用）；去重后 **51 个唯一地址**，其中 **43 个 GitHub 仓库**与 8 个官网/看板/数据集地址，全部见第 22 章索引。

---

## 第 18 章 深度分析一：分数为什么不等于体验

**基准的"半衰期"是硬事实。** Octane 已退役、SunSpider/Kraken 停更、csswg-test 并入 WPT、Acid3 的 100 分从来不等于"通过"[4]。用它们做当下结论会系统性失焦。`GoogleChrome/developer.chrome.com`（Chrome DevTools 文档源码仓）**已于 2023-11-07 停止合并更新、2024-03-14 最后提交**，当前站点迁到内部系统，中文是 AI 运行时翻译而非仓库里的本地化文档[41]——文档仓库尚且会归档，基准工具更不例外。

**联合治理是对刷分的制度性回应。** Speedometer 3 由 Apple/Google/Mozilla/Intel 等联合开发，按 HTTP Archive 数据选框架版本，并首次把渲染工作纳入计时[3][11]；Interop 则把 WPT 焦点区的"全浏览器同通过"作为共同目标[2]。两者都说明：**单一厂商能优化分数，优化不了体验**。

**符合性与互操作性的裂隙有具体成因。** Interop 2025 收官时 Chrome 99 / Edge 98 / Firefox 99 / Safari 98（Firefox 从年初 46 升到 99），而"所有浏览器同时通过"的 Interop 列从 25 升到 95；再往前，Interop 2024 预览版总体互操作 97、稳定版 95[1][2][6]。Mozilla 记录了 CSS Anchor Positioning 与 Navigation API 上"测试分好但行为不一致"的实例，归因于**测试缺失**（覆盖不到真实用法）与**测试与规范矛盾**（用例照着某一实现写）[1]。结论：①单看一家 pass rate 会高估互操作性；②焦点区外仍是雷区；③"全通过但行为不一致"会继续发生。

**实验室 vs 现场。** Lighthouse 是模拟节流与冷缓存下的实验室分，CrUX 是 Chrome 用户的现场分布；冲突时以 CrUX 为准、用 Lighthouse 定位原因[14]。HTTP Archive 是抓取语料库，有样本偏差[3]。

**对本项目的直接含义**：它的 `page_load 120–147ms / new_tab 61–63ms / api 1–2ms` 比任何 Speedometer 分数都更能说明"这个壳好不好用"，因为这些数字来自 CDP 在**它自己的注入外壳**上计时，而不是引擎跑分[30]。

---

## 第 19 章 深度分析二：版本代差、口径归一化与许可证

### 19.1 Evergreen 与 Fixed Version 是评测口径的分水岭

微软把 WebView2 分发明确分成**常青分布**（依赖带定期平台更新与安全修补的最新版 Chromium）与**已修复版本分布**（在应用中打包特定版本 Chromium 位）[39]。本项目走 Evergreen：README 写"Edge 159 同源 Chromium，随系统 Evergreen 运行时，不随包分发"[27]，`docs/packaging.md` 写"改 Fixed Version 随包代价约 +150 MB"[31][36]。

这带来三条口径后果：
1. **引擎版本不可控**：同一份 0.2.0 在不同机器/不同时间对应不同 Chromium。任何 WPT/test262/Speedometer 数字都必须附上运行时版本与日期，否则不可复现。
2. **共享运行时省磁盘不省进程树内存**：Evergreen 与 Edge 二进制硬链接、多应用共享，但每个 WebView2 控件仍各自拉起 browser/renderer/GPU/utility 进程组。这是第 9 章"三个数"口径的物理来源[37]。
3. **CDP 与 SDK 漂移**：项目实测安装版 pywebview 6.2.1 自带 SDK 1.0.3856.49，而技能快照为 1.0.4402.50（对应运行时 159）；升级 SDK 要注意 net462 与 net6 资产差异[29]。CDP 官方明确不保证向后兼容[21]。

### 19.2 硬件、网络、缓存与统计次数

GPU 型号/驱动/是否硬件加速/是否虚拟机必须记录（第 7 章）；网络条件与 SW 状态残留要固定（第 8 章）；预热次数、统计次数、中位数 vs 几何均值、冷/热缓存要写清（口径六要素）。项目自己的性能文档做了很好的示范：区分冷/热启动、声明"全新隔离数据目录（`_perf_data`，默认 `pwb://newtab` 主页）+ 本机回环测试站点"、声明 `READY` 判定从"仅 `#pwb` 存在"收紧为"`#pwb` + api 就绪 + 标签条已渲染"并明确**定义变严后数字不可直接对比**[30]。这种口径自觉比多数评测报告强。

### 19.3 许可证与合规

主表里的许可证跨越 MIT（axe-core、WebGL、本项目自身）、Apache-2.0（Lighthouse、Browsertime、badssl.com、fuzz 工具族、wpt.fyi）、BSD-3-Clause（pywebview）、MPL 2.0（webextensions-examples、Mozilla Security 工具）、CC0（BCD）、CC-BY-4.0（caniuse）、混合（WPT）、以及**非标准开源**（WebXPRT 保留衍生作品控制权[13]）。用商店扩展规则集（EasyList/uAssets）做产品评测要核对各自许可证与再分发条款。本项目 MIT、依赖 pywebview BSD-3-Clause，是这套清单里最干净的一档[34]。

---

## 第 20 章 针对本项目的评测方案：该跑什么、不必跑什么

### 20.1 按目的选型表（收窄到这个项目）

| 目的 | 必跑（最小可复现组合） | 建议追加 | 顺序 | 关键口径 |
|---|---|---|---|---|
| 做内核/引擎 | test262 全量 + WPT（锁定 commit）+ Speedometer 3 + MotionMark + WebGPU/WebGL CTS | JetStream 2.2、fuzz 时长与覆盖率 | ①符合性②性能③图形 CTS | 锁 commit、报硬件/GPU/驱动、预热与统计次数。**本项目不适用** |
| **做 WebView2 薄壳（本项目）** | 项目自带三层（pytest 132 / e2e 69 / perf 9）+ 补：内存进程树、privacy-test-pages、axe-core、CDP domain 差分 | `mdn/webextensions-examples` 烟雾测试、badssl 端点 | ①体积②启动③内存增量④CDP 差分⑤隐私/过滤⑥a11y | 三轮内存数（仅外壳 / 共享运行时 / 对照浏览器）；**声明"引擎版本随 Edge"** |
| 产品选型/采购 | Lighthouse + WebPageTest（同一组 URL）+ 隐私测试页 + 内存/启动自测 + BCD/caniuse 特性核对 | WebXPRT、axe-core、CrUX 对照 | ①特性覆盖②实验室性能③现场数据④隐私⑤资源占用 | 同一 URL 清单、同一网络条件、禁用扩展、固定 5 次取中位 |
| CI 回归 | WPT 子集（改动相关目录）+ test262 子集 + 自建 a11y/隐私断言 + Lighthouse CI | Browsertime 性能预算 | 每次 PR 跑子集，夜间跑全量 | 缓存依赖与浏览器、固定版本、失败即基线比较 |
| 发评测报告（对外） | WPT + Interop + Speedometer + MotionMark + Lighthouse + 隐私测试页 | 全维度补测 | 先声明口径六要素，再跑分 | 每图给来源与日期；标注"非厂商背书" |

### 20.2 最小可复现组合（项目自带，先跑这三层）

```bash
pip install pywebview pytest pyinstaller
python -m pytest                 # 132 用例
python tools/e2e.py              # 69 项 CDP 断言 + 30 张截图 + report.json
python tools/perf.py --exe       # 9 项 CDP 计时（全新隔离数据目录）
```

### 20.3 四个待补空白（按优先级）

1. **内存（最该补）**：1/5/20 个固定离线页面，记录完整进程树私有字节（python.exe + 所有 `msedgewebview2.exe`）、每标签增量、切走 5 分钟后回收比例、切回恢复延迟。项目现无任何内存数字；按 Wisp「外壳 14 MB + 引擎 226 MB」量级，24.92 MB 的 Python 外壳会再叠一份 Python 运行时开销[30][37]。
2. **隐私与拦截**：用 `duckduckgo/privacy-test-pages` 逐项 pass/fail 出 JSON；用 `easylist/easylist` + `uBlockOrigin/uAssets` 自建"应拦截/不应拦截"URL 清单，报拦截率与 breakage。预期拦截率接近 0，正好量化与 Meridian / Wisp / Apage 的差距。
3. **a11y**：对注入式外壳与 `pwb://newtab` 跑 `axe-core`，统计 violations 分级与 incomplete；再单独做 Windows UIA 树检查评浏览器自身 UI。
4. **CDP 与扩展面**：`localhost:9333/json/protocol` 的 domain 清分与 `ChromeDevTools/devtools-protocol` 的 `pdl/`、JSON 做差分；用 `mdn/webextensions-examples` 做烟雾测试，明确"MV3 声明式内容脚本可用、`chrome.*` 特权 API 与商店签名不可用"。

### 20.4 不必跑的（避免浪费与误读）

`test262`、WPT 全量、JetStream、Speedometer、MotionMark、WebGPU CTS、ClusterFuzz/fuzz 族、WPT a11y/i18n 子目录——它们测的是随 Edge 更新的系统 WebView2 或需要引擎构建，对"这个外壳好不好"没有区分度，只能确认运行时版本没退化。

### 20.5 口径卡（可直接填）

```
### 口径卡：pywebview-browser @ 0.2.0 / <commit>（验证日期 2026-12-21）
- 形态：WebView2 薄壳（pywebview edgechromium 后端），Python 3.13 + pywebview 6.2.1
- 引擎版本：系统 Evergreen WebView2，随 Edge 更新，项目不可控
- 分发：PyInstaller onedir 24.92 MB（不含系统共享运行时）；NSIS 逐用户安装
- 自建验证：pytest 132 / CDP e2e 69（failed=0）/ perf 9 项 / 截图 30 张
- 引擎类测试集：不适用（只反映 WebView2）
- 产品类评测：内存进程树 / privacy-test-pages / axe-core / CDP domain 差分（待补）
- 扩展：BYO 未打包 MV3/MV2，无商店与 CRX3 签名
- 许可证：MIT（清晰）；依赖 pywebview BSD-3-Clause
- 复现：硬件/OS/电源/网络、冷/热启动次数、预热与统计方式、缓存与 Cookie 状态
```

---

## 第 21 章 结论

**回答"评价浏览器的角度和维度有哪些"**：14 个一级维度，按"引擎能力 → 产品体验 → 工程生态"分层——标准符合与互操作、JS 引擎符合性、JS/DOM 运行时性能、页面响应与真实应用性能、图形 GPU 与编解码、网络协议与加载、内存启动功耗、安全健壮性、隐私反追踪、无障碍、扩展/API/自动化兼容（含 CDP）、i18n 与文本、兼容性与特性覆盖数据、产品级外壳体验。每个维度都要交代定义、可量化指标、适用对象与口径陷阱；**任何把多维压成单一总分的做法都是决策启发式**。

**回答"分别有哪些开源测试集"**：主表 55 行、去重后 51 个唯一地址（含 43 个 GitHub 仓库），分六族（符合性、性能、审计、真值/数据、fuzz 基础设施、协议定义），并严格区别于评测平台/看板与兼容性数据集。全部地址已用 GitHub API/codeload 复核，剔除了 6 个不存在的 `browserbench/*` 组织式 URL，改为 `WebKit/JetStream`、`WebKit/MotionMark`、`WebKit/Speedometer`、`chromium/octane`、`mozilla/krakenbenchmark.mozilla.org` 与 `WebKit/WebKit` 的 `PerformanceTests/` 子目录[25][26]。

**锚点带来的核心判断**：对 `pywebview-browser` 这类**系统共享常青 WebView2 薄壳**，14 维里有大半（第 1–3、5、12 维及部分 6–11）测的是随 Edge 更新的引擎，与项目代码无关；真正有区分度的是产品级维度与自建断言。它已经把 132 pytest、69 项 CDP e2e、9 项性能计时、30 张自动截图与 CI 体积回归阈值做得很扎实，剩下最该补的是**内存进程树测量**、隐私拦截量化、a11y 审计与 CDP domain 差分四项。这也再次印证：**省下的是磁盘与分发成本，不是每应用的 Chromium 进程树内存；引擎版本由 Edge 决定，不由这个项目决定**[37][39]。

---

## 第 22 章 仓库地址索引（可复制）

**本项目与锚点材料**
```
https://github.com/kuailexiaozixin/pywebview-browser
https://github.com/r0x0r/pywebview
https://github.com/MicrosoftDocs/edge-developer
https://github.com/MicrosoftEdge/WebView2Feedback
https://github.com/MicrosoftDocs/edge-developer/tree/main/microsoft-edge/devtools
https://learn.microsoft.com/zh-cn/microsoft-edge/WebView2/
https://developer.chrome.com/docs/devtools?hl=zh-cn
https://github.com/GoogleChrome/developer.chrome.com
https://github.com/djbadboy-56959566-qq-com/soft/tree/main/median-browser
```

**标准符合与互操作**
```
https://github.com/web-platform-tests/wpt
https://github.com/web-platform-tests/wpt.fyi
https://github.com/web-platform-tests/interop
https://wpt.fyi
https://wpt.live
https://www.webstandards.org/action/acid3/
```

**JS 符合性与性能**
```
https://github.com/tc39/test262
https://github.com/tc39/test262-harness
https://github.com/test262-utils/test262-harness-py
https://bakkot.github.io/test262-web-runner/
https://github.com/WebKit/JetStream
https://github.com/WebKit/WebKit
https://github.com/WebKit/WebKit/tree/main/PerformanceTests/ARES-6
https://github.com/bmeurer/ARES-6
https://github.com/WebKit/WebKit/tree/main/PerformanceTests/SunSpider
https://github.com/WebKit/WebKit/tree/main/PerformanceTests/Octane
https://github.com/WebKit/WebKit/tree/main/PerformanceTests/JetStream2
https://github.com/mozilla/krakenbenchmark.mozilla.org
https://github.com/mozilla-it/krakenbenchmark.mozilla.org
https://github.com/chromium/octane
https://arewefastyet.com
```

**响应、应用与页面性能**
```
https://github.com/WebKit/Speedometer
https://github.com/WebKit/MotionMark
https://www.webxprt.org
https://github.com/GoogleChrome/lighthouse
https://github.com/catchpoint/WebPageTest
https://github.com/sitespeedio/browsertime
https://github.com/sitespeedio/sitespeed.io
```

**图形、GPU、编解码**
```
https://github.com/KhronosGroup/WebGL
https://github.com/gpuweb/cts
https://doi.org/10.5281/zenodo.19187466
```

**网络与加载**
```
https://github.com/chromium/badssl.com
https://badssl.com
```

**内存、启动、功耗**
```
https://github.com/catapult-project/catapult
https://perfherder.mozilla.org
```

**安全与 fuzzing**
```
https://github.com/google/clusterfuzz
https://github.com/google/oss-fuzz
https://github.com/google/domato
https://github.com/googleprojectzero/fuzzilli
https://github.com/MozillaSecurity/funfuzz
https://github.com/MozillaSecurity/grizzly
https://github.com/MozillaSecurity/FuzzManager
```

**隐私与反追踪**
```
https://github.com/duckduckgo/privacy-test-pages
https://privacy-test-pages.site
https://github.com/arthuredelstein/privacytests.org
https://github.com/uBlockOrigin/uAssets
https://github.com/easylist/easylist
https://github.com/brave/adblock-rust
```

**无障碍**
```
https://github.com/dequelabs/axe-core
https://github.com/pa11y/pa11y
```

**扩展、自动化与 CDP**
```
https://github.com/mdn/webextensions-examples
https://github.com/mozilla/web-ext
https://github.com/ChromeDevTools/devtools-protocol
https://chromedevtools.github.io/devtools-protocol/
https://github.com/microsoft/playwright
https://github.com/puppeteer/puppeteer
```

**国际化、文本与兼容性数据**
```
https://www.w3.org/International/i18n-tests
https://github.com/unicode-org/icu
https://github.com/unicode-org/cldr
https://github.com/mdn/browser-compat-data
https://github.com/Fyrd/caniuse
https://httparchive.org
https://developer.chrome.com/docs/crux
https://webstatus.dev
```

---

## 第 23 章 引用来源

[1] https://hacks.mozilla.org/2026/02/launching-interop-2026/
> "With some focus areas, in particular CSS Anchor Positioning and the Navigation API, we noticed that it was possible to achieve a good score on the tests while having inconsistent behavior compared to other browsers."；"In some cases this was due to missing tests, but in some cases the tests contradicted the spec."；Interop 2025 收官 Chrome 99 / Edge 98 / Firefox 99 / Safari 98，总体从 25 升至 95。

[2] https://wpt.fyi/interop-2025
> "The 'Interop' column represents the percentage of tests that pass in all browsers, to assess overall interoperability."

[3] https://www.browserbench.org/announcements/speedometer3
> "we are able to measure this previously-missing rendering work, which creates more opportunities to optimize real-world content."

[4] https://www.webstandards.org/action/acid3/
> "Getting a score of 100 is not the same as passing Acid3 – a common misconception, or perhaps an oversimplification."

[5] https://web-platform-tests.org/
> "github.com/web-platform-tests/wpt: the canonical location of the project's source code revision history and the discussion forum for changes to the code"

[6] https://webkit.ac.cn/blog/16458/announcing-interop-2025
> "The overall interoperability reached 97% for Interop 2024 — the highest test pass-rate ever!"（原文 https://webkit.org/blog/16458/announcing-interop-2025/ ）

[7] https://github.com/web-platform-tests/interop
> "Interop is not a venue for performing standards work."

[8] https://github.com/tc39/test262
> "As of May 2025, Test262 consisted of over 50,000 individual test files covering the majority of the pseudo-code algorithms and grammar productions defined in the ECMA-414 Standards Suite."

[9] https://github.com/tc39/test262-harness
> "test262-harness — harness for running test262"

[10] https://browserbench.org/JetStream2.2/in-depth.html
> "JetStream 2 weighs each benchmark equally, taking the geometric mean over each individual benchmark's score to compute the overall JetStream 2 score."

[11] https://webkit.ac.cn/blog/15131/speedometer-3-0-the-best-way-yet-to-measure-browser-performance/
> "它将 requestAnimationFrame 回调中的测试脚本测量为'同步'时间，将第二个 requestAnimationFrame 中计划的零延迟计时器触发的时间测量为'异步'时间"；跨浏览器协作与 HTTP Archive 选框架版本。

[12] https://www.browserbench.org/MotionMark1.3.1/about.html
> "Safari currently fires requestAnimationFrame() callbacks at 60Hz on 120Hz screens, while other browsers fire it at 120Hz."

[13] https://www.principledtechnologies.com/benchmarkxprt/blog?p=4828
> "we allow people to download the source, but we reserve the right to control derivative works."

[14] https://speedpark-koinoura.com/lab/lighthouse-usage-guide/
> "如果 Lighthouse 分數和 CrUX field data 有明顯落差，先相信 field data，用 Lighthouse 找原因。"

[15] https://webcodecsfundamentals.org/datasets/codec-support/
> "Rows: 2,434,549,264 individual codec tests"

[16] https://dev.co/testing/open-source/badssl-com
> "Public badssl.com subdomains are stable for most common test cases ... but may be reissued or updated; confirm expected certificate details before integrating into automated tests."

[17] https://github.com/google/clusterfuzz
> "ClusterFuzz is a scalable fuzzing infrastructure that finds security and stability issues in software."

[18] https://github.com/duckduckgo/privacy-test-pages
> "Collection of pages for testing various privacy and security features of browsers and browser extensions."

[19] https://www.deque.com/axe/axe-for-web/documentation/api-documentation
> "axe.run( { resultTypes: ['violations', 'incomplete', 'inapplicable'], ... } )"；自动化约覆盖 57% WCAG 问题。

[20] https://developer.mozilla.org/zh-CN/Add-ons/WebExtensions/Examples
> "这些示例工作在 Firefox Nightly 下：大部分示例在 Firefox 的早期版本中也能够运行"

[21] https://chromedevtools.github.io/devtools-protocol/
> "CDP is not a public or supported API for Chrome, and it does not guarantee backwards compatibility."

[22] https://github.com/sitespeedio/browsertime
> "Browsertime: Measure and Optimize Web Performance"

[23] http://mdn.org.cn/en-US/docs/MDN/Writing_guidelines/Page_structures/Compatibility_tables
> "为了让这些数据能在多个项目中以编程方式访问，我们从 browser-compat-data 仓库构建了一个 Node.js 包，并发布到了 npm。"

[24] https://www.w3.org/International/i18n-tests
> "these tests also allow for exploration of the behavior of user agents in ways not described by the standards."

[25] GitHub REST API / codeload 实测（2026-12-21）
> `https://api.github.com/repos/{owner}/{repo}`、`https://api.github.com/repos/WebKit/WebKit/contents/PerformanceTests`、`https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{branch}`。用于核验主表与索引中的全部 GitHub 仓库地址、默认分支与 `PerformanceTests/` 子目录清单，并剔除 6 个不存在的 `browserbench/*` 组织式地址。

[26] https://wiki.mozilla.org/Kraken 与 https://github.com/mozilla/krakenbenchmark.mozilla.org
> "Kraken is a JavaScript performance benchmark created by Mozilla…"；仓库描述 "DEPRECATED - NOT MAINTAINED"；MozillaWiki 给出的克隆地址为 `mozilla-it/krakenbenchmark.mozilla.org`。

[27] https://github.com/kuailexiaozixin/pywebview-browser （README）
> "基于 pywebview + Edge WebView2 的极简多标签浏览器：对标 Microsoft Edge 与 meridian / rust-chrome / median-browser / dsurf 的最小完备功能集"；"依赖：仅 pywebview + Python 标准库"；"132 用例"、"69 项 CDP 端到端检查 + 30 张界面截图"、"24.92 MB"；虚拟标签与扩展边界等已知限制。

[28] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/architecture.md
> 分层与依赖方向、注入式 UI 的 document-start 机制、UI 线程 `Invoke` 纪律、扩展环境拦截、`_serializable=False` 修复启动未响应、真实导航历史与本地 NTP 实现要点。

[29] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/skill-audit.md
> 46 条 pywebview 6.2.1 / PyInstaller / browser-automation 实测发现：private_mode 默认 True 导致扩展静默失效、扩展对象须 UI 线程读取、同 URL load_url 清空桥接、js_api 内省递归与无 origin 隔离、`OPEN_EXTERNAL_LINKS_IN_BROWSER` 默认 True、SDK 漂移、`aria-label` 服务 e2e 选择器等。

[30] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/performance.md
> 冻结 EXE 温启动 cdp 1582–1584 / ready 1648–1658 / page_load 120–147 / back 92–110 / new_tab 61–63 / api 1–2 ms；READY 判定收紧后数字不可直接对比；导入耗时与四轮优化记录。

[31] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/packaging.md
> onedir 24.85 MB 体积解剖、excludes 裁剪与两次回退、Evergreen vs Fixed Version（+150MB）、数据目录与 NSIS 安装。

[32] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/edge-parity.md
> "WebView2 不含 Edge 外壳……需宿主自建；edge:// 内部 URL 在 WebView2 中被屏蔽"；功能对齐矩阵中侧边栏/账户同步/密码库/广告拦截/自动更新标 ❌，翻译与分屏标 ⚠️。

[33] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/features.md 与 docs/browser-automation.md
> 32+ 节功能文档；`PWB_CDP_PORT` → `webview.settings['REMOTE_DEBUGGING_PORT']`、Node 原生 WebSocket 零依赖断言、CDP 够不到原生保存对话框等能力边界；MHTML、书签互通、下载进度、快捷键等实现细节。

[34] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/CHANGELOG.md 、pyproject.toml 与 .github/workflows/ci.yml
> 0.2.0 - 2026-12-21；MIT；requires-python >= 3.10；dependencies = ["pywebview"]；CI 含 pytest、生成 JS 语法检查、PyInstaller 构建与 40MB 体积回归阈值。

[35] https://github.com/kuailexiaozixin/pywebview-browser/blob/main/docs/images/report.json （2026-12-21 读取）
> 69 项断言、failed=0，含 `extension-content-script`、`same-url-nav-keeps-bridge`、`blank-opens-new-tab`、`save-mhtml`、`zoom-applied` 等。

[36] https://github.com/MicrosoftEdge/WebView2Feedback/issues/3694 与 https://learn.microsoft.com/zh-cn/microsoft-edge/webview2/concepts/distribution
> WebView2 不计划支持通过 Edge/Edge Store 安装扩展，只提供 BYO 机制；Fixed Version 二进制体积代价。用于核对本项目"不支持商店/CRX3"的声明与官方口径一致。

[37] 前几轮调研快照（2026-12）
> 21 个 Windows WebView2 开源浏览器的三榜、18 维功能全面度评分体系、14 维评测维度与开源测试集索引；Wisp「外壳 14 MB + 引擎 226 MB」内存口径；dsurf、Meridian、Apage、median-browser 的内存治理与过滤引擎对照。

[38] https://pywebview.flowrl.com/guide/
> "If you choose to freeze your application, pywebview does not bundle a heavy GUI toolkit or web renderer with it keeping the executable size small."；WinForms on Windows、Cocoa on macOS、QT or GTK on Linux。

[39] https://learn.microsoft.com/zh-cn/microsoft-edge/WebView2/ （用户提供的文档）
> "Microsoft Edge WebView2 控件允许在本机应用中嵌入 web 技术……使用 Microsoft Edge 作为绘制引擎"；"常青分布。依赖带有定期平台更新和安全修补的最新版 Chromium"、"已修复版本分布。也可以在应用中打包特定版本的 Chromium 位"、"增量采用"。

[40] https://github.com/MicrosoftDocs/edge-developer/tree/main/microsoft-edge/devtools （用户提供的文档）
> 活跃仓库，Latest commit 27368c6 · Dec 10, 2026；`devtools/` 下 57 个子目录、`protocol/` 仅 1 篇 Edge DevTools Protocol 主文档；中文由 Learn 本地化流水线生成，不在 GitHub。

[41] https://developer.chrome.com/docs/devtools?hl=zh-cn （用户提供的文档）与 https://github.com/GoogleChrome/developer.chrome.com
> 当前站点含 AI 辅助、DevTools for agents/MCP、Modern Web Guidance、2026 年新变化；底部注明"Google 会使用 AI 技术将内容翻译成您偏好的语言"。归档仓库 README："As of 7 November, 2023, we stopped merging new pull requests for updates to existing content"，最后提交 2024-03-14；新站建于不公开访问的内部系统。

---

> **使用须知**：状态/活跃度为 2026-12 快照；星数除 `chromium/octane`（192，API 快照）外一律未提供以免误导，本项目星数未查到亦不估算；"以仓库为准"的许可证字段用于合规决策前须逐文件核对；WebXPRT 源码可见但非标准开源。主表含 WPT 在多维度复用，去重后唯一地址见第 22 章。功能与性能数字中 `docs/` 不同轮次出现的 pytest 106/125/129/132、e2e 41/55/64/67/69、体积 24.85/24.92 MB 属版本演进快照，本报告以 README 与 `report.json` 当前值为准并标注口径。
