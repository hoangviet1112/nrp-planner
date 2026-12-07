# Chạy lại phần thực nghiệm cho NSGA-II-NRP phiên bản 2 (các baseline và ILP đã có giữ nguyên).
#   powershell -ExecutionPolicy Bypass -File scripts\run_v2.ps1
param([int]$Jobs = [Math]::Max(1, [Environment]::ProcessorCount - 1))
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
Set-Location (Split-Path $PSScriptRoot -Parent)
. .\.venv\Scripts\Activate.ps1
pip install -q -e "core[dev]"
pytest -q core/tests
if ($LASTEXITCODE -ne 0) { throw "Kiểm thử thất bại" }
python scripts/archive_v1.py
python experiments/run.py --set main --jobs $Jobs
if ($LASTEXITCODE -ne 0) { throw "Lỗi khi chạy bộ chính" }
python experiments/run.py --set ablation --jobs $Jobs
if ($LASTEXITCODE -ne 0) { throw "Lỗi khi chạy ablation" }
python experiments/analyze.py
Write-Host "`nHoàn tất. Nén thư mục results và gửi lại." -ForegroundColor Green
