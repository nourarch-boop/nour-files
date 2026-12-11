; Nour Files - Windows 10/11 x64 full Setup.exe (nothing to download).
;
; Carries the app, its own Python 3.12 and every library it needs. Installs for the Windows account that runs it
; (no administrator rights) into %LOCALAPPDATA%\Programs\Nour Files; no other program on the PC is changed.
; Quiet install for IT:  Nour-Files-V1.0-Windows-x64-Full-Setup.exe /S
; Built by windows/build-windows-full.py:
;   makensis -DPAYLOAD=<folder with python\ and app\> -DOUTPUT=<exe> -DVERSION=<x.y> nour-files-setup.nsi
Unicode True
ManifestDPIAware true
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"

!ifndef PAYLOAD
!define PAYLOAD ".\payload"
!endif
!ifndef VERSION
!define VERSION "1.0"
!endif
!ifndef OUTPUT
!define OUTPUT ".\Nour-Files-V${VERSION}-Windows-x64-Full-Setup.exe"
!endif
!define APPNAME "Nour Files"
!define FULLNAME "Nour Files V${VERSION}"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\NourFiles"
!define LAUNCH_ARGS '-X utf8 "$INSTDIR\app\run.py"'

Name "${FULLNAME}"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\Nour Files"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ShowInstDetails hide
ShowUninstDetails hide
BrandingText "Richmind"
Icon "${PAYLOAD}\app\nour-files.ico"
UninstallIcon "${PAYLOAD}\app\nour-files.ico"

VIProductVersion "${VERSION}.0.0"
VIAddVersionKey /LANG=1033 "ProductName" "${FULLNAME}"
VIAddVersionKey /LANG=1033 "FileDescription" "${FULLNAME} for Windows x64 - full Setup"
VIAddVersionKey /LANG=1033 "CompanyName" "Richmind"
VIAddVersionKey /LANG=1033 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Richmind"

!define MUI_ICON "${PAYLOAD}\app\nour-files.ico"
!define MUI_UNICON "${PAYLOAD}\app\nour-files.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${FULLNAME}"
!define MUI_WELCOMEPAGE_TEXT "Your folders, favorites and big previews, in the Nour look.$\r$\n$\r$\nThis installs ${FULLNAME} for your Windows account. No administrator rights and no internet are needed: Python and every library the app uses are inside this Setup.$\r$\n$\r$\nIf Nour Files is already installed, it is updated in place; your favorites and settings are kept."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Start Nour Files"
!define MUI_FINISHPAGE_RUN_FUNCTION StartNourFiles
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "${FULLNAME} needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
  SetShellVarContext current
FunctionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Function StartNourFiles
  Exec '"$INSTDIR\python\pythonw.exe" ${LAUNCH_ARGS}'
FunctionEnd

; Nour Files' own Python cannot be replaced while the app is open.
!macro WAIT_UNTIL_CLOSED un
Function ${un}WaitUntilClosed
  ${DoUntil} 0 == 1
    IfFileExists "$INSTDIR\python\python312.dll" 0 done
    ClearErrors
    FileOpen $1 "$INSTDIR\python\python312.dll" a
    ${IfNot} ${Errors}
      FileClose $1
      Goto done
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Nour Files is open. Please close it, then click Retry." /SD IDCANCEL IDRETRY again
    Abort
    again:
  ${Loop}
  done:
FunctionEnd
!macroend
!insertmacro WAIT_UNTIL_CLOSED ""
!insertmacro WAIT_UNTIL_CLOSED "un."

Section "Nour Files"
  Call WaitUntilClosed
  DetailPrint "Installing Python 3.12 and the libraries for Nour Files..."
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR\python"
  File /r "${PAYLOAD}\python\*.*"
  DetailPrint "Installing ${FULLNAME}..."
  SetOutPath "$INSTDIR\app"
  File /r "${PAYLOAD}\app\*.*"
  SetOutPath "$INSTDIR"
  File "${PAYLOAD}\INSTALL ON WINDOWS.txt"

  ; Shortcuts: Desktop and Start Menu, with the globe icon
  CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '${LAUNCH_ARGS}' "$INSTDIR\app\nour-files.ico" 0 SW_SHOWNORMAL "" "Folders, favorites and previews"
  CreateShortCut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '${LAUNCH_ARGS}' "$INSTDIR\app\nour-files.ico" 0 SW_SHOWNORMAL "" "Folders, favorites and previews"

  ; Settings > Apps: remove it like any other app
  WriteUninstaller "$INSTDIR\Uninstall Nour Files.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${FULLNAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "Richmind"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\app\nour-files.ico"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall Nour Files.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall Nour Files.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" 420000
  DetailPrint "${FULLNAME} is installed: Start Menu and Desktop > Nour Files."
SectionEnd

Section "Uninstall"
  Call un.WaitUntilClosed
  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\INSTALL ON WINDOWS.txt"
  Delete "$INSTDIR\Uninstall Nour Files.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  ; Favorites and settings stay in %APPDATA%\Nour Files (see INSTALL ON WINDOWS.txt to remove them too).
SectionEnd
