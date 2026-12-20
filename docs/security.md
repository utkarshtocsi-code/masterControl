# NEXUS ADMIN — Security Architecture

1. **Authentication & Passwords**:
   - Passwords are hashed using **Argon2id** (`argon2-cffi`). No plaintext or hardcoded credentials exist.
   - Short-lived JWT access tokens (15m default) + rotating, server-side revocable refresh tokens.
   - Account lockout after configurable failed login attempts.
   - TOTP-based Multi-Factor Authentication (`pyotp`) with Fernet-encrypted secrets at rest.

2. **Authorization (RBAC)**:
   - Four built-in roles: `super_admin`, `admin`, `operator`, `viewer` with granular permission checks (`devices:approve`, `remote:session`, `files:write`, `power:manage`, `security:manage`, etc.).

3. **Device Identity & Transparency**:
   - Outbound-only WebSocket/HTTPS from agents to the Management Server (no inbound firewall ports on laptops).
   - Explicit two-step enrollment: `POST /devices/enroll` -> Admin Approval -> `POST /devices/enroll/{uid}/claim`.
   - Device tokens are hashed with SHA-256 on the server and protected with Windows **DPAPI** (`CryptProtectData`) on the endpoint.
   - Agents are visible, identifiable, and cleanly uninstallable (`agent/main.py uninstall`).

4. **Command & Path Safety**:
   - File Manager strictly enforces `Path.resolve().relative_to(allowed_root)` to prevent directory traversal.
   - Software management accepts only validated `winget` package IDs (`^[a-zA-Z0-9._-]{2,128}$`)—arbitrary shell execution is never permitted.
   - All privileged actions are recorded in the `audit_logs` table with timestamp, admin identity, IP address, and metadata.
