Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
Name "Искра 0.4"
OutFile "/workspace/Iskra-0.4-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\Iskra"
RequestExecutionLevel user
SetCompressor zlib
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Iskra.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\Iskra"
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "Требуется 64-разрядная Windows."
    Abort
  ${EndIf}
FunctionEnd
Section
SetOutPath "$INSTDIR"
File /r "/tmp/setup/*"
WriteUninstaller "$INSTDIR\Uninstall.exe"
CreateShortCut "$DESKTOP\Искра.lnk" "$INSTDIR\Iskra.exe"
CreateShortCut "$SMPROGRAMS\Искра.lnk" "$INSTDIR\Iskra.exe"
WriteRegStr HKCU "${REG}" "DisplayName" "Искра"
WriteRegStr HKCU "${REG}" "DisplayVersion" "0.4.0"
WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\Iskra.exe"
WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
Delete "$DESKTOP\Искра.lnk"
Delete "$SMPROGRAMS\Искра.lnk"
DeleteRegKey HKCU "${REG}"
!include "/tmp/files.nsh"
Delete "$INSTDIR\Uninstall.exe"
RMDir "$INSTDIR"
SectionEnd
