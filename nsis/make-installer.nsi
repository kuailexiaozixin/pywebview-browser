; PyWebView Browser - 逐用户安装器（免 UAC，装到 %LOCALAPPDATA%\Programs）
; 用法：先 build.cmd 生成 dist\PyWebView Browser，再 makensis make-installer.nsi
!define APPNAME "PyWebView Browser"
!define APPDIR "%LOCALAPPDATA%\Programs\${APPNAME}"
!define DIST  "..\dist\${APPNAME}"
!define VER   "0.1.0"

Name "${APPNAME}"
OutFile "${APPNAME}Setup.exe"
InstallDir "${APPDIR}"
RequestExecutionLevel user   ; 免管理员，逐用户
SetCompressor /SOLID lzma

Section "-Data"
  CreateDirectory "$LOCALAPPDATA\${APPNAME}"
  ; 用户数据（书签/历史/会话）独立于代码，卸载不删
  CreateDirectory "$LOCALAPPDATA\${APPNAME}\data"
EndSection

Section "App"
  SetOutPath "$LOCALAPPDATA\${APPNAME}"
  File /r /x "data" "${DIST}\*.*"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$LOCALAPPDATA\${APPNAME}\${APPNAME}.exe"
  WriteUninstaller "$LOCALAPPDATA\${APPNAME}\uninstall.exe"
  ; WebView2：依赖系统 Evergreen 运行时；缺失时提示安装（不静默装）
SectionEnd

Section "Uninstall"
  Delete "$LOCALAPPDATA\${APPNAME}\uninstall.exe"
  RMDir /r "$LOCALAPPDATA\${APPNAME}"
  Delete "$DESKTOP\${APPNAME}.lnk"
  ; 注意：不删 %LOCALAPPDATA%\${APPNAME}\data（用户书签/历史）
SectionEnd
