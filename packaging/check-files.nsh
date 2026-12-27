LangString Busy ${LANG_RUSSIAN} "Windows не даёт обновить $0.$\r$\nЗакройте chrust во всех окнах, подождите несколько секунд и нажмите «Повторить». Если ошибка осталась, перезагрузите компьютер и запустите установщик до запуска chrust.$\r$\nКод Windows: $2"
LangString Busy ${LANG_ENGLISH} "Windows cannot update $0.$\r$\nClose all chrust windows, wait a few seconds and click Retry. If this continues, restart Windows and run Setup before opening chrust.$\r$\nWindows error: $2"
LangString NoWrite ${LANG_RUSSIAN} "Не удалось записать файл в $INSTDIR. Проверьте права на папку и свободное место."
LangString NoWrite ${LANG_ENGLISH} "Cannot write to $INSTDIR. Check folder permissions and free space."

Function CheckFile
  IfFileExists "$0" 0 done
  System::Call 'kernel32::CreateFileW(w r0, i 0x40000000, i 7, p 0, i 3, i 0, p 0) p.r1 ?e'
  Pop $2
  StrCmp $1 -1 blocked
  System::Call 'kernel32::CloseHandle(p r1)'
  done:
  Return
  blocked:
  StrCpy $3 1
FunctionEnd

!macro Probe path
  StrCpy $0 "${path}"
  Call CheckFile
  StrCmp $3 1 busy
!macroend

Function Preflight
  retry:
  ClearErrors
  CreateDirectory "$INSTDIR"
  IfErrors denied
  GetTempFileName $4 "$INSTDIR"
  IfErrors denied
  Delete "$4"
  IfErrors denied
  StrCpy $3 0
  !insertmacro Probe "$INSTDIR\chrust.exe"
  !insertmacro Probe "$INSTDIR\Uninstall.exe"
  !include "/tmp/probe-list.nsh"
  Return
  busy:
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(Busy)" /SD IDCANCEL IDRETRY retry
  Goto fail
  denied:
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(NoWrite)" /SD IDCANCEL IDRETRY retry
  fail:
  SetErrorLevel 32
  Quit
FunctionEnd
