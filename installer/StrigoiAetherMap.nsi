; SPDX-License-Identifier: GPL-3.0-only
Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"

!ifndef BUNDLE
  !error "Define BUNDLE as the prepared payload ZIP."
!endif
!ifndef UPDATE_HELPER
  !error "Define UPDATE_HELPER as the compiled transaction helper."
!endif
!ifndef OUTPUT
  !define OUTPUT "StrigoiAetherMap-Setup-0.10.0-beta.20.exe"
!endif
!ifndef UNINSTALL_MANIFEST
  !error "Generate the exact installed-file removal manifest first."
!endif
!ifndef TERMS_HASH
  !error "Define TERMS_HASH from the versioned terms files."
!endif
!ifdef TEST_BUILD
  !define REGKEY "Software\StrigoiAetherMapInstallerTest"
  !define UNINSTALLKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrigoiAetherMapInstallerTest"
!else
  !define REGKEY "Software\StrigoiAetherMap"
  !define UNINSTALLKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrigoiAetherMap"
!endif

Name "Azphelumbra"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\StrigoiAetherMap"
InstallDirRegKey HKCU "${REGKEY}" "InstallDir"
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 32
BrandingText "Azphelumbra · 0.10.0-beta.20"
VIProductVersion "0.10.0.20"
VIAddVersionKey /LANG=1033 "ProductName" "Azphelumbra"
VIAddVersionKey /LANG=1033 "FileDescription" "Azphelumbra installer"
VIAddVersionKey /LANG=1033 "FileVersion" "0.10.0-beta.20"
AllowSkipFiles off
VIAddVersionKey /LANG=1033 "LegalCopyright" "2026 Strigoi Aether Map contributors"
!define MUI_ICON "..\app\assets\azphelumbra.ico"
!define MUI_UNICON "..\app\assets\azphelumbra.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_HEADER_TEXT "$(TermsTitle)"
!define MUI_PAGE_HEADER_SUBTEXT "$(TermsSubtitle)"
!define MUI_LICENSEPAGE_CHECKBOX
!define MUI_LICENSEPAGE_CHECKBOX_TEXT "$(AcceptText)"
!insertmacro MUI_PAGE_LICENSE "$(TermsFile)"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\StrigoiAetherMap.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "PortugueseBR"
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "SpanishInternational"

LicenseLangString TermsFile ${LANG_PORTUGUESEBR} "terms-pt_BR.rtf"
LicenseLangString TermsFile ${LANG_ENGLISH} "terms-en_US.rtf"
LicenseLangString TermsFile ${LANG_SPANISHINTERNATIONAL} "terms-es-419.rtf"
LangString WelcomeText ${LANG_PORTUGUESEBR} "Seu companheiro de exploração: atlas, coletas, cubos e eventos.$\r$\n$\r$\nA instalação inclui o aplicativo, as licenças e o código-fonte. Suas visitas e preferências serão preservadas.$\r$\n$\r$\nO idioma escolhido também será o padrão da primeira abertura. Depois, você pode mudá-lo em Configurações."
LangString WelcomeText ${LANG_ENGLISH} "Your exploration companion: atlas, gatherables, cubes and events.$\r$\n$\r$\nSetup includes the application, licenses and source code. Your visits and preferences will be preserved.$\r$\n$\r$\nThe selected language will be the default on first launch. You can change it later in Settings."
LangString WelcomeText ${LANG_SPANISHINTERNATIONAL} "Atlas, recolección, cubos y eventos para tus aventuras.$\r$\n$\r$\nLa instalación incluye la aplicación, sus licencias y el código fuente. Tus visitas y preferencias se conservan.$\r$\n$\r$\nEste idioma se usará al abrir la aplicación por primera vez. Puedes cambiarlo en Configuración."
LangString TermsTitle ${LANG_PORTUGUESEBR} "Termos de uso"
LangString TermsTitle ${LANG_ENGLISH} "Terms of use"
LangString TermsTitle ${LANG_SPANISHINTERNATIONAL} "Términos de uso"
LangString TermsSubtitle ${LANG_PORTUGUESEBR} "Leia os termos antes de continuar."
LangString TermsSubtitle ${LANG_ENGLISH} "Read the terms before continuing."
LangString TermsSubtitle ${LANG_SPANISHINTERNATIONAL} "Lee los términos antes de continuar."
LangString AcceptText ${LANG_PORTUGUESEBR} "Li e aceito os termos de uso"
LangString AcceptText ${LANG_ENGLISH} "I have read and accept the terms of use"
LangString AcceptText ${LANG_SPANISHINTERNATIONAL} "Leí y acepto los términos de uso"
LangString AppSection ${LANG_PORTUGUESEBR} "Aplicativo, licenças e código-fonte"
LangString AppSection ${LANG_ENGLISH} "Application, licenses and source code"
LangString AppSection ${LANG_SPANISHINTERNATIONAL} "Aplicación, licencias y código fuente"
LangString DesktopSection ${LANG_PORTUGUESEBR} "Atalho na área de trabalho"
LangString DesktopSection ${LANG_ENGLISH} "Desktop shortcut"
LangString DesktopSection ${LANG_SPANISHINTERNATIONAL} "Acceso directo en el escritorio"
LangString NpcapSection ${LANG_PORTUGUESEBR} "Npcap · Combate e coleção automática de pets"
LangString NpcapSection ${LANG_ENGLISH} "Npcap · Combat and automatic pet collection"
LangString NpcapSection ${LANG_SPANISHINTERNATIONAL} "Npcap · Combate y sincronización de mascotas"
LangString NpcapExplain ${LANG_PORTUGUESEBR} "O instalador verificará se Npcap já está disponível. Caso necessário, baixará a cópia oficial verificada e abrirá o assistente do fabricante, que pode solicitar permissão do Windows. Conclua esse assistente para usar Combate e sincronizar a coleção de pets."
LangString NpcapExplain ${LANG_ENGLISH} "Setup checks whether Npcap is already available. If needed, it downloads the verified official copy and opens the publisher's wizard, which may request Windows permission. Complete that wizard to use Combat and sync the pet collection."
LangString NpcapExplain ${LANG_SPANISHINTERNATIONAL} "Si falta Npcap, se descargará una copia oficial verificada y se abrirá el asistente del fabricante. Windows podría pedir autorización. Completa el asistente para usar Combate y sincronizar tus mascotas."
LangString NpcapMissing ${LANG_PORTUGUESEBR} "Npcap não foi instalado. Atlas, Sonar e coleção manual continuam disponíveis; Combate e sincronização de pets precisam do componente. Tentar novamente?"
LangString NpcapMissing ${LANG_ENGLISH} "Npcap was not installed. Atlas, Sonar and the manual collection remain available; Combat and pet sync need this component. Try again?"
LangString NpcapMissing ${LANG_SPANISHINTERNATIONAL} "Npcap no se instaló. El Atlas, el Sonar y la colección manual siguen disponibles. Combate y la sincronización de mascotas requieren Npcap. ¿Quieres intentarlo de nuevo?"
LangString Unsupported ${LANG_PORTUGUESEBR} "Este aplicativo requer Windows 10/11 de 64 bits."
LangString Unsupported ${LANG_ENGLISH} "This application requires 64-bit Windows 10/11."
LangString Unsupported ${LANG_SPANISHINTERNATIONAL} "Esta aplicación requiere Windows 10 u 11 de 64 bits."
LangString SilentTerms ${LANG_PORTUGUESEBR} "A instalação silenciosa exige /ACCEPTTERMS após a leitura dos termos."
LangString SilentTerms ${LANG_ENGLISH} "Silent installation requires /ACCEPTTERMS after reviewing the terms."
LangString SilentTerms ${LANG_SPANISHINTERNATIONAL} "Lee los términos y usa /ACCEPTTERMS para la instalación silenciosa."
LangString CloseApp ${LANG_PORTUGUESEBR} "Feche o Azphelumbra e seus overlays, inclusive pelo ícone da bandeja. Depois clique em Tentar novamente."
LangString CloseApp ${LANG_ENGLISH} "Close Azphelumbra and its overlays, including from the system tray. Then click Retry."
LangString CloseApp ${LANG_SPANISHINTERNATIONAL} "Cierra Azphelumbra y sus overlays, incluso desde la bandeja del sistema. Luego pulsa Reintentar."
LangString UpdateFailed ${LANG_PORTUGUESEBR} "A instalação foi interrompida. Confira as permissões e o espaço livre, feche programas que possam estar usando a pasta e tente novamente. Se o erro mencionar SHA-256 ou ZIP, baixe o instalador oficial novamente."
LangString UpdateFailed ${LANG_ENGLISH} "Setup was interrupted. Check permissions and free space, close programs that may be using the folder, and retry. If the error mentions SHA-256 or ZIP, download the official installer again."
LangString UpdateFailed ${LANG_SPANISHINTERNATIONAL} "Se interrumpió la instalación. Revisa los permisos y el espacio libre, cierra los programas que usen la carpeta y vuelve a intentarlo. Si el error menciona SHA-256 o ZIP, descarga de nuevo el instalador oficial."
LangString RecoveryPending ${LANG_PORTUGUESEBR} "A recuperação ainda está pendente. O backup foi mantido. Libere a pasta indicada no log e tente novamente para recuperar a instalação anterior."
LangString RecoveryPending ${LANG_ENGLISH} "Recovery is still pending and the backup was kept. Release the folder shown in the log and retry to recover the previous installation."
LangString RecoveryPending ${LANG_SPANISHINTERNATIONAL} "La recuperación sigue pendiente y se conservó la copia de seguridad. Libera la carpeta indicada en el registro y reintenta para recuperar la instalación anterior."
LangString TempFailed ${LANG_PORTUGUESEBR} "Não foi possível preparar os arquivos temporários. Confira o espaço livre e as permissões da pasta temporária do Windows."
LangString TempFailed ${LANG_ENGLISH} "Setup could not prepare its temporary files. Check free space and permissions on the Windows temporary folder."
LangString TempFailed ${LANG_SPANISHINTERNATIONAL} "No se pudieron preparar los archivos temporales. Revisa el espacio libre y los permisos de la carpeta temporal de Windows."
LangString UpdateBusy ${LANG_PORTUGUESEBR} "Outra atualização do Azphelumbra está em andamento. Aguarde sua conclusão e tente novamente."
LangString UpdateBusy ${LANG_ENGLISH} "Another Azphelumbra update is in progress. Wait for it to finish and retry."
LangString UpdateBusy ${LANG_SPANISHINTERNATIONAL} "Hay otra actualización de Azphelumbra en curso. Espera a que termine y reintenta."
LangString ReshantaSetup ${LANG_PORTUGUESEBR} "Preparando o mapa de Lower Reshanta..."
LangString ReshantaSetup ${LANG_ENGLISH} "Preparing the Lower Reshanta map..."
LangString ReshantaSetup ${LANG_SPANISHINTERNATIONAL} "Preparando el mapa de Lower Reshanta..."
LangString ReshantaRetry ${LANG_PORTUGUESEBR} "O download do mapa de Lower Reshanta precisa de conexão. Tente novamente ou conclua a instalação e use Baixar mapa no Siege Command."
LangString ReshantaRetry ${LANG_ENGLISH} "The Lower Reshanta map download requires a connection. Retry or finish setup and use Download map in Siege Command."
LangString ReshantaRetry ${LANG_SPANISHINTERNATIONAL} "La descarga del mapa de Lower Reshanta requiere conexión. Vuelve a intentarlo o finaliza la instalación y usa Descargar mapa en Siege Command."
Var DefaultLanguage
Var SeedDirectory
Var InstallLog
Var InstallStatus
Var InstallDiagnostic
Var InstallMessage
Var BundleReady

Function .onInit
  SetShellVarContext current
  StrCpy $LANGUAGE ${LANG_PORTUGUESEBR}
  IfSilent silent_mode interactive_mode
  interactive_mode:
    !insertmacro MUI_LANGDLL_DISPLAY
    Goto language_ready
  silent_mode:
    ${GetOptions} $CMDLINE "/LANG=" $0
    ${If} $0 == "en_US"
      StrCpy $LANGUAGE ${LANG_ENGLISH}
    ${ElseIf} $0 == "es-419"
      StrCpy $LANGUAGE ${LANG_SPANISHINTERNATIONAL}
    ${EndIf}
    ClearErrors
    ${GetOptions} $CMDLINE "/ACCEPTTERMS" $0
    ${If} ${Errors}
      DetailPrint "$(SilentTerms)"
      SetErrorLevel 2
      Quit
    ${EndIf}
  language_ready:
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "$(Unsupported)" /SD IDOK
    SetErrorLevel 3
    Quit
  ${EndIf}
  ${If} $LANGUAGE == ${LANG_ENGLISH}
    StrCpy $DefaultLanguage "en_US"
  ${ElseIf} $LANGUAGE == ${LANG_SPANISHINTERNATIONAL}
    StrCpy $DefaultLanguage "es-419"
  ${Else}
    StrCpy $DefaultLanguage "pt_BR"
  ${EndIf}
  !ifdef TEST_BUILD
    StrCpy $SeedDirectory "$INSTDIR\test-user-data"
  !else
    StrCpy $SeedDirectory "$LOCALAPPDATA\StrigoiAetherMap"
  !endif
FunctionEnd

Function .onInstFailed
  ; Native NSIS decompression/write failures abort before the helper can capture a Win32 code.
  ClearErrors
  FileOpen $0 "$InstallLog" a
  ${IfNot} ${Errors}
    FileWrite $0 "NSIS: installation terminated. See the preceding phase and diagnostic.$\r$\n"
    FileClose $0
  ${EndIf}
FunctionEnd

Function InstallRuntime
  !ifdef TEST_BUILD
    StrCpy $0 "$TEMP\AzphelumbraInstallerTest"
  !else
    StrCpy $0 "$LOCALAPPDATA\Azphelumbra\InstallerLogs"
  !endif
  CreateDirectory "$0"
  ClearErrors
  GetTempFileName $InstallLog "$0"
  ${If} ${Errors}
    ClearErrors
    GetTempFileName $InstallLog "$TEMP"
  ${EndIf}
  DetailPrint "Log: $InstallLog"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  StrCpy $BundleReady 0
  setup_retry:
    StrCpy $InstallStatus 4
    StrCpy $InstallMessage "$(TempFailed)"
    StrCpy $InstallDiagnostic "$PLUGINSDIR"
    ClearErrors
    FileOpen $0 "$InstallLog" a
    ${IfNot} ${Errors}
      FileWrite $0 "Azphelumbra 0.10.0-beta.20: preparing setup (NSIS)$\r$\n"
      FileClose $0
    ${EndIf}
    SetOverwrite try
    ClearErrors
    File /oname=InstallPayload.exe "${UPDATE_HELPER}"
    IfErrors setup_failed
    nsExec::ExecToStack '"$PLUGINSDIR\InstallPayload.exe" check "$InstallLog"'
    Pop $InstallStatus
    Pop $InstallDiagnostic
    ${If} $InstallStatus != 0
      Goto helper_failed
    ${EndIf}
    ${If} $BundleReady == 0
      StrCpy $InstallStatus 4
      StrCpy $InstallDiagnostic "$PLUGINSDIR\payload.zip"
      ClearErrors
      File /oname=payload.zip "${BUNDLE}"
      IfErrors setup_failed
      StrCpy $InstallDiagnostic "$PLUGINSDIR\Uninstall.exe"
      ClearErrors
      WriteUninstaller "$PLUGINSDIR\Uninstall.exe"
      IfErrors setup_failed
      StrCpy $BundleReady 1
    ${EndIf}
    DetailPrint "$(AppSection)"
    nsExec::ExecToStack '"$PLUGINSDIR\InstallPayload.exe" install "$INSTDIR" "$PLUGINSDIR\payload.zip" "$PLUGINSDIR\Uninstall.exe" "$InstallLog"'
    Pop $InstallStatus
    Pop $InstallDiagnostic
    ${If} $InstallStatus == 0
      SetOverwrite on
      SetOutPath "$INSTDIR"
      Return
    ${EndIf}
    ${If} $InstallStatus == 11
      StrCpy $BundleReady 0
    ${EndIf}
  helper_failed:
    StrCpy $InstallMessage "$(UpdateFailed)"
    ${If} $InstallStatus == 10
      StrCpy $InstallMessage "$(CloseApp)"
    ${ElseIf} $InstallStatus == 13
      StrCpy $InstallMessage "$(RecoveryPending)"
    ${ElseIf} $InstallStatus == 14
      StrCpy $InstallMessage "$(UpdateBusy)"
    ${EndIf}
  setup_failed:
    DetailPrint "Setup ($InstallStatus): $InstallDiagnostic"
    ClearErrors
    FileOpen $0 "$InstallLog" a
    ${IfNot} ${Errors}
      FileWrite $0 "Setup ($InstallStatus): $InstallDiagnostic$\r$\n"
      FileClose $0
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$InstallMessage$\r$\n$\r$\n$InstallDiagnostic$\r$\nLog: $InstallLog" /SD IDCANCEL IDRETRY setup_retry
    ${If} $InstallStatus == "error"
    ${OrIf} $InstallStatus == "timeout"
      StrCpy $InstallStatus 4
    ${EndIf}
    SetErrorLevel $InstallStatus
    Abort
FunctionEnd

Section "$(AppSection)" Core
  SectionIn RO
  Call InstallRuntime
  WriteRegStr HKCU "${REGKEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "TermsVersion" "1.2"
  WriteRegStr HKCU "${REGKEY}" "TermsSHA256" "${TERMS_HASH}"
  WriteRegStr HKCU "${REGKEY}" "InstallerLanguage" "$DefaultLanguage"
  WriteRegStr HKCU "${UNINSTALLKEY}" "DisplayName" "Azphelumbra"
  WriteRegStr HKCU "${UNINSTALLKEY}" "DisplayVersion" "0.10.0-beta.20"
  WriteRegStr HKCU "${UNINSTALLKEY}" "Publisher" "Thoth Worlds"
  WriteRegStr HKCU "${UNINSTALLKEY}" "DisplayIcon" "$INSTDIR\StrigoiAetherMap.exe"
  WriteRegStr HKCU "${UNINSTALLKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALLKEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegDWORD HKCU "${UNINSTALLKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALLKEY}" "NoRepair" 1
  ; Only a default-language seed: never overwrite preferences or exploration data.
  !ifdef TEST_BUILD
    StrCpy $SeedDirectory "$INSTDIR\test-user-data"
  !endif
  nsExec::ExecToStack '"$PLUGINSDIR\InstallPayload.exe" seed "$SeedDirectory" "$DefaultLanguage" "${TERMS_HASH}" "$InstallLog"'
  Pop $0
  Pop $1
  ${If} $0 != 0
    DetailPrint "Language seed ($0): $1"
  ${EndIf}
  !ifndef TEST_BUILD
    Delete "$DESKTOP\Strigoi Aether Map.lnk"
    Delete "$SMPROGRAMS\Strigoi Aether Map\Strigoi Aether Map.lnk"
    CreateDirectory "$SMPROGRAMS\Strigoi Aether Map"
    CreateShortcut "$SMPROGRAMS\Strigoi Aether Map\Azphelumbra.lnk" "$INSTDIR\StrigoiAetherMap.exe"
    CreateShortcut "$SMPROGRAMS\Strigoi Aether Map\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  !endif
SectionEnd

Section "-Lower Reshanta"
  DetailPrint "$(ReshantaSetup)"
  reshanta_retry:
    ClearErrors
    ExecWait '"$INSTDIR\StrigoiAetherMap.exe" --prepare-reshanta-map "$SeedDirectory"' $0
    ${If} ${Errors}
    ${OrIf} $0 != 0
      DetailPrint "$(ReshantaRetry)"
      IfSilent reshanta_done
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(ReshantaRetry)" IDRETRY reshanta_retry
    ${EndIf}
  reshanta_done:
SectionEnd

Section "$(NpcapSection)" Npcap
  SectionIn RO
  !ifdef TEST_BUILD
    DetailPrint "Npcap integration skipped in isolated installer tests"
  !else
    IfSilent npcap_done 0
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File /oname=install-npcap.ps1 "install-npcap.ps1"
    DetailPrint "$(NpcapExplain)"
    npcap_retry:
      nsExec::ExecToStack '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\install-npcap.ps1" -Language "$DefaultLanguage"'
      Pop $0
      Pop $1
      DetailPrint "$1"
      ${If} $0 == "3010"
        SetRebootFlag true
      ${ElseIf} $0 != "0"
        MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(NpcapMissing)" IDRETRY npcap_retry
      ${EndIf}
    npcap_done:
  !endif
SectionEnd

Section /o "$(DesktopSection)" Desktop
  !ifndef TEST_BUILD
    CreateShortcut "$DESKTOP\Azphelumbra.lnk" "$INSTDIR\StrigoiAetherMap.exe"
  !endif
SectionEnd

Function un.onInit
  SetShellVarContext current
  ReadRegStr $0 HKCU "${REGKEY}" "InstallDir"
  ${If} $0 != $INSTDIR
    SetErrorLevel 5
    Abort
  ${EndIf}
  IfFileExists "$INSTDIR\.strigoi-install-owned" +3 0
    SetErrorLevel 5
    Abort
FunctionEnd

Section "Uninstall"
  ; Exact file list, never recursively delete a user-selected directory.
  !include "${UNINSTALL_MANIFEST}"
  Delete "$INSTDIR\.strigoi-install-owned"
  Delete "$INSTDIR\Uninstall.exe"
  !ifndef TEST_BUILD
    Delete "$DESKTOP\Strigoi Aether Map.lnk"
    Delete "$SMPROGRAMS\Strigoi Aether Map\Strigoi Aether Map.lnk"
    Delete "$SMPROGRAMS\Strigoi Aether Map\Uninstall.lnk"
    Delete "$DESKTOP\Azphelumbra.lnk"
    Delete "$SMPROGRAMS\Strigoi Aether Map\Azphelumbra.lnk"
    RMDir "$SMPROGRAMS\Strigoi Aether Map"
  !endif
  DeleteRegKey HKCU "${UNINSTALLKEY}"
  DeleteRegKey HKCU "${REGKEY}"
  RMDir "$INSTDIR"
  ; Intentionally preserve LOCALAPPDATA\StrigoiAetherMap and unknown files.
SectionEnd
