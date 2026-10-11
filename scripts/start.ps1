$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
$learningPython = Join-Path $learningRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $learningPython)) {
    throw '请先运行 .\scripts\setup.ps1 安装依赖。'
}
& $learningPython (Join-Path $PSScriptRoot 'serve.py') --open
exit $LASTEXITCODE
