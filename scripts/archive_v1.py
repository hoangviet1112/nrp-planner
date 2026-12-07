"""Chuyển kết quả của NSGA-II-NRP phiên bản 1 (và các biến thể ablation của nó) sang results/runs_v1/.

Phiên bản 2 thay đổi thiết kế thuật toán nên các lần chạy cũ mang cùng tên không còn đúng.
Kết quả phiên bản 1 được GIỮ LẠI (không xóa) để báo cáo quá trình cải tiến.

    python scripts/archive_v1.py          # chạy một lần, trước khi chạy thực nghiệm phiên bản 2
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "runs"
V1 = ROOT / "results" / "runs_v1"
# thư mục (đã đổi "/" thành "_") của NSGA-II-NRP v1 và các biến thể ablation v1
OLD = {"NSGA-II-NRP", "NSGA-II-NRP_no-greedy", "NSGA-II-NRP_no-seed", "NSGA-II-NRP_no-mut",
       "NSGA-II-NRP_no-ls", "NSGA-II-NRP_ls-random", "NSGA-II-NRP_seed-only"}

if (ROOT / "results" / ".v1_archived").exists():
    sys.exit("Đã chuyển trước đó, không làm lại.")
moved = 0
for inst_dir in sorted(p for p in RUNS.glob("*") if p.is_dir()):
    for algo_dir in sorted(p for p in inst_dir.glob("*") if p.is_dir() and p.name in OLD):
        dest = V1 / inst_dir.name / algo_dir.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(algo_dir), str(dest))
        moved += 1
(ROOT / "results" / ".v1_archived").write_text(f"{moved} thư mục\n", encoding="utf-8")
print(f"Đã chuyển {moved} thư mục kết quả phiên bản 1 sang {V1}")
