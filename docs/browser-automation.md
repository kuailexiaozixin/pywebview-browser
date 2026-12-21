# 浏览器自动化与 Web 应用测试

参考 `browser-automation` 技能（WebView2 桌面应用篇）落地：用 **CDP** 驱动本应用做断言与截图。

## 使用

```bash
# 一键：起本地站点(8765) + 隔离数据目录 + 启动应用(开 CDP 9333) + 断言 + 9 张截图 + 清理
python tools/e2e.py

# 分步
set PWB_CDP_PORT=9333
set PWB_DATA_DIR=D:\temp\pwb-data
python main.py
node tools/e2e.mjs 9333 docs/images
```

产物：`docs/images/01..09-*.png` 与 `docs/images/report.json`（15 项断言 PASS/FAIL）。
`tools/e2e.py` 会向隔离目录拷贝 `tools/demo_ext`（MV3 演示扩展）用于扩展注入断言。

## 原理（对齐技能要点）
- **开端口**：`PWB_CDP_PORT` → `webview.settings['REMOTE_DEBUGGING_PORT']`（pywebview 6.2.1 内置，
  追加 `--remote-debugging-port=`）；改启动参数须重启应用。
- **发现**：`GET http://localhost:<port>/json/list` 取 `type=="page"` 的 `webSocketDebuggerUrl`；
  host 现读，`127.0.0.1` 404 时换 `localhost`。
- **连接**：Node 24 原生 `WebSocket`（不带 Origin，规避 403）；零依赖。
- **断言**：`Runtime.evaluate`；js_api 结果用 `window.__e2e_*` 轮询而非 `awaitPromise`
  （导航会清空 pywebview `_pywebviewready`，await 可能悬挂 20s）。
- **截图**：`Page.captureScreenshot {format:'png'}` → base64 写文件。
- **收尾**：只断开 CDP；由编排器 `taskkill /T /PID` 结束应用进程树（含 WebView2 子进程）。

## 能力边界
CDP 覆盖 DOM/点击/键盘/js_api/DOM 断言/截图；**够不到**原生保存对话框、系统托盘、
`os.startfile` 打开目录等宿主行为（用 `python -m pytest` 纯逻辑测试与 `smoke.py` 兜底）。

## 对 browser-automation 技能的审计结论（详见 `docs/skill-audit.md` 第五节）
该技能对 WebView2 的"知识"齐备（开端口、Origin 两方案、能力边界），但落地有 12 处缺陷：
WebView2 篇在 SKILL 路由不可达、`connectOverCDP` 写法自相矛盾（ws:// vs http://）、
cdp.mjs 默认写死 `127.0.0.1:9222`、强制收尾脚本不适用于 WebView、版本钉死与 SOURCES 失配、
detect 指引含不存在路径、Windows UTF-8/参数传递弱、缺截图落盘能力/等待示例 bug、
detect 不识别已开 CDP 端口、概念表述不严谨、安全边界缺 js_api 攻击面、文档体量失衡。


## 真实输入自动化（需求 7：每个按钮真实点击、每个手动操作真实模拟）
`python tools/e2e_real.py [--exe]` 运行 `tools/e2e_real.mjs`：全部操作经 **CDP `Input.*`** 注入真实输入事件，
而非 JS `.click()` / 直接调 js_api：
- 鼠标：`Input.dispatchMouseEvent`（`mousePressed`/`mouseReleased`，坐标取元素 `getBoundingClientRect` 中心，视口 CSS 像素）；
  右键菜单用 `button: 'right'` 触发。
- 键盘：`Input.dispatchKeyEvent`（`keyDown`/`keyUp` + `modifiers` 位掩码 Ctrl=2/Shift=8/Alt=1；回车带 `text=CR` 以触发隐式表单提交）；
  文本输入用 `Input.insertText`。
- 覆盖 **53 项**：菜单按钮 + 全部菜单项（书签/历史/下载/扩展/快捷键/关于/清除数据/截图/PDF/MHTML/分屏/隐私/深色/收藏夹栏/垂直标签）、
  面板 ✕ 关闭、低内存开关、面板 ↑↓/Enter 键盘导航、星标收藏、＋新建标签、NTP 搜索框输入回车、Ctrl+L 地址栏输入回车、Ctrl+F 查找与 Esc、Ctrl+D 收藏、
  Ctrl+T/W/Shift+T、Ctrl+H/J、Ctrl+=/0 缩放、刷新/主页/后退/前进按钮、站内链接点击、右键→页面信息、标签真实点击切换与 × 关闭。
- 实测踩坑（可回填技能）：
  1. 菜单/面板滚动容器内目标按钮可能滚出视口 → 真实坐标点击前须 `scrollIntoView`（JS `.click()` 不会暴露此问题）。
  2. 真实回车触发 `<form>` 隐式提交需 `keyDown`（非 `rawKeyDown`）且带 `text`；快捷键盘用 `keyDown` 亦可正常工作。
  3. JS `.click()` 绕过命中测试/disabled/遮挡；真实输入测试才能发现“按钮被遮挡/禁用/滚动不可见”类缺陷。
