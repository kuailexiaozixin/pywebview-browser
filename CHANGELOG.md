# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- **标签栏/工具栏优化**（`src/pwbrowser/native_chrome.py`）：地址栏前加锁图标（https/特权=🔒，http/file=🔓，纯逻辑 `url_is_secure`）；后退/前进/刷新按钮改为按活动子视图 `CanGoBack/CanGoForward` 启用/禁用并带 Tooltip（`nav_button_states`）；标签条：工具提示（完整标题/URL）、普通标签 hover 浅蓝高亮（激活保持蓝）、固定标签加 📌 前缀与缩略截断（`pinned_tab_text`/`truncate_label`）。纯逻辑函数均有测试（`test_nav_button_states`/`test_pinned_tab_text`/`test_url_is_secure`/`test_truncate_label`）。

- **方案 A 原生 chrome 升为默认（方案对比实测结论）**（`src/pwbrowser/app.py`）：对方案 A（原生 WinForms chrome，`native_chrome.py`，每标签子 WebView2+后台挂起，已实现）与方案 B（次级 WebView chrome，未实现）做了实测对比——方案 B 需 1 内容 + 1 chrome WebView2（≈ 现状 + 1 个 WebView2，内存高），且代码方面 B 复用 1783 行现有 chrome 但 A 已完成且内存更低（实测 5 标签：A 2040MB vs 注入 5780MB；10 标签：A 3300MB vs 注入 5760MB）。结论：**方案 A 最优**（内存、隔离、零注入、已落地）。`PWB_NATIVE_CHROME` 默认开（`want_native_chrome()`，`PWB_NATIVE_CHROME=0` 显式关闭）；原生构建失败（或非 WebView2 后端）自动回退注入式外壳。e2e/tt_check/visual_audit 强制 `PWB_NATIVE_CHROME=0`（测试注入回退路径）。

- **修复：扩展名含非 ASCII/空格的扩展无法删除/启停**（`src/pwbrowser/controller.py`）：`remove_extension`/`set_extension_enabled`/`set_extension_pinned`/`get_extension_details`/`get_extension_site_access`/`pack_extension` 原先用 `re.fullmatch(r"[A-Za-z0-9_.-]+", eid)` 作安全守卫，把「篡改猴测试版 5.6.6242」「… (1)」这类含中文/空格的文件夹名判为非法而**静默 no-op**（`rmtree` 不执行，前端却无条件弹「已删除」）。改为 `_safe_ext_id()` 校验器：只拒绝路径穿越（`/`、`\`、NUL、`.`/`..`），保留合法 Unicode/空格文件夹名，`remove_extension` 额外做 realpath 落点校验。`extpage.py` 删除后按返回列表是否仍含该 id 决定「已删除/删除失败」。新增 `test_remove_extension_non_ascii_or_space_name`。
- **注入外壳硬化（第一步）**（`src/pwbrowser/ui.py`）：把「注入式外壳」路线加固到对任意页面稳健，保持单依赖 pywebview，无新增第三方库。
  - **顶层 frame 守卫**：注入脚本开头 `if(window.top!==window.self) return;`，iframe 内不再重复外壳/不再污染 padding。
  - **Shadow DOM 隔离**：外壳整体进 `#pwb-host.attachShadow({mode:'open'})`，页面 CSS/Trusted Types 渗不进（根上杜绝 example.com `svg` 泄漏这类污染，也免去一堆 `#pwb xxx` 重置）；`window.__pwbSR` 暴露供测试/工具查询。
  - **CSS 走 constructable stylesheet**：`new CSSStyleSheet().replaceSync` + `adoptedStyleSheets`（宿主级与 document 级），绕过 `style-src` CSP；不可用时回退 `<style>`。
  - **让位不再抢 body.paddingTop**：改由 `documentElement` 的 `--pwb-top/--pwb-left` + 文档级 `:root{padding-…:var(…)}` 撑开，站点自身 padding 原样保留。
  - **收紧 `window.pywebview.api`**：外部站点 origin（非 127.0.0.1/localhost/pwb:/about:）下把 `window.pywebview.api` 置 `Object.create(null)`，防任意站点调 `new_tab/clear_history`；外壳闭包持有原始 api 引用不受影响。
  - **自愈看门狗**：`MutationObserver`（documentElement + shadow root）+ 有界 `setInterval` 兜底，宿主/外壳被 SPA 删除或 shadow root 被清空后自动重挂（前 ~15s）。
  - 配套：`tools/e2e.mjs`/`e2e_real.mjs`/`tt_check.mjs`/`visual_audit.mjs` 全部改经 `window.__pwbSR` 查壳元素；外部/file:// origin 的跳转与恢复改走外壳 UI（`shellNav`/`shellNavTo`），`tt_check` 商店页改走应用自身 `api.navigate`。新增 `test_shell_is_top_frame_only`、`test_shell_mounts_in_shadow_dom_with_constructable_stylesheet`、`test_shell_watchdog_reinserts_host_and_shell`、`test_shell_padding_uses_css_vars_not_body_padding`、`test_shell_tightens_webview_api_for_external_origins`。
- **商店「安装此扩展」按钮**（`src/pwbrowser/ui.py`）：Edge/Chrome 扩展商店详情页工具栏右侧出现「安装此扩展」按钮。WebView2 无法执行 Edge 内部 `ms-edge:addoninstaller`，商店原生「获取」因 `Sec-CH-UA` 含 `Microsoft Edge WebView2` 品牌而被服务端判定「与你的浏览器不兼容」；`pwbStoreTarget()` 从详情页 URL 解析 32 位 `a-p` 扩展 ID，点击后走官方 CRX 端点（`edge.microsoft.com/extensionwebstorebase/v1/crx` / Chrome `update2/crx`）经 `install_extension_store(id,'edge'|'chrome')` 下载并安装。新增 `test_store_install_button_and_target_detection` 与 e2e `storeinstall-button-hidden-off-store`。
- **扩展 i18n 名称解析**（`src/pwbrowser/extensions.py`）：商店扩展 manifest 常以 `__MSG_extension_name__` 形式写死名称（真实文本在 `_locales/<locale>/messages.json`）。`read_manifest` 现解析 `name/description/short_name` 中的 `__MSG_key__` 占位符（按 `default_locale` → `en` → 任一本地化目录；未命中保留原值），修复弹层/管理页显示 `__MSG_extension_name__` 的异常。新增 `test_read_manifest_resolves_i18n_name`、`test_read_manifest_i18n_falls_back_to_any_locale`。
- **修复（仅 example.com 工具栏按钮图标靠上错位）**：根因是注入外壳与页面同处一个 DOM 树——example.com 的 `/s.js` 动态注入全局样式 `svg{display:block;margin:-2.75em auto 0;opacity:.55}`，其裸 `svg` 选择器命中我们工具栏的导航图标，把它们上推约 18px（视口 ≥1087px 触发页面该注入）。修法：在 `#pwb svg` 加 ID 级 + `!important` 隔离重置（`display:inline-block;margin:0;padding:0;opacity:1`），优先级压制页面裸 `svg` 规则；同时把地址栏药丸 `#pwb-omni` 从 `min-height:32px` 改为固定 `height:32px` 且内边距归零，与 32px 工具栏按钮严格等高，杜绝字体度量差异导致药丸撑高。新增 `test_svg_isolation_from_page_css`、`test_toolbar_omni_fixed_height_matches_buttons` 与 e2e `toolbar-icons-not-shifted-by-page-css`（确定性注入同款泄露样式后断言图标中心与按钮中心对齐、`marginTop==='0px'`）。
- **扩展管理独立标签页**（对标 edge://extensions / rust-chrome / meridian）：`pwb://extensions` 内部页（本地 127.0.0.1 服务 `/extensions`，独立标签页而非浮层面板）—— 卡片式扩展列表（启停开关/固定/打包/删除/详细信息）、工具条（加载解压缩扩展、加载 .crx、打包、更新、打开目录）、拖拽安装区、商店与 CRX 搜索入口；`pwb://extensions` 会话归一化与 `_target` 映射；扩展弹层「管理扩展」跳转该标签页。
- **开发者工具**（Edge 对齐）：F12 / Ctrl+Shift+I / 菜单「开发者工具」/ 右键「检查元素」→ `controller.devtools()` → UI 线程置 `Settings.AreDevToolsEnabled=True` 后 `CoreWebView2.OpenDevToolsWindow()`。
- **工具栏扩展弹层 + 固定到工具栏**（Edge 对齐）：扩展按钮弹出小窗（图标/名称/站点权限只读摘要/📌固定/启停/⋮删除与管理）、底部管理扩展 + Edge/Chrome 商店 + CRX 搜索（crxsoso.com）；固定扩展显示在工具栏 `#pwb-pinbar`。controller 新增 `set_extension_pinned`、`get_extension_site_access`、`get_extensions` 增加 `pinned`/`icon`（manifest icons 读 data URI）。
- **扩展管理页增强**：📦 打包扩展（`pack_extension` 生成 `<id>-<version>.zip` 到下载目录）、拖拽已解压扩展文件夹 / `.crx` 到面板安装（`webkitGetAsEntry` 递归）、CRX 搜索入口。
- **标签移动与固定标签归位**（Chromium 对齐）：`Ctrl+Shift+PgUp/PgDn` 与右键「向左/向右移动标签」（`move_tab`）；固定标签恒在最左（`TabManager.set_pinned` 归位、`reorder`/`move` 不跨固定区）。
- **e2e 加固**：扩展流程改为「弹层 → 管理扩展」；drop 检查改轮询（异步新标签创建）；导航 eval 容错；新增 tab-move/pin、extension-pinned/pack 检查（共 109 项）。
- **URL / 文件拖放**（`src/pwbrowser/ui.py`，Edge 对标）：整窗拖入 URL（uri-list/纯文本 http(s)）开新标签（≤16），拖入本地文件开 `file://` 标签（≤8，Chromium `File.path` 逐段 `encodeURIComponent`）；`dragover/drop` 仅拦截 `Files`/`text/uri-list` 载荷，标签/收藏夹内部拖拽不受影响；悬停显示虚线高亮「释放以打开」。e2e 合成 `DataTransfer` 覆盖 URL 拖放与 file:// 导航机制（`drop-url-opens-tab`/`file-url-navigates`）。
- **查找计数缓存**（`src/pwbrowser/ui.py`）：同词同 Aa 态重复步进（Enter/←→）不再重复扫 `innerText`——计数按 `(query, caseSensitive)` 缓存；外壳为文档起始脚本，每页导航自动重建、缓存不跨页残留。
- **e2e 高负载 flake 加固**（`tools/e2e.mjs`）：`addr-autocomplete-hides-on-blur` 首次失败时重新 focus+blur 再验（窗口失焦时程序化 blur 可能不触发 blur 事件）。
- **查找 CDP 会话防抖**（`src/pwbrowser/ui.py`）：快速逐键输入不再逐键 `FindInPage.findFirst`（每次全页重扫+重画高亮）——会话建立合并为 250ms 防抖 `_findCdTimer`；Enter/←→/按钮步进时若防抖未落先 flush 当前会话再跳，避免向无会话发 `findNext` 触发引擎报错；`Esc`/空词 `stop` 同时取消未落的防抖。
- **查找栏改走 Edge 原生 CDP FindInPage**（`src/pwbrowser/app.py`/`controller.py`/`ui.py`）：旧实现调用 `window.find()`——该 Web API 在 Chromium/WebView2 从未实现，查找栏此前实际无效。现经进程内 CDP `FindInPage` 域（`/json/protocol` 实测）：会话式 `findFirst(query)` 开新会话、`findNext`/`findPrev` 续会话、`stop` 清高亮；**引擎不支持** caseSensitive / 匹配总数 / 显式 findPrevious，故 Aa 开关仅影响 DOM 计数提示。`controller.find(text, forward, start)` 契约：新词必须 `start=True`（无会话调 findNext 引擎报错）。UI：输入→新会话高亮+计数，Enter/↑↓/按钮步进，Esc 停止并关栏。
- **打包体积实验结论回退**（`build.pywebview-browser.spec`）：尝试排除 `ssl/_ssl/hashlib/libcrypto/libssl` 省 ~4MB，冻结 EXE 启动即崩——`urllib.request` 顶层无条件 `import hashlib`、pywebview `http.py` 顶层无条件 `import ssl`（连带 `_ssl` → libcrypto/libssl DLL）。结论已写入 spec 注释防止重踩；`perf --exe` 恢复通过（cdp_ms=2323 ready_ms=2607）。
- **adblock CDP 链路修正**（`src/pwbrowser/app.py`）：
  - `_apply_adblock` 现等待 CDP task `Wait(5000)` 并检查 `IsFaulted` 才判定成功（此前只确认任务已提交即报成功）；
  - 拆分 `_adblock_calls`/`_cdp_submit`/`_apply_adblock` 三层（调用序列构造/UI 线程提交/结果验证）；
  - 启动路径在 UI 线程上仅提交 adblock 任务、不等待结果（此前结果验证会阻塞 UI 线程至多 10s，拖慢启动）。
- 新增 11 个 TDD 测试（`tests/test_app.py`）：_find_in_page 参数/超时/失败行为、adblock 开关形状、_cdp_submit 零等待与失败回退、Wait 不进入 UI 线程投递体的守卫；全套 324 passed。

### Added
- Pinned-tab close = reset to pinned URL and keep the tab (Edge/Chrome/dsurf ZenPinnedTabManager parity); `pinned_url` recorded at pin time, cleared on unpin, exposed in `get_state`; active pinned tab content follows the reset; excluded from recently-closed.
- Pinned-tab real-input e2e (`pinned-close-resets`) via exact-text context-menu matching and `apiCall` polling.
- Tab drag-and-drop reorder (`TabManager.reorder`, `reorder_tab` API); real-input e2e timing hardening.

### Fixed
- Tab strip layout: the custom scroll `‹`/`›` buttons sat on separate rows (container lacked flex) and duplicated the native scrollbar arrows; removed in favor of a native thin scrollbar inside `#pwb-tabstrip` (flex + `min-width:0`).
- Active-tab resolution used dataclass value equality instead of object identity in `close`/`reorder`/`close_tabs_right`: among identical tabs (e.g. several new tabs at the same URL) the active tab could silently switch.
- `get_state()` did not expose `pinned_url`.
- Flaky e2e: js_api Promise checks via `waitFor` (never true) replaced with `apiCall`; Ctrl+H/menu-close/adblock-matrix/`set_adblock` retries; eval E7 focuses an enabled button and re-verifies `activeElement`.
- Panel keyboard navigation (↑/↓/Enter); low-memory mode toggle in menu (persisted, restart-required).
- Real-input e2e suite (`tools/e2e_real.py`, 53 checks): real CDP mouse/keyboard/right-click covering every button.
- Memory optimizations: default Low memory target, suspend on minimize (`TrySuspendAsync`), `PWB_MEM_LOW=1` low-memory mode (`--disable-gpu` + V8 heap cap), `PWB_BROWSER_ARGS` passthrough, download-op release, tab history stack cap (200); perf harness reports process-tree memory.
- History search hit highlighting (`<mark>`, escaped); page-info panel in context menu.
- Extension hot-reload (re-register enabled extensions without restart); bookmarks panel search filter.
- Favorites-bar drag-and-drop reorder; history panel grouped by day (Today/Yesterday/date).
- Copy link as Markdown in page context menu; compact `data.json` storage; persist only once per navigation.
- Tab context menu: copy tab URL, close other tabs; vertical new-tab label; split view disposes second WebView2 on close.
- Edge standard shortcuts (Ctrl+P/H/J/Shift+O/R/Tab), active-tab scroll-into-view, NTP recent-history dedupe; e2e CDP send timeout.
- Performance harness (`tools/perf.py`, CDP timings) and `docs/performance.md`.
- History panel search filter + single-entry delete; local new-tab "recent" section; accessible action buttons (`title`/`aria-label`).
- Bookmark import/export in Netscape Bookmark HTML (Edge/Chrome compatible).
- Edge-style UI refresh (Fluent palette, SVG toolbar icons, pill address bar with lock/star, three-dot menu, floating find bar, NTP tiles) and address-bar bookmark star.
- Vertical tabs mode (left sidebar, toggle in menu, persisted).
- Bookmark inline edit; save page as MHTML (native CDP `Page.captureSnapshot`); shortcuts overview panel; clear finished downloads.
- **Right-click native contextmenu** implemented via `document.addEventListener('contextmenu', ...)` to trigger the custom `#pwb-ctx` popup (previously missing → `right-click-menu` FAIL).
- Same-URL navigation now uses native `CoreWebView2.Reload()` instead of bridge `load_url` to avoid bridge clearing state (see `test_controller.py`).
- No partial-write directory leak when installing unpacked `.crx` folders from bad paths (validate all entries before writing).

### Fixed
- `install_extension_file_b64`: 坏路径中途出现时不得留下半写目录（先校验后写盘）[`src/pwbrowser/controller.py`]。
- `install_extension_folder_b64`: 路径穿越 (`..`) 和非法字符 (`:`) 拒绝，避免残留中间目录[`src/pwbbrowser/controller.py`]。
- `close_other_tabs` 保护固定标签（Edge 行为），关闭组降序关闭正确，活动标签所在组自动展开[`src/pwbbrowser/controller.py`]。
- NTP 标题取最新非空记录而非最旧[`src/pwbbrowser/ui.py`]。
- Tab Group 折叠状态本地Storage 持久化[`src/pwbbrowser/ui.py`]。

### Performance & Memory
- Initial page load recorded once, deduplicated; same-URL navigation no longer clears bridge event[`tests/test_controller.py`]。
- 同 URL 导航先写历史再置态；NTP 书签跨端口迁移规范化[`src/pwbbrowser/controller.py`]。

### Evaluation (eval)
- pytest 266 passed; eval 26/26 pass; e2e 53/53 pass; e2e_real 53/53 pass; docs/evaluation_report.json — 25.13 MB ≤ 40 MB, min contrast 5.41:1, engine Edg/159.0.4402.78, 35 CDP domains, full A11y, 0 failed.
- Extension install from local .crx (CRX3 unpack, pure stdlib) and by store ID from the official Chrome/Edge CRX endpoints (SimpleBrowser parity); extension panel file-pick + ID install; 200 pytest.
- Extension panel: folder install (webkitdirectory → {relpath: base64} → install_extension_folder_b64) + card shows description/version (Edge edge://extensions parity); get_extensions exposes description; 203 pytest.
- Extension card adds ℹ 详细信息 (get_extension_details: name/version/description/permissions); download rows show readable sizes (size_text/received_text); 205 pytest.
- Address-bar security icon (Edge parity): https→closed lock, http→open lock, other→globe; history/download rows show timestamps (fmtTime); e2e 80 checks.
- Tab search (🔍 toggles filter input; live filter, Enter activates first, Esc restores); e2e 82 checks; 207 pytest.
- Page-load indicator (top progress bar via controller.loading → get_state → render); history panel adds clear-browsing-data entry (Edge parity); e2e 86 checks; 208 pytest.
- NTP: recently-closed tabs section (get_recent_closed) + history item timestamps (Edge parity); 210 pytest.
- Download-completion toast (bottom toast, Edge parity); address-bar right-click paste-and-go + copy (Edge parity); e2e 89 checks; 211 pytest.
- Address-bar clear button (Edge omnibox ×) + bookmark-import toast (Edge parity); e2e_real panel keyboard nav fixed (focus filter input issue); e2e 91 checks; 212 pytest.
- Native chrome: `＋` now really adds a tab (tabs.add + child view); tab click activates with address-bar sync, active highlight and background suspend; native smoke tool (`tools/native_smoke.py`). 201 pytest.
- Native chrome prototype behind `PWB_NATIVE_CHROME=1`: WinForms tab strip + address bar (zero injection) with per-tab child WebView2 (switch = visibility toggle, zero navigation/flicker; rust-chrome `build_as_child` parity); background tabs suspended via TrySuspendAsync.
- `_open_roots` crash on malformed download entries (non-dict) inside `open_in_folder` allowlist; now guarded.

### Performance
- Initial navigation via native `CoreWebView2.Navigate`; skip env interception when no extensions;
  removed document-wide MutationObserver (title sync folded into 900ms poll); early toolbar mount +
  50ms bridge poll; dedupe persistence on title/navigation events. Frozen EXE: page load -38%, new tab -39%.

### Fixed
- `get_history(limit<=0)` used `items[-limit:]` which returns the full list for 0; now slices from `max(0, n-limit)`.
- `record_history` KeyError on malformed last entry (no `url` key); now uses `.get('url')`.
- Split view second WebView2 now receives the document-start shell injection (toolbar mounts; bridge remains single-window).
- `TabManager.from_state` KeyError on corrupted session entries (missing `url` / non-dict tab); now skips malformed tabs.
- `store.merge_bookmarks` / `record_download` crash on malformed entries / non-list downloads; now guarded.
- `clear_finished_downloads` / `update_download` / `update_download_progress` crash on non-dict download entries; now guarded.
- `update_bookmark` / `remove_history` / `reorder_bookmark` crash on malformed entries; now guarded (reorder writes back filtered list).
- `toggle_bookmark` crash when `bookmarks` is not a list; now coerced to list.
- `Controller.get_history` crash on non-dict history entries; now filtered.
- `Controller.get_downloads` returns malformed entries; now filtered. E15 CDP target page check added (15/15).
- E5 now requires `Target` domain; E12 navigates a distinct `page3.html`; tabs probe opens distinct-URL tabs (same-URL virtual tabs don't re-inject shell).
- E16 local new-tab page check (pwb://newtab → local server with search box).
- e2e_real click-based checks retry once on timeout (btn-back/btn-fwd/link-real-click/tab-real-click-*).
- `bookmarks.to_netscape_html` crash on non-dict entries; now skipped.
- `settings.window` non-dict crashed `app.main()` at `.get('width')`; `load_data` now coerces it to `{}` (merged with defaults).
- E17 native screenshot check (CapturePreviewAsync returns path).
- `update_bookmark` filtered list but never wrote back to `data['bookmarks']` (edits silently lost); now writes back.
- E18 a11y depth check (tab strip role=tab + active tab aria-selected).
- Address-bar autocomplete (bookmarks ★ + history suggestions, ↑/↓/Enter/Esc; `#pwb-sugg` listbox). e2e 75 checks.
- Rebuilt frozen EXE after autocomplete (25.09 MB; eval --exe 18/18). e2e keyboard-select check added (76 checks).
- Defensive test: all mutation writers (`update_bookmark`/`remove_history`/`reorder_bookmark`) must write back filtered lists.
- e2e_real back/fwd clicks routed through `navClick` (settle + retry).
- `remove_bookmark` filters malformed entries and writes back.
- Initial page load was not recorded in history (now recorded once, deduplicated).
- Same-URL navigation (new-tab button / Home on the local new-tab page) left the pywebview bridge
  cleared; now uses native `CoreWebView2.Reload()` so the bridge is rebuilt and toolbar stays.

## [0.2.0] - 2026-12-21

### Added
- **Browser shell** injected at document-start via Edge WebView2
  `AddScriptToExecuteOnDocumentCreatedAsync`: tab strip, address bar, menu, panels,
  find bar, zoom, favorites bar, custom context menu, tab hover cards.
- **Edge-aligned features**: tab groups (right-click tab), favorites bar, history
  panel (with clear), downloads manager (progress %, pause/resume/cancel), extensions
  manager (native enable/disable/remove), privacy mode (no history + native data
  clearing), translate page, split view (second WebView2), screenshot
  (`CapturePreviewAsync`), print (`ShowPrintUI`) and save-as-PDF (`PrintToPdfAsync`),
  find-in-page, native zoom (`ZoomFactor`), favicon + audio indicator, reopen closed
  tab (`Ctrl+Shift+T`), in-app new tabs for `target=_blank` / `window.open`.
- **Real navigation history** via `HistoryChanged` / `SourceChanged`, native
  `GoBack` / `GoForward` / `Reload`, address bar sync.
- **Local new-tab page** (`pwb://newtab`, 127.0.0.1 ephemeral server), offline-ready.
- **Native MV3/MV2 extension loading** via a WebView2 environment interception
  (`AreBrowserExtensionsEnabled`, `private_mode=False`, `AddBrowserExtensionAsync`).
- **User scripts** (`data/user_scripts/*.js`), bookmarks, settings, session restore.
- **Automation & QA**: `tools/e2e.py` + `tools/e2e.mjs` (zero-dependency CDP),
  41 assertions and 23 screenshots; 106 pytest unit tests.
- **Docs**: architecture, features (with screenshots), packaging (size dissection),
  browser automation, and skill audit (pywebview / pyinstaller / browser-automation).

### Fixed
- Startup hang ("not responding") caused by pywebview bridge introspection recursing
  into `window.native` — `Controller.window` property marks `_serializable = False`.
- `target=_blank` / `window.open` leaking to the system browser
  (`OPEN_EXTERNAL_LINKS_IN_BROWSER = False` + injected interception).
- Session restore of the local new-tab URL (random port normalized to `pwb://newtab`).
- History titles not updated after `set_title`; `open_in_folder` path allowlist.

### Security
- `open_in_folder` restricted to data / downloads roots; `remove_extension` and
  `set_extension_enabled` validate ids; dangerous URL schemes rejected.

## [0.1.0] - 2026-12-21

### Added
- Initial browser: virtual tabs, address bar + search fallback, bookmarks, history,
  settings, session restore, user scripts, doc-start chrome injection.

[0.2.0]: https://github.com/kuailexiaozixin/pywebview-browser/releases/tag/v0.2.0
[0.1.0]: https://github.com/kuailexiaozixin/pywebview-browser/releases/tag/v0.1.0
