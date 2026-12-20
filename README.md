# NEXUS ADMIN

**NEXUS ADMIN** is a centralized, secure, modular laptop management and remote administration platform built for managing authorized Windows 10 and Windows 11 laptops from a single Admin Console.

## Key Capabilities

- **Centralized Admin Console**: React + TypeScript + Tailwind CSS UI (served via FastAPI or embedded in the PySide6 desktop shell) with Dark/Light themes, real-time WebSocket updates, and Recharts telemetry.
- **Explicit Device Enrollment**: Zero-trust enrollment workflow—devices request registration, wait for explicit administrator approval, and receive DPAPI-protected revocable credentials.
- **Live & Historical Monitoring**: CPU, RAM, Disk, Network I/O, Uptime, and CSV export.
- **Authorized Remote Desktop**: Integrates with **MeshCentral** with explicit session authorization, user-visible session banners, and full audit logging.
- **Path-Jailed File Manager**: Browse, upload, download, create folders, rename, and delete strictly within administrator-approved root directories.
- **Software Inventory & Winget Management**: Windows Registry inventory + approved `winget` install/update/uninstall workflows.
- **Task & Power Management**: Process inspection/termination and explicit restart/shutdown with confirmation dialogs.
- **Security Center & Audit Trail**: Argon2id password hashing, TOTP MFA, RBAC (`super_admin`, `admin`, `operator`, `viewer`), login lockout, and exportable audit logs.

## Quick Start (Local Development)

### 1. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r server/requirements.txt
.\.venv\Scripts\pip.exe install -r agent/requirements.txt

cd desktop/frontend
npm install
npm run build
cd ../..
```

### 2. Configure Environment
```powershell
copy .env.example .env
# Edit .env and set strong JWT_SECRET_KEY and FERNET_KEY values
```

### 3. Start the NEXUS Management Server
```powershell
cd server
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8443
```
Open `http://127.0.0.1:8443` in your browser (or launch the PySide6 desktop app via `python desktop/main.py`) and complete the **Initial Super-Admin Setup**.

### 4. Enroll & Run the First Device Agent
```powershell
.\.venv\Scripts\python.exe agent/main.py enroll --server http://127.0.0.1:8443 --name "Office-Laptop-01"
# Approve "Office-Laptop-01" in the Admin Console -> All Devices
.\.venv\Scripts\python.exe agent/main.py run
```

## Documentation
- [Architecture](docs/architecture.md)
- [Installation & Deployment](docs/installation.md)
- [User Guide](docs/user-guide.md)
- [Security Architecture](docs/security.md)
