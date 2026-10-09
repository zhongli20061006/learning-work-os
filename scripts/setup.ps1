$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $learningRoot 'backend')
try {
    uv sync --locked --cache-dir 'D:\pip_tmp\learning-os-uv'
    if ($LASTEXITCODE -ne 0) { throw 'Python 依赖安装失败' }
} finally { Pop-Location }
Push-Location (Join-Path $learningRoot 'web')
try {
    npm ci --cache 'D:\pip_tmp\learning-os-npm'
    if ($LASTEXITCODE -ne 0) { throw '前端依赖安装失败' }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '前端构建失败' }
} finally { Pop-Location }
Write-Host '安装完成。运行 .\scripts\start.ps1，然后打开 http://127.0.0.1:8000'
