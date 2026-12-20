# Build Windows executable for NEXUS Device Agent
$ErrorActionPreference = "Stop"
pip install -r agent/requirements.txt pyinstaller
pyinstaller --noconfirm --windowed --onefile --name "NexusDeviceAgent" --paths agent agent/main.py
Write-Host "Built dist/NexusDeviceAgent.exe"
