# Build Windows executable for NEXUS ADMIN Desktop Console
$ErrorActionPreference = "Stop"
pip install -r desktop/requirements.txt
Set-Location desktop/frontend
npm ci
npm run build
Set-Location ../..
pyinstaller --noconfirm --windowed --onefile --name "NexusAdminConsole" --icon desktop/assets/nexus_admin.ico --add-data "desktop/assets;assets" --paths agent --paths desktop desktop/main.py
Write-Host "Built dist/NexusAdminConsole.exe"
