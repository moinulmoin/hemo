Unicode true
RequestExecutionLevel user
SetCompressor /SOLID lzma
Name "${APP_NAME}"
Icon "app.ico"
UninstallIcon "app.ico"
OutFile "${APP_NAME}-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\${APP_ID}"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section
    SetShellVarContext current
    SetOutPath "$INSTDIR"
    File "${APP_NAME}.exe"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    CreateDirectory "$SMPROGRAMS\${APP_ID}"
    CreateShortCut "$SMPROGRAMS\${APP_ID}\${APP_NAME}.lnk" "$INSTDIR\${APP_NAME}.exe"
    WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APP_NAME}"
    WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\${APP_NAME}.exe"
    WriteRegStr HKCU "${REGKEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
    WriteRegStr HKCU "${REGKEY}" "QuietUninstallString" '$\"$INSTDIR\Uninstall.exe$\" /S'
    WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
    WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    Delete "$INSTDIR\${APP_NAME}.exe"
    IfFileExists "$INSTDIR\${APP_NAME}.exe" 0 +3
        SetErrorLevel 1
        Quit
    Delete "$SMPROGRAMS\${APP_ID}\${APP_NAME}.lnk"
    RMDir "$SMPROGRAMS\${APP_ID}"
    DeleteRegKey HKCU "${REGKEY}"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
