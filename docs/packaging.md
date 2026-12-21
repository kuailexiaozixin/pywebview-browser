# 打包与分发

## 构建（PyInstaller onedir）

```bash
cd "D:\WebView Browser\PyWebView Browser"
python -m PyInstaller --clean --noconfirm --noupx build.pywebview-browser.spec
```

产物：`dist/PyWebView Browser/PyWebView Browser.exe`（onedir，依赖可见、启动快）。

### 关键配置（对应 spec）
- `pathex=['src']`：把 `pwbrowser` 当顶层包收集（`main.py` 的 `sys.path` 注入在此无意义，须走 Analysis）。
- `collect_data_files('webview')`：收集 pywebview 的 JS/运行时资源（防漏收致 `window.pywebview` undefined）。
- `hiddenimports`：`clr` + `webview.platforms.winforms` + `webview.platforms.edgechromium`
  （pywebview 自带 hook 只收 `webview/js`、`webview/lib`，**不**收平台后端——最易漏点）。
- `excludes`：非目标后端（qt/gtk/cocoa/cef）+ tkinter + 测试。
- `--noupx`（防误报+启动解压内存）；`console=True`（桌面壳可回退冒烟）。

## WebView2 运行时
- 依赖系统 **Evergreen WebView2**（不随包，体积省 ~150MB）。
- 目标机无运行时 → 引导安装 Evergreen（fwlink 返回 HTML 中间页的坑：
  勿直接解析，用官方 Evergreen Bootstrapper）。
- 需“精简版可跑”→ Fixed Version 随包（代价 +150MB，`WEBVIEW2_RUNTIME_PATH` 指定）。

## 数据目录
- 冻结态 `data_dir()` = `EXE 同级/data`。
- 若装到只读目录 → 改 `%LOCALAPPDATA%`（对齐 pyinstaller 技能路径分叉铁律）。
- `webview.start(storage_path=...)` 显式指定，避免 EXE 旁出现
  `PyWebView Browser.exe.WebView2`（#1071）。

## 安装包（Inno Setup / NSIS）
见 `nsis/`。逐用户装到 `%LOCALAPPDATA%\Programs`（免 UAC）。
`[UninstallDelete]` 勿删 `data/`（用户书签/历史）。

## 冒烟（防假绿）
```bash
cd "dist/PyWebView Browser"
PyWebView Browser.exe   # console 下应建窗、无 Traceback
```
三层校验：进程存活 + 窗口句柄（等 `loaded` 再断言，首帧 ~6s）+ 无报错。


## 体积解剖与优化（实测 37.0 MB → 24.85 MB，-33%）

| 优化项 | 手法 | 收益 |
|---|---|---|
| cryptography（_rust.pyd 等） | spec `excludes`：pywebview 仅 `start(ssl=True)` 惰性导入，本应用不用 | -9.9 MB |
| win-arm64 / x86 WebView2Loader | 尝试过滤 → **放弃**：`edgechromium` 导入期调用 `interop_dll_path('win-arm64')` 要求三目录都在 | 0（保留 0.14 MB） |
| Python.Runtime.xml | spec `a.datas` 过滤 | -0.18 MB |
| unicodedata.pyd | 尝试排除 → **回退**：`bottle` 导入期 `from unicodedata import ...` 失败 | 0（保留 0.67 MB） |
| email / html | 尝试排除 → **回退**：`http.server` 导入期依赖 | 0 |
| decimal / lzma / bz2 / xml / pydoc | spec `excludes`（未被导入链使用） | -1.2 MB |
| dist 内残留 data/ | build 前清 dist | -0.8 MB |

最终构成（24.85 MB）：python313.dll 5.87 / PyWebView Browser.exe 5.04 / libcrypto+libssl 9.0
（CPython `_ssl` 需要，`webview/http.py` 顶层 `import ssl`）/ base_library.zip 1.34 /
unicodedata 0.67 / WebView2 Core.dll 0.62 / msvcp140 0.55 / 其余 <0.5。

**踩坑记录（可回填 pyinstaller 技能）**
- 传 `.spec` 时 `--noupx` 等 makespec 标志报错；`upx=False` 写进 spec。
- `interop_dll_path` 要求 webview/lib/runtimes/{win-arm64,win-x64,win-x86} 三目录存在，
  删 arm64 加载器会 `FileNotFoundError: Cannot find win-arm64`。
- 排除 stdlib 必须按真实导入链验证：`http.server → email/html`、`bottle → unicodedata`。

## 重建复验二（2026-12-22，地址栏自动补全后）

源码新增地址栏自动补全后再次重建：产物 **25.09 MB**，`eval --exe` **18/18 PASS**，e2e **76/76 PASS**（含 `addr-autocomplete-*`）。

## 重建复验（2026-12-22）

源码多轮修复后重新 `python -m PyInstaller --clean --noconfirm build.pywebview-browser.spec`：
- 产物 **25.09 MB**（≤40 MB 阈值），`python tools/eval.py --exe` **16/16 PASS**（单依赖/体积/对比度/引擎/CDP 域/无障碍/隐私/清数据/虚拟标签内存/协议端点/页面加载/隐私隐藏收藏夹/js_api 延迟/CDP 目标页/NTP 本地页全部通过）。
