#!/usr/bin/env bash
# Chạy toàn bộ thực nghiệm trên Linux/macOS. Có thể dừng (Ctrl+C) và chạy lại để tiếp tục.
#   bash scripts/run_all.sh                 # tự chọn số tiến trình
#   JOBS=12 ILP_JOBS=4 bash scripts/run_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
CPU=$(python3 -c "import os; print(os.cpu_count() or 2)")
JOBS=${JOBS:-$((CPU > 1 ? CPU - 1 : 1))}
ILP_JOBS=${ILP_JOBS:-$((CPU / 4 > 0 ? CPU / 4 : 1))}
ILP_TIME_LIMIT=${ILP_TIME_LIMIT:-7200}

[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -e "core[dev]" psutil tabulate

echo "== 1. Kiểm thử ==";                         pytest -q core/tests
echo "== 2. Môi trường và ước lượng thời gian =="; python scripts/check_env.py
echo "== 3. Thực nghiệm chính (RQ2) ==";            python experiments/run.py --set main --jobs "$JOBS"
echo "== 4. Ablation (RQ4) ==";                    python experiments/run.py --set ablation --jobs "$JOBS"
echo "== 5. ILP (RQ1, RQ3) ==";                    python experiments/run_ilp.py --jobs "$ILP_JOBS" --time-limit "$ILP_TIME_LIMIT"
echo "== 6. Tổng hợp ==";                          python experiments/analyze.py
echo "Hoàn tất. Kết quả trong results/"
