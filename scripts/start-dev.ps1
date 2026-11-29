<#
.SYNOPSIS
    One-command local development & hackathon startup for PolamRaksha.
.DESCRIPTION
    Starts MongoDB (Docker), FastAPI Backend (8000), Background Worker,
    Restricted Exotel Gateway (8001), Public Tunnel (ngrok --inspect=false),
    and React Frontend (5173) in separate titled windows without printing secrets.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$EnvFile = Join-Path $RepoRoot ".env"
$PidFile = Join-Path $env:TEMP "polamraksha-dev-pids.json"

function Write-Step([string]$Message) {
    Write-Host "[PolamRaksha] $Message" -ForegroundColor Cyan
}

function Fail-Startup([string]$Message) {
    Write-Host "[ERROR] $Message" -ForegroundColor Red
    exit 1
}

# 1. Verify required tools & directories
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Fail-Startup "Docker is not installed or not on PATH."
}
if (-not (Test-Path $VenvPython)) {
    Fail-Startup "Backend virtual environment not found at $VenvPython. Run 'cd backend; uv sync --python 3.12' first."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Fail-Startup "npm is not installed or not on PATH."
}
if (-not (Test-Path $EnvFile)) {
    Fail-Startup ".env not found at $EnvFile. Copy .env.example to .env and configure it first."
}

# 2. Read non-secret tunnel settings from .env (never print secrets)
$TunnelProvider = "ngrok"
$PublicBaseUrl = ""
foreach ($line in Get-Content $EnvFile) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#") -or -not $trimmed.Contains("=")) {
        continue
    }
    $parts = $trimmed.Split("=", 2)
    $key = $parts[0].Trim()
    $val = $parts[1].Trim()
    if ($key -eq "IVR_TUNNEL_PROVIDER" -and $val) { $TunnelProvider = $val.ToLower() }
    if ($key -eq "IVR_PUBLIC_BASE_URL" -and $val) { $PublicBaseUrl = $val.TrimEnd("/") }
}

if ($TunnelProvider -eq "ngrok") {
    if (-not (Get-Command ngrok -ErrorAction SilentlyContinue)) {
        Fail-Startup "ngrok is not installed or not on PATH. Install ngrok and run 'ngrok config add-authtoken <TOKEN>'."
    }
    if (-not $PublicBaseUrl) {
        Fail-Startup "IVR_PUBLIC_BASE_URL is empty in .env. Set your assigned ngrok domain (e.g. https://your-domain.ngrok-free.dev)."
    }
} elseif ($TunnelProvider -eq "cloudflare") {
    if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
        Fail-Startup "cloudflared is not installed or not on PATH."
    }
}

# 3. Ensure Docker daemon & MongoDB replica set are running
Write-Step "Starting MongoDB container via Docker Compose..."
Push-Location $RepoRoot
try {
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail-Startup "Docker daemon is not running. Start Docker Desktop first."
    }
    docker compose up -d mongo | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Fail-Startup "Failed to start MongoDB container."
    }

    Write-Step "Waiting for MongoDB readiness..."
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        $ping = docker compose exec -T mongo mongosh --quiet --eval "db.runCommand({ ping: 1 }).ok" 2>$null
        if ($ping -match "1") {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) {
        Fail-Startup "MongoDB did not become ready within 30 seconds."
    }
} finally {
    Pop-Location
}

# 4. Load existing tracked PIDs to avoid duplicate launches
$Tracked = @{}
if (Test-Path $PidFile) {
    try {
        $raw = Get-Content $PidFile -Raw | ConvertFrom-Json
        foreach ($prop in $raw.PSObject.Properties) {
            if (Get-Process -Id ([int]$prop.Value) -ErrorAction SilentlyContinue) {
                $Tracked[$prop.Name] = [int]$prop.Value
            }
        }
    } catch {
        $Tracked = @{}
    }
}

function Test-PortListening([int]$Port) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return ($null -ne $conn)
}

function Start-ServiceWindow([string]$Key, [string]$Title, [string]$WorkDir, [string]$Command, [int]$Port = 0) {
    if ($Tracked.ContainsKey($Key)) {
        Write-Step "$Title already running (PID $($Tracked[$Key])). Skipping."
        return
    }
    if ($Port -gt 0 -and (Test-PortListening $Port)) {
        Write-Step "Port $Port already in use; skipping duplicate launch of $Title."
        return
    }
    $psCmd = "`$Host.UI.RawUI.WindowTitle = '$Title'; Set-Location '$WorkDir'; $Command"
    $proc = Start-Process powershell -ArgumentList @("-NoExit", "-Command", $psCmd) -PassThru
    $Tracked[$Key] = $proc.Id
    Write-Step "Launched $Title (PID $($proc.Id))."
}

Start-ServiceWindow "backend" "PolamRaksha - Backend API (8000)" $BackendDir ".\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000" 8000
Start-ServiceWindow "worker" "PolamRaksha - Background Worker" $BackendDir ".\.venv\Scripts\python.exe -m app.workers.runner"
Start-ServiceWindow "gateway" "PolamRaksha - Exotel Gateway (8001)" $BackendDir ".\.venv\Scripts\python.exe -m uvicorn app.exotel_gateway:app --host 127.0.0.1 --port 8001 --no-access-log" 8001

if ($TunnelProvider -eq "ngrok") {
    Start-ServiceWindow "tunnel" "PolamRaksha - Public Tunnel (ngrok)" $RepoRoot "ngrok http 127.0.0.1:8001 --url $PublicBaseUrl --inspect=false"
} elseif ($TunnelProvider -eq "cloudflare") {
    Start-ServiceWindow "tunnel" "PolamRaksha - Public Tunnel (cloudflared)" $RepoRoot "cloudflared tunnel --url http://127.0.0.1:8001"
}

Start-ServiceWindow "frontend" "PolamRaksha - Frontend PWA (5173)" $FrontendDir "npm run dev -- --port 5173" 5173

$Tracked | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8
Write-Host ""
Write-Host "PolamRaksha services started:" -ForegroundColor Green
Write-Host "  Frontend PWA     : http://localhost:5173"
Write-Host "  Main API         : http://127.0.0.1:8000 (Swagger: /docs)"
Write-Host "  Exotel Gateway   : http://127.0.0.1:8001/health"
if ($PublicBaseUrl) {
    Write-Host "  Public IVR URL   : $PublicBaseUrl"
}
Write-Host "  Stop command     : .\scripts\stop-dev.ps1"
