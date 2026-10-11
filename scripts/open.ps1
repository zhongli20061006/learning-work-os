$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
& (Join-Path $learningRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'open_app.py')
exit $LASTEXITCODE
