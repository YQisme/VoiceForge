param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('start', 'stop')]
    [string] $Action
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $project '.run'
$statePath = Join-Path $runtime 'vite.json'
$log = Join-Path $runtime 'vite.log'
$errorLog = Join-Path $runtime 'vite-error.log'

function Stop-ProjectProcess($process) {
    & taskkill.exe /PID $process.Id /T /F | Out-Null
    if ($LASTEXITCODE -ne 0 -and -not $process.HasExited) {
        throw "Could not stop project process $($process.Id)."
    }
    if (-not $process.WaitForExit(10000)) {
        throw "Project process $($process.Id) did not exit."
    }
}

try {
    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    $lock = [IO.File]::Open((Join-Path $runtime 'control.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    $process = $null
    if (Test-Path -LiteralPath $statePath) {
        $saved = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        $candidate = Get-Process -Id $saved.pid -ErrorAction SilentlyContinue
        if ($candidate -and $candidate.StartTime.ToUniversalTime().Ticks.ToString() -eq $saved.started) {
            $process = $candidate
        } else {
            Remove-Item -LiteralPath $statePath
        }
    }

    if ($Action -eq 'stop') {
        if ($process) {
            Stop-ProjectProcess $process
            Remove-Item -LiteralPath $statePath
        }
        Write-Host 'Voice Studio is stopped.'
        exit 0
    }

    $url = 'http://localhost:5173/'
    if ($process) {
        Write-Host "Voice Studio is already running at $url"
        exit 0
    }

    $node = (Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
    if (-not (Test-Path -LiteralPath (Join-Path $project 'node_modules/vite/bin/vite.js'))) {
        throw 'Project dependencies are missing. Run yarn install --frozen-lockfile first.'
    }
    $process = Start-Process -FilePath $node -ArgumentList 'node_modules/vite/bin/vite.js' `
        -WorkingDirectory $project -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError $errorLog

    try {
        @{
            pid = $process.Id
            started = $process.StartTime.ToUniversalTime().Ticks.ToString()
        } | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding Ascii

        $deadline = [DateTime]::UtcNow.AddSeconds(30)
        do {
            if ($process.HasExited) { throw 'Vite exited before it was ready.' }
            if (Select-String -LiteralPath $log -Pattern 'Local:.*http://localhost:5173/' -Quiet) {
                Write-Host "Voice Studio is running at $url"
                exit 0
            }
            Start-Sleep -Milliseconds 250
        } while ([DateTime]::UtcNow -lt $deadline)
        throw 'Vite did not start within 30 seconds.'
    } catch {
        if (-not $process.HasExited) { Stop-ProjectProcess $process }
        if (Test-Path -LiteralPath $statePath) { Remove-Item -LiteralPath $statePath }
        throw
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    if (Test-Path -LiteralPath $errorLog) {
        Get-Content -LiteralPath $errorLog -Tail 12 | Write-Host
    }
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
}
