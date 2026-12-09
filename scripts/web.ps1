# Khởi động công cụ web NRP Planner trên Windows, rồi mở trình duyệt tại http://127.0.0.1:8000
#   powershell -ExecutionPolicy Bypass -File scripts\web.ps1
param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path ".venv")) { python -m venv .venv }
. .\.venv\Scripts\Activate.ps1
pip install -q -e "core[dev]" -r backend\requirements.txt
# Giao diện đã build sẵn trong frontend\dist; nếu có Node.js thì build lại để lấy bản mới nhất.
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location frontend
    if (-not (Test-Path "node_modules")) { npm install --no-audit --no-fund }
    npm run build
    Pop-Location
}
Write-Host "`nNRP Planner: http://127.0.0.1:$Port  (Ctrl+C để dừng)" -ForegroundColor Green
Start-Process "http://127.0.0.1:$Port"
Set-Location backend
python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
