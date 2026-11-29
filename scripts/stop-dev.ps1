<#
.SYNOPSIS
    Safely stop only the PolamRaksha development windows launched by start-dev.ps1.
.DESCRIPTION
    Terminates only the PIDs recorded in $env:TEMP\polamraksha-dev-pids.json.
    Never kills unrelated Python, Node.js, Docker, or ngrok processes, and never
    deletes MongoDB volumes or application data.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$PidFile = Join-Path $env:TEMP "polamraksha-dev-pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "[PolamRaksha] No tracked development processes found ($PidFile)." -ForegroundColor Yellow
    exit 0
}

try {
    $raw = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($prop in $raw.PSObject.Properties) {
        $procId = [int]$prop.Value
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            Write-Host "[PolamRaksha] Stopped $($prop.Name) (PID $procId)." -ForegroundColor Cyan
        } else {
            Write-Host "[PolamRaksha] $($prop.Name) (PID $procId) already exited." -ForegroundColor DarkGray
        }
    }
} finally {
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

Write-Host "[PolamRaksha] Tracked dev windows stopped. MongoDB container and data preserved." -ForegroundColor Green
