# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec（onedir，体积优先）。

依据 pywebview 技能 references/07 与 pyinstaller 技能 references/03–09：
- pywebview 自带 hook 收集 webview/js、webview/lib；平台后端需 hidden-import。
- 排除非 Windows 目标后端；--noupx。
"""
import os
from PyInstaller.utils.hooks import collect_data_files

specpath = SPECPATH

hiddenimports = [
    "clr",
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
]
# pywebview 的 JS/运行时资源
datas = collect_data_files("webview")
# 我们的包作为顶层包 pwbrowser（main.py 将 src 加入 sys.path）
datas += [("src/pwbrowser", "pwbrowser")]
# 随包预装扩展（Playwright Extension，未打包 MV3）：冻结后落在 _internal/tools/，启动时播种到数据目录
datas += [("tools/playwright_extension", "tools/playwright_extension")]

excludes = [
    "webview.platforms.qt",
    "webview.platforms.gtk",
    "webview.platforms.cocoa",
    "webview.platforms.cef",
    "PyQt5", "PyQt6", "PySide2", "PySide6",
    "tkinter", "test", "unittest",
    # pywebview 仅 start(ssl=True) 才惰性导入 cryptography；本应用不用 HTTPS 本地服务
    "cryptography", "cryptography.hazmat", "cryptography.x509",
    # 应用未用的标准库大件（webview/shutil 对被排除项均为可选导入）
    "decimal", "lzma", "bz2", "xml", "pydoc",
]

a = Analysis(
    ["main.py"],
    pathex=[os.path.join(specpath, "src")],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
# 体积裁剪：去 pythonnet XML 文档（pywebview import 期要求 win-arm64/x64/x86 三个
# runtimes 目录都存在，故不删 arm64 加载器，仅删 0.14MB 之外的收益不值得破坏目录）
a.datas = [d for d in a.datas if "Python.Runtime.xml" not in d[0]]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    name="PyWebView Browser",
    debug=False,
    strip=False,
    upx=False,
    console=True,  # 桌面壳契约：console=True 便于首跑冒烟
    icon=os.path.join(specpath, "icons", "app.ico") if os.path.exists(os.path.join(specpath, "icons", "app.ico")) else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PyWebView Browser",
)
