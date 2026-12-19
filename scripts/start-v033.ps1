param([switch]$Check, [switch]$DevFrontend, [switch]$NoBrowser, [switch]$Detached)
$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
$learningPython = Join-Path $learningRoot 'backend\.venv\Scripts\python.exe'
$learningBindingScript = Join-Path $PSScriptRoot 'v033_environment.py'
if ($DevFrontend -and $Detached) { throw 'DevFrontend runs in the current terminal; do not combine it with Detached.' }
$learningPlanText = & $learningPython -B $learningBindingScript
if ($LASTEXITCODE -ne 0) { throw 'v0.3.3 entry preflight failed; no service was started.' }
$learningPlan = $learningPlanText | ConvertFrom-Json
$learningBindings = @{
    LEARNING_OS_DATA_DIR = $learningPlan.data_dir
    LEARNING_OS_HOST = $learningPlan.host
    LEARNING_OS_PORT = [string]$learningPlan.port
    LEARNING_OS_GATEWAY_URL = $learningPlan.gateway_url
    LEARNING_OS_API_ORIGIN = $learningPlan.api_origin
    PYTHONUTF8 = '1'
    DEEPSEEK_API_KEY = ''
    LEARNING_OS_DEEPSEEK_API_KEY = ''
    HTTP_PROXY = ''
    HTTPS_PROXY = ''
    ALL_PROXY = ''
    NO_PROXY = '127.0.0.1,localhost'
}
$learningPrevious = @{}
foreach ($learningName in $learningBindings.Keys) {
    $learningPrevious[$learningName] = [Environment]::GetEnvironmentVariable($learningName, 'Process')
}
$learningExit = 0
try {
    foreach ($learningName in $learningBindings.Keys) {
        [Environment]::SetEnvironmentVariable($learningName, $learningBindings[$learningName], 'Process')
    }
    if ($Check) {
        Write-Output $learningPlanText
    } elseif ($DevFrontend) {
        & (Join-Path $PSScriptRoot 'start.ps1') -NoBrowser -Detached
        if ($LASTEXITCODE -ne 0) { throw 'The v0.3.3 backend did not become ready.' }
        $learningFrontendText = & $learningPython -B $learningBindingScript --frontend-entry
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the private frontend entry.' }
        $learningFrontend = $learningFrontendText | ConvertFrom-Json
        Write-Output ('When Vite is ready, open: ' + $learningFrontend.frontend_entry)
        Push-Location (Join-Path $learningRoot 'web')
        try {
            & npm.cmd run dev -- --host 127.0.0.1 --port $learningPlan.frontend_port --strictPort
            $learningExit = $LASTEXITCODE
        } finally { Pop-Location }
    } else {
        & (Join-Path $PSScriptRoot 'start.ps1') -NoBrowser:$NoBrowser -Detached:$Detached
        $learningExit = $LASTEXITCODE
    }
} finally {
    foreach ($learningName in $learningBindings.Keys) {
        [Environment]::SetEnvironmentVariable($learningName, $learningPrevious[$learningName], 'Process')
    }
}
if ($learningExit -ne 0) { throw "v0.3.3 entry failed with exit code $learningExit." }
