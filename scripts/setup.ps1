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
Write-Host '安装完成。v0.3.3 长期验收请先运行 .\scripts\start-v033.ps1 -Check，再以 -Detached 启动 18770。'
Write-Host '原 8000 启动入口和数据边界请参见 README。'
