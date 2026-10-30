$ErrorActionPreference = 'Stop'
$learningDesktop = [Environment]::GetFolderPath('Desktop')
$learningEntry = Join-Path $PSScriptRoot 'start-desktop.ps1'
$learningDesktopScript = Join-Path $learningDesktop 'Learning OS 启动.cmd'
$learningBody = @"
@echo off
start "" "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "$learningEntry"
exit /b 0
"@
$learningBody = $learningBody.Replace("`r`n", "`n").Replace("`n", "`r`n") + "`r`n"
if (Test-Path -LiteralPath $learningDesktopScript) {
    if ([IO.File]::ReadAllText($learningDesktopScript) -ne $learningBody) {
        throw '桌面存在同名的其他脚本，已保留；请先重命名该文件。'
    }
} else {
    [IO.File]::WriteAllText($learningDesktopScript, $learningBody, [Text.Encoding]::ASCII)
}
Write-Output "桌面启动入口已安装：$learningDesktopScript"
