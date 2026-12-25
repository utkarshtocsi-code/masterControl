# NEXUS ADMIN — 1-Click Local Host + Cloudflare Tunnel Launcher
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

$Cloudflared = Join-Path $PSScriptRoot "cloudflared.exe"
if (-not (Test-Path $Cloudflared)) {
    Write-Host "Downloading cloudflared.exe..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $Cloudflared
}

# Ensure .env exists with strong generated secrets
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    $JwtSecret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object {[char]$_})
    $FernetSeed = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object {[char]$_})
    @"
NEXUS_ENV=production
NEXUS_HOST=127.0.0.1
NEXUS_PORT=8443
DATABASE_URL=sqlite:///./nexus_admin.db
JWT_SECRET_KEY=$JwtSecret
FERNET_KEY=$FernetSeed
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
ENROLLMENT_CODE=MASTER-CONTROL
CORS_ORIGINS=*
"@ | Set-Content -Path $EnvFile -Encoding UTF8
    Write-Host "Created .env with ENROLLMENT_CODE=MASTER-CONTROL" -ForegroundColor Green
}

# Start FastAPI server in background
$Uvicorn = Join-Path $Root ".venv\Scripts\uvicorn.exe"
$ServerDir = Join-Path $Root "server"
Write-Host "Starting NEXUS Management Server on http://127.0.0.1:8443 ..." -ForegroundColor Cyan
$ServerProc = Start-Process -FilePath $Uvicorn -ArgumentList "app.main:app --host 127.0.0.1 --port 8443 --env-file `"$EnvFile`"" -WorkingDirectory $ServerDir -PassThru -WindowStyle Minimized

Start-Sleep -Seconds 3
Write-Host "Starting Cloudflare Tunnel (HTTPS + WSS)..." -ForegroundColor Cyan
Write-Host "Look for the https://....trycloudflare.com URL below!" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop both Tunnel and Server." -ForegroundColor DarkGray

try {
    & $Cloudflared tunnel --url http://127.0.0.1:8443 --no-autoupdate
} finally {
    if ($ServerProc -and -not $ServerProc.HasExited) {
        Stop-Process -Id $ServerProc.Id -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped NEXUS Management Server." -ForegroundColor Yellow
    }
}
