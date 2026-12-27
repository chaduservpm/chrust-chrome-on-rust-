Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
Name "chrust 0.9"
OutFile "/workspace/chrust-0.9-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\chrust"
RequestExecutionLevel user
SetCompressor zlib
BrandingText "chrust   /   0.9"
ManifestDPIAware true
!define MUI_ICON "../assets/chrust.ico"
!define MUI_UNICON "../assets/chrust.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "../assets/wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "../assets/wizard.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "../assets/header.bmp"
!define MUI_BGCOLOR "FFFFFF"
!define MUI_TEXTCOLOR "202541"
!define MUI_ABORTWARNING
!define MUI_LANGDLL_REGISTRY_ROOT "HKCU"
!define MUI_LANGDLL_REGISTRY_KEY "Software\chrust"
!define MUI_LANGDLL_REGISTRY_VALUENAME "InstallerLanguage"
!define MUI_WELCOMEPAGE_TITLE "$(Welcome)"
!define MUI_WELCOMEPAGE_TEXT "$(Description)"
!define MUI_WELCOMEPAGE_TITLE_3LINES
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\chrust.exe"
!define MUI_FINISHPAGE_TITLE "$(Done)"
!define MUI_FINISHPAGE_TEXT "$(Installed)"
!define MUI_FINISHPAGE_RUN_TEXT "$(Launch)"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"
!insertmacro MUI_LANGUAGE "English"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\chrust"
LangString Welcome ${LANG_RUSSIAN} "Добро пожаловать в chrust"
LangString Welcome ${LANG_ENGLISH} "Welcome to chrust"
LangString Description ${LANG_RUSSIAN} "Установите браузер с поиском Google, светлой и тёмной темами.$\r$\n$\r$\nКомпоненты уже в комплекте. Права администратора не нужны.$\r$\n$\r$\nПри первом запуске браузер проверит публичные прокси. Операторы увидят ваш IP. Автопроверку можно отключить в настройках."
LangString Description ${LANG_ENGLISH} "Install chrust with Google search and light and dark themes.$\r$\n$\r$\nAll components are included. No administrator access needed.$\r$\n$\r$\nOn first launch, chrust tests public proxies. Operators can see your IP. You can turn off checks in Settings."
LangString Done ${LANG_RUSSIAN} "chrust установлен"
LangString Done ${LANG_ENGLISH} "chrust is ready"
LangString Installed ${LANG_RUSSIAN} "Ярлыки добавлены на рабочий стол и в меню «Пуск». Настройте язык, тему и подключение с помощью кнопки настроек справа от адресной строки."
LangString Installed ${LANG_ENGLISH} "Find chrust on your desktop and in the Start menu. Open Settings next to the address bar to customize your language, theme and connection."
LangString Launch ${LANG_RUSSIAN} "Открыть chrust"
LangString Launch ${LANG_ENGLISH} "Launch chrust"
Function .onInit
  IfSilent skipLang
  !insertmacro MUI_LANGDLL_DISPLAY
  skipLang:
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "Требуется 64-разрядная Windows."
    Abort
  ${EndIf}
FunctionEnd
Section
SetOutPath "$INSTDIR"
File /r "/tmp/setup/*"
WriteRegStr HKCU "Software\Classes\chrust" "" "URL:chrust VPN"
WriteRegStr HKCU "Software\Classes\chrust" "URL Protocol" ""
WriteRegStr HKCU "Software\Classes\chrust\shell\open\command" "" '"$INSTDIR\chrust.exe" "%1"'
WriteUninstaller "$INSTDIR\Uninstall.exe"
WriteRegStr HKCU "Software\chrust" "InstallerLanguage" "$LANGUAGE"
CreateShortCut "$DESKTOP\chrust.lnk" "$INSTDIR\chrust.exe"
CreateShortCut "$SMPROGRAMS\chrust.lnk" "$INSTDIR\chrust.exe"
WriteRegStr HKCU "${REG}" "DisplayName" "chrust"
WriteRegStr HKCU "${REG}" "DisplayVersion" "0.9.0"
WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\chrust.exe"
WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Function un.onInit
  !insertmacro MUI_UNGETLANGUAGE
FunctionEnd
Section "Uninstall"
DeleteRegKey HKCU "Software\Classes\chrust"
Delete "$DESKTOP\chrust.lnk"
Delete "$SMPROGRAMS\chrust.lnk"
DeleteRegKey HKCU "${REG}"
!include "/tmp/files.nsh"
Delete "$INSTDIR\Uninstall.exe"
RMDir "$INSTDIR"
SectionEnd
