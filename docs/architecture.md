# NEXUS ADMIN — System Architecture

## 1. Overview

**NEXUS ADMIN** is a centralized, modular laptop management and remote administration platform designed for managing authorized Windows 10/11 laptops (10–12 initially, scalable to 100+) from a single Admin Console, with an architecture that cleanly supports future Linux agents.

All managed devices must be explicitly enrolled by an owner or administrator, approved by an administrator, and remain visibly identifiable and uninstallable on the endpoint. No covert access, hidden persistence, or unauthenticated control is permitted.

## 2. Major Components

### 2.1 NEXUS Management Server (`server/`)
- **Framework**: Python 3.11+ / FastAPI, Uvicorn (ASGI).
- **API**: RESTful JSON API under `/api/v1` with Pydantic v2 validation.
- **Real-Time Transport**: FastAPI WebSockets (`/ws/agent`, `/ws/admin`) over WSS/TLS for live telemetry, command dispatch, and admin dashboard push updates.
- **Database**: SQLAlchemy 2.0 ORM with Alembic migrations.
  - Local development: SQLite (`sqlite+aiosqlite` or synchronous SQLite with WAL mode).
  - Production: PostgreSQL (`postgresql+psycopg`).
- **Security**:
  - Argon2id password hashing (`argon2-cffi`).
  - Short-lived JWT access tokens + rotating refresh tokens.
  - TOTP-based Multi-Factor Authentication (`pyotp`).
  - Role-Based Access Control (RBAC): `super_admin`, `admin`, `operator`, `viewer`.
  - Per-device enrollment & cryptographic device tokens (hashed at rest, revocable).
  - Login rate limiting & account lockout protection.
  - Append-only / tamper-evident Audit Log table.

### 2.2 NEXUS Device Agent (`agent/`)
- **Runtime**: Python 3.11+ (Windows Service / visible tray/status UI + CLI).
- **Visibility & Consent**:
  - Visible Windows system tray indicator and status window showing server URL, device ID, approval state, and active remote session banner.
  - Explicit uninstall / deregistration option.
- **Enrollment Flow**:
  1. User/Admin installs agent and provides Server URL + Enrollment Token (or server fingerprint).
  2. Agent verifies server TLS certificate/fingerprint.
  3. Agent submits hardware/OS metadata (`POST /api/v1/devices/enroll`) and receives a `pending` enrollment ID + one-time claim secret.
  4. Administrator approves the device in the Admin Console.
  5. Agent receives its scoped Device Token, stores it encrypted (DPAPI on Windows / Fernet fallback), and connects via WebSocket.
- **Capabilities**:
  - Telemetry (`psutil`, WMI/platform): CPU, RAM, Disk, Network I/O, Uptime.
  - Process inspection & authorized termination (with admin confirmation).
  - Scoped File Manager: strictly restricted to administrator-configured allowed root directories, with path canonicalization and traversal prevention.
  - Software Inventory: Windows Registry (`Uninstall` keys) + approved `winget` / MSI package operations (no arbitrary shell execution).
  - Power Management: Explicit restart/shutdown/scheduled maintenance with user notification and audit logging.

### 2.3 NEXUS ADMIN Desktop Application (`desktop/`)
- **Shell**: Python + PySide6 (`QMainWindow` + `QWebEngineView` or native bridge) packaging the React/TypeScript frontend into a native Windows desktop application via PyInstaller.
- **Frontend**: React 18 + TypeScript + Vite + Tailwind CSS + Lucide Icons + Recharts.
- **Design System**: Dark-first enterprise UI (Linear / Vercel / Intune inspired) with optional Light theme, responsive layout, real-time WebSocket state updates, confirmation modals for all destructive/privileged actions.

### 2.4 Remote Desktop Integration (`MeshCentral` / Authorized Relay)
- Rather than inventing an insecure custom screen-streaming/input protocol, NEXUS ADMIN integrates with **MeshCentral** (open-source, Apache-2.0, battle-tested remote desktop & WebRTC/WebSocket relay) via its server API / deep-link or embedded session frame:
  - Admin initiates a remote session in NEXUS ADMIN -> server verifies RBAC + device authorization -> creates a `RemoteSession` audit record -> notifies the target agent to display a visible "Remote Session Active by <Admin>" notification -> opens the authenticated MeshCentral session view.
  - Session termination closes the relay token and records end timestamp in `RemoteSession` + `AuditLog`.

## 3. Networking & Deployment

- **LAN & Internet**: Agents initiate outbound HTTPS/WSS connections to the Management Server (no inbound ports required on managed laptops).
- **Reverse Proxy**: Nginx / Caddy / Traefik in front of FastAPI terminating TLS 1.2/1.3.
- **VPN / Relay**: Recommended deployment behind WireGuard / Tailscale or TLS-pinned reverse proxy for internet-connected devices; no unauthenticated public endpoints.

## 4. Database Schema (Normalized)

1. `roles` & `permissions` & `role_permissions`
2. `administrators` (id, username, email, password_hash, totp_secret_encrypted, mfa_enabled, role_id, is_active, failed_login_attempts, locked_until, created_at)
3. `admin_sessions` (id, admin_id, refresh_token_hash, ip_address, user_agent, expires_at, revoked_at)
4. `devices` (id, device_uid, name, description, hostname, os_name, os_version, cpu_model, cpu_cores, ram_total_bytes, storage_total_bytes, storage_available_bytes, network_info_json, agent_version, status, registration_status, last_seen_at, approved_by, approved_at, created_at)
5. `device_credentials` (id, device_id, token_hash, fingerprint, is_revoked, issued_at, revoked_at)
6. `device_groups` & `group_memberships`
7. `device_metrics` (id, device_id, cpu_percent, ram_used_bytes, ram_percent, storage_used_bytes, storage_percent, net_sent_bps, net_recv_bps, uptime_seconds, recorded_at) — indexed on `(device_id, recorded_at)`
8. `remote_sessions` (id, device_id, admin_id, engine, status, started_at, ended_at, termination_reason)
9. `file_transfers` (id, device_id, admin_id, direction, remote_path, file_size, status, bytes_transferred, error_message, created_at, completed_at)
10. `software_inventory` (id, device_id, name, version, publisher, install_date, is_outdated, latest_version, updated_at)
11. `software_operations` (id, device_id, admin_id, action, package_id, package_name, status, output_summary, created_at, completed_at)
12. `audit_logs` (id, timestamp, admin_id, admin_username, device_id, action_type, result, ip_address, metadata_json) — indexed on `(timestamp, action_type, device_id)`
13. `notifications` (id, admin_id, device_id, severity, title, message, is_read, created_at)
14. `server_settings` (key, value_json, updated_at, updated_by)
