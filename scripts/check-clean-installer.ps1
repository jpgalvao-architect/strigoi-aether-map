# SPDX-License-Identifier: GPL-3.0-only
param(
    [Parameter(Mandatory=$true)][string]$Setup,
    [string]$PreviousSetup,
    [string]$PreviousVersion = '0.10.0-beta.19'
)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) {
    throw 'Run this check on a disposable GitHub Actions runner.'
}
$install = Join-Path $env:RUNNER_TEMP ('azphelumbra-install-' + [guid]::NewGuid())
$data = Join-Path $env:LOCALAPPDATA 'StrigoiAetherMap'
$registry = 'HKCU:\Software\StrigoiAetherMap'
$uninstallRegistry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\StrigoiAetherMap'
if ((Test-Path -LiteralPath $data) -or (Test-Path -LiteralPath $registry)) {
    throw 'Expected a clean Windows profile.'
}

function Invoke-CheckedProcess($file, $arguments, $expectedExit = 0) {
    $child = Start-Process -FilePath $file -ArgumentList $arguments -WindowStyle Hidden -PassThru
    if (-not $child.WaitForExit(180000)) {
        throw "Timed out running $file"
    }
    if ($child.ExitCode -ne $expectedExit) { throw "$file exited with code $($child.ExitCode), expected $expectedExit" }
}

function Confirm-Uninstall($directory, $files, $hashes) {
    $launcher = Join-Path $directory 'StrigoiAetherMap.exe'
    Invoke-CheckedProcess (Join-Path $directory 'Uninstall.exe') @('/S')
    for ($i = 0; $i -lt 60 -and ((Test-Path -LiteralPath $launcher) -or (Test-Path -LiteralPath $registry)); $i++) {
        Start-Sleep -Milliseconds 500
    }
    if ((Test-Path -LiteralPath $launcher) -or (Test-Path -LiteralPath $registry) -or (Test-Path -LiteralPath $uninstallRegistry)) {
        throw 'Uninstall left the executable or its registry entries.'
    }
    if (Compare-Object $hashes (Get-FileHash -LiteralPath $files).Hash) {
        throw 'Uninstall modified local configuration or user-owned files.'
    }
}

$env:QT_QPA_PLATFORM = 'offscreen'
$env:STRIGOI_DATA_DIR = $data
$env:PYTHONPATH = $null
$env:QT_PLUGIN_PATH = $null
$env:PATH = "$env:WINDIR\System32;$env:WINDIR"
$arguments = @('/S', '/ACCEPTTERMS', '/LANG=en_US', ("/D=" + $install))
Invoke-CheckedProcess $Setup $arguments
$exe = Join-Path $install 'StrigoiAetherMap.exe'
$seed = Get-Content -LiteralPath (Join-Path $data 'installation.json') -Raw | ConvertFrom-Json
if ($seed.default_language -ne 'en_US') { throw 'English installer seed missing.' }
foreach ($dll in @('Qt6WebSockets.dll', 'Qt6OpenGL.dll')) {
    if (-not (Test-Path -LiteralPath (Join-Path $install "_internal/PySide6/$dll"))) {
        throw "Missing packaged runtime $dll."
    }
}
Invoke-CheckedProcess $exe @('--smoke-test')
$log = Get-Content -LiteralPath (Join-Path $data 'logs/strigoi.log') -Raw
if ($log -notmatch 'SMOKE_OK: all 16 pages rendered' -or $log -notmatch 'SMOKE_SIEGE_OK') {
    throw 'Application or Siege smoke test did not complete.'
}
$check = [regex]::Match($log, 'SMOKE_SIEGE_CATALOGUE (\{[^\r\n]+\})')
if (-not $check.Success) { throw 'Missing Flight Ring catalogue diagnostics.' }
$catalogue = $check.Groups[1].Value | ConvertFrom-Json
if ($catalogue.known -ne 49 -or $catalogue.verified -ne 49 -or $catalogue.pending -ne 0 -or
    $catalogue.catalogue_origin -ne 'base' -or $catalogue.catalogue_load_error) {
    throw 'The clean installation did not load all Flight Rings from the packaged catalogue.'
}
Write-Output "Packaged Flight Rings: $($catalogue.catalogue_revision) $($catalogue.catalogue_sha256)"
$prefs = Join-Path $data 'preferences.json'
$preset = Join-Path $data 'siege-command.json'
$live = Join-Path $data 'live-sync-connection.json'
$seedFile = Join-Path $data 'installation.json'
$unknown = Join-Path $install 'keep-user-file.txt'
$fixture = '{"schema_version":3,"selected_preset":"CI","presets":[{"schema_version":3,"map_id":"lower-reshanta","name":"CI","layers":["CustomMarkers","TransitRings"],"markers":[{"id":"local-ci","name":"CI pin","position":{"x":0.2,"y":0.4}}],"aliases":{"ring-ci":"CI ring"},"drawings":[{"id":"shape-ci-arrow","kind":"arrow","start":{"x":0.2,"y":0.4},"end":{"x":0.4,"y":0.6}}]}]}'
Set-Content -LiteralPath $preset -Value $fixture -Encoding utf8NoBOM
Set-Content -LiteralPath $live -Value '{"room":"ci-test-fixture","role":"host"}' -Encoding utf8NoBOM
Set-Content -LiteralPath $unknown -Value 'User-owned file' -Encoding utf8NoBOM
$userFiles = $prefs,$preset,$live,$seedFile,$unknown
$before = (Get-FileHash -LiteralPath $userFiles).Hash
Invoke-CheckedProcess $Setup $arguments
if (Compare-Object $before (Get-FileHash -LiteralPath $userFiles).Hash) {
    throw 'Installer modified local preferences or presets.'
}
Confirm-Uninstall $install $userFiles $before
if ($PreviousSetup) {
    # Exercise a real beta.19 install in a different directory on this disposable runner.
    $install = Join-Path $env:RUNNER_TEMP ('azphelumbra-upgrade-' + [guid]::NewGuid())
    $arguments = @('/S', '/ACCEPTTERMS', '/LANG=es-419', ("/D=" + $install))
    Invoke-CheckedProcess $PreviousSetup $arguments
    $exe = Join-Path $install 'StrigoiAetherMap.exe'
    $dll = Join-Path $install '_internal/PySide6/Qt6OpenGL.dll'
    $unknown = Join-Path $install 'keep-user-file.txt'
    Set-Content -LiteralPath $unknown -Value 'User-owned file' -Encoding utf8NoBOM
    $userFiles = $prefs,$preset,$live,$seedFile,$unknown
    $before = (Get-FileHash -LiteralPath $userFiles).Hash
    $oldLauncher = (Get-FileHash -LiteralPath $exe).Hash
    $oldDll = (Get-FileHash -LiteralPath $dll).Hash
    $lock = [IO.File]::Open($dll, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try { Invoke-CheckedProcess $Setup $arguments 12 }
    finally { $lock.Dispose() }
    if ((Get-FileHash -LiteralPath $exe).Hash -ne $oldLauncher -or
        (Get-FileHash -LiteralPath $dll).Hash -ne $oldDll -or
        (Get-ItemProperty -LiteralPath $uninstallRegistry).DisplayVersion -ne $PreviousVersion) {
        throw 'Locked DLL attempt modified the previous installation.'
    }
    Invoke-CheckedProcess $Setup @('/S', '/ACCEPTTERMS', '/LANG=en_US', ("/D=" + $install))
    if ((Get-FileHash -LiteralPath $exe).Hash -eq $oldLauncher -or
        (Get-ItemProperty -LiteralPath $uninstallRegistry).DisplayVersion -ne '0.10.0-beta.21') {
        throw "Retry did not replace $PreviousVersion with 0.10.0-beta.21."
    }
    if (Compare-Object $before (Get-FileHash -LiteralPath $userFiles).Hash) {
        throw 'Upgrade modified files owned by the user.'
    }
    Write-Output "Published $PreviousVersion preserved with Qt6OpenGL.dll locked. Retry and byte-for-byte data preservation passed."
    Confirm-Uninstall $install $userFiles $before
}
Write-Output 'Clean Windows install, launch, reinstall, uninstall, and user data preservation passed.'
