# Installation & Deployment Guide

## 1. Local Development Setup (Windows)

### Prerequisites
- Python 3.11+ (tested on Python 3.14.5)
- Node.js 20+ & npm

### Backend & Agent Setup
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r server/requirements.txt
.\.venv\Scripts\pip.exe install -r agent/requirements.txt
```

### Frontend Build
```powershell
cd desktop/frontend
npm install
npm run build
cd ../..
```

### Start Server
```powershell
cd server
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8443
```

## 2. Production Deployment (Docker + PostgreSQL + Caddy TLS)
1. Copy `.env.example` to `.env` and generate strong secrets:
   ```powershell
   python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
   python -c "from cryptography.fernet import Fernet; print('FERNET_KEY=' + Fernet.generate_key().decode())"
   ```
2. Update `deployment/configuration/Caddyfile` with your domain name.
3. Launch the stack:
   ```powershell
   cd deployment/docker
   docker compose up -d --build
   ```

## 3. Building Windows Executables
- **Admin Console (`NexusAdminConsole.exe`)**:
  ```powershell
  .\desktop\installer\build_admin_exe.ps1
  ```
- **Device Agent (`NexusDeviceAgent.exe`)**:
  ```powershell
  .\agent\installer\build_agent_exe.ps1
  ```

## 4. Troubleshooting
- **Agent cannot connect**: Verify `server_url` in `%LOCALAPPDATA%\NexusAdminAgent\config.json` and ensure outbound port `443` / `8443` is reachable.
- **Connection rejected (4003)**: The device's credentials were revoked or not yet approved. Re-enroll or approve the device in **All Devices**.
- **File Manager access denied**: Ensure the target path is inside `--allowed-path` configured during agent enrollment.
