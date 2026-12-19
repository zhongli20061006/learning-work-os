param([string]$DestinationDirectory = [Environment]::GetFolderPath('Desktop'))
$ErrorActionPreference = 'Stop'
$learningEntry = Join-Path $PSScriptRoot 'start-desktop.ps1'
$learningDestination = (Resolve-Path -LiteralPath $DestinationDirectory).Path
$learningTarget = Join-Path $learningDestination 'Learning OS v0.3.3 启动.cmd'
$learningBody = @"
@echo off
start "" "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "$learningEntry" -EntryScript start-v033.ps1
exit /b 0
"@
$learningBody = $learningBody.Replace("`r`n", "`n").Replace("`n", "`r`n") + "`r`n"
if (Test-Path -LiteralPath $learningTarget) {
    if ([IO.File]::ReadAllText($learningTarget) -ne $learningBody) {
        throw 'A different v0.3.3 desktop entry already exists and has been preserved.'
    }
} else {
    $learningBytes = [Text.Encoding]::ASCII.GetBytes($learningBody)
    $learningStream = [IO.File]::Open($learningTarget, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $learningStream.Write($learningBytes, 0, $learningBytes.Length) } finally { $learningStream.Dispose() }
}
Write-Output ('v0.3.3 desktop entry: ' + $learningTarget)
