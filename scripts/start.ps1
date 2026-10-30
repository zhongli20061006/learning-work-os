param([switch]$NoBrowser, [switch]$Detached)
$ErrorActionPreference = 'Stop'
$learningRoot = Split-Path -Parent $PSScriptRoot
$learningPython = Join-Path $learningRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $learningPython)) {
    throw '请先运行 .\scripts\setup.ps1 安装依赖。'
}
$learningVenvConfig = Join-Path $learningRoot 'backend\.venv\pyvenv.cfg'
$learningHome = @(Get-Content -LiteralPath $learningVenvConfig | Where-Object { $_ -match '^home = ' })
if ($learningHome.Count -ne 1) { throw '项目 venv 配置不完整，请检查 pyvenv.cfg。' }
$learningBasePython = Join-Path $learningHome[0].Substring(7) 'python.exe'
if (-not [IO.Path]::IsPathRooted($learningBasePython) -or -not (Test-Path -LiteralPath $learningBasePython -PathType Leaf)) {
    throw '项目基础 Python 不存在；不会退回系统 Python。'
}
$learningPreviousLauncher = [Environment]::GetEnvironmentVariable('__PYVENV_LAUNCHER__', 'Process')
try {
    $env:__PYVENV_LAUNCHER__ = $learningPython
    $learningArguments = @('-I', '-B', (Join-Path $PSScriptRoot 'serve.py'))
    if (-not $NoBrowser) { $learningArguments += '--open' }
    if ($Detached) {
        $learningLogDir = & $learningBasePython -I -B (Join-Path $PSScriptRoot 'serve.py') --control-dir
        if ($LASTEXITCODE -ne 0 -or -not [IO.Path]::IsPathRooted($learningLogDir)) {
            throw '无法解析本实例的控制目录；不会启动服务。'
        }
        New-Item -ItemType Directory -Path $learningLogDir -Force | Out-Null
        $learningLaunchTag = [Guid]::NewGuid().ToString('N')
        $learningStdout = Join-Path $learningLogDir ($learningLaunchTag + '.stdout.log')
        $learningStderr = $learningStdout
        # Start-Process joins ArgumentList; quote the fixed script path explicitly.
        $learningDetachedArguments = @('-I', '-B', ('"' + (Join-Path $PSScriptRoot 'serve.py') + '"'),
            '--log-file', ('"' + $learningStdout + '"'))
        if (-not $NoBrowser) { $learningDetachedArguments += '--open' }
        $learningChild = Start-Process -FilePath $learningBasePython -ArgumentList $learningDetachedArguments `
            -WorkingDirectory $learningRoot -WindowStyle Hidden -PassThru
        # Cache the process handle before a quick reopen child exits. Windows
        # PowerShell 5.1 can otherwise leave ExitCode null on a returned Process.
        $learningChildHandle = $learningChild.Handle
        $learningChildCreated = $learningChild.StartTime.ToUniversalTime().ToFileTimeUtc()
        # Includes the supervisor's 25s startup and bounded failure cleanup.
        $learningDeadline = [DateTime]::UtcNow.AddSeconds(70)
        $learningStarted = $false
        while ([DateTime]::UtcNow -lt $learningDeadline) {
            $learningChild.Refresh()
            if ($learningChild.HasExited) {
                $learningChild.WaitForExit()
                if ($learningChild.ExitCode -ne 0) {
                    throw "启动失败。请查看日志：$learningStderr"
                }
                $learningStarted = $true
                break
            }
            $learningInstancePath = Join-Path $learningLogDir 'instance.json'
            if (Test-Path -LiteralPath $learningInstancePath) {
                try {
                    $learningInstance = Get-Content -LiteralPath $learningInstancePath -Raw | ConvertFrom-Json
                    if ($learningInstance.supervisor.pid -eq $learningChild.Id -and
                        [Int64]$learningInstance.supervisor.created -eq $learningChildCreated -and
                        $learningInstance.ready) {
                        $learningStarted = $true
                        break
                    }
                } catch { } # atomic publication can race an antivirus file handle
            }
            Start-Sleep -Milliseconds 150
        }
        if (-not $learningStarted) { throw "启动仍未就绪。请查看日志：$learningStderr" }
        $learningExit = 0
    } else {
        & $learningBasePython @learningArguments
        $learningExit = $LASTEXITCODE
    }
} finally {
    [Environment]::SetEnvironmentVariable('__PYVENV_LAUNCHER__', $learningPreviousLauncher, 'Process')
}
exit $learningExit
