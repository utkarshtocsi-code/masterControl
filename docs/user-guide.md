# NEXUS ADMIN — User Guide

## 1. Initial Setup & Login
1. Open the NEXUS ADMIN Console (`http://127.0.0.1:8443` or `NexusAdminConsole.exe`).
2. On first launch, create the **Super-Admin** account (10+ character password).
3. Navigate to **Security Center** to enable **TOTP Multi-Factor Authentication** and create additional `admin`, `operator`, or `viewer` accounts.

## 2. Device Enrollment
1. On each authorized Windows laptop, run:
   ```powershell
   python agent/main.py enroll --server https://your-server:8443 --name "Laptop-01" --allowed-path "C:\Users\Public"
   ```
2. In the Admin Console, open **All Devices** and click **Approve** on the pending device.
3. The agent automatically claims its encrypted token and begins streaming live telemetry.

## 3. Managing Devices
- **Overview**: View fleet health, average CPU/RAM, total storage, and recent administrative activity.
- **Remote Desktop**: Select an online device and click **Connect** to initiate an authorized MeshCentral session (the remote user is notified).
- **File Manager**: Browse permitted directories, upload/download files, create folders, and delete items with confirmation.
- **Software Inventory & Management**: Sync installed Windows applications and deploy approved `winget` packages.
- **Task Manager & Power Management**: Inspect running processes, terminate tasks with confirmation, or schedule graceful restarts/shutdowns.
- **Device Groups**: Organize laptops into groups and review multi-device actions before execution.
