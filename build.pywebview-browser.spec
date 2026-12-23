# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec（onedir，体积优先）。

依据 pywebview 技能 references/07 与 pyinstaller 技能 references/03–09：
- pywebview 自带 hook 收集 webview/js、webview/lib；平台后端需 hidden-import。
- 排除非 Windows 目标后端；--noupx。

体积裁剪实测结论（勿反复试探）：
- webview/lib/runtimes/win-{arm64,x64,x86}/native/WebView2Loader.dll 必须三者齐全：
  edgechromium.py 在模块 import 期对三个架构逐一调用 interop_dll_path()（仅要求目录存在），
  缺任一目录即 FileNotFoundError。合计仅 ~0.43MB，不值得为其加运行时补丁。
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
# 体积裁剪：
# 1) 去 pythonnet XML 文档（datas）；
# 2) 去 pwbrowser 源码数据副本（datas，模块已编译进 PYZ，main.py 运行时 sys.path 注入仅 dev 模式生效）。
# 3) 去 Python 运行时 libcrypto/libssl 大 DLL（binaries；实测本应用无此运行时需求；pywebview Edge 支持通过检查目录存在而非导入使用）。
a.datas = [d for d in a.datas
          if "Python.Runtime.xml" not in d[0]
          and not d[0].startswith(os.path.join(specpath, "src"))]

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
