@echo off
rem 打包入口（onedir / noupx / console）。前置：已装 pyinstaller、pywebview。
setlocal
cd /d "%~dp0"

rem 铁律：构建前清理残留进程与旧产物
taskkill /IM "PyWebView Browser.exe" /F 2>nul
if exist build rmdir /s /q build
if exist dist  rmdir /s /q dist

rem 传 .spec 时禁止 makespec 标志（--noupx 等会报错）；upx=False 已写在 spec 内
python -m PyInstaller --clean --noconfirm build.pywebview-browser.spec
if errorlevel 1 (
  echo [build] FAILED
  exit /b 1
)
echo [build] OK -^> dist\PYWEBVIEW BROWSER\PyWebView Browser.exe
echo [smoke] 运行 dist 下 EXE 验证窗口与无 Traceback
endlocal
