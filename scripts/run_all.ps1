# Chạy toàn bộ thực nghiệm trên Windows (PowerShell). Có thể dừng (Ctrl+C) và chạy lại để tiếp tục.
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -Jobs 12 -IlpJobs 4
param(
    [int]$Jobs = [Math]::Max(1, [Environment]::ProcessorCount - 1),
    [int]$IlpJobs = [Math]::Max(1, [Math]::Floor([Environment]::ProcessorCount / 4)),
    [int]$IlpTimeLimit = 7200
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) { python -m venv .venv }
. .\.venv\Scripts\Activate.ps1
pip install -q -e "core[dev]" psutil tabulate

Write-Host "`n== 1. Kiểm thử ==" -ForegroundColor Cyan
pytest -q core/tests
Write-Host "`n== 2. Kiểm tra môi trường và ước lượng thời gian ==" -ForegroundColor Cyan
python scripts/check_env.py

Write-Host "`n== 3. Thực nghiệm chính (RQ2) ==" -ForegroundColor Cyan
python experiments/run.py --set main --jobs $Jobs
Write-Host "`n== 4. Ablation (RQ4) ==" -ForegroundColor Cyan
python experiments/run.py --set ablation --jobs $Jobs
Write-Host "`n== 5. ILP (RQ1, RQ3) ==" -ForegroundColor Cyan
python experiments/run_ilp.py --jobs $IlpJobs --time-limit $IlpTimeLimit
Write-Host "`n== 6. Tổng hợp bảng và hình ==" -ForegroundColor Cyan
python experiments/analyze.py
Write-Host "`nHoàn tất. Kết quả trong thư mục results\" -ForegroundColor Green
