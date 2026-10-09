$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $learningRoot 'backend')
try {
    uv run --locked --cache-dir 'D:\pip_tmp\learning-os-uv' pytest -q
    if ($LASTEXITCODE -ne 0) { throw '后端测试失败' }
    uv run --locked --cache-dir 'D:\pip_tmp\learning-os-uv' ruff check src tests
    if ($LASTEXITCODE -ne 0) { throw '后端静态检查失败' }
} finally { Pop-Location }
Push-Location (Join-Path $learningRoot 'web')
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '前端构建失败' }
} finally { Pop-Location }
