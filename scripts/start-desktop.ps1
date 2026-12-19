# Entry used by the desktop script; report startup failures even with no console.
param([ValidateSet('start.ps1', 'start-v033.ps1')][string]$EntryScript = 'start.ps1')
$ErrorActionPreference = 'Stop'
try {
    & (Join-Path $PSScriptRoot $EntryScript) -Detached
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        $_.Exception.Message, 'Learning OS 启动失败', 'OK', 'Error') | Out-Null
    exit 1
}
