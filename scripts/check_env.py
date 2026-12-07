"""Kiểm tra môi trường, đo tốc độ máy và ước lượng thời gian chạy toàn bộ thực nghiệm.

    python scripts/check_env.py
Ghi results/environment.json (đưa vào phụ lục báo cáo để bảo đảm khả năng tái lập).
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import warnings
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Console Windows có thể không phải UTF-8: tránh lỗi khi in tiếng Việt
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "experiments"))
warnings.filterwarnings("ignore")


def main() -> None:
    if sys.version_info < (3, 10):
        sys.exit(f"Cần Python >= 3.10, đang dùng {platform.python_version()}")
    from config import ALL_INSTANCES, DEMO, N_EVAL, N_RUNS, RESULTS, instance_path
    from nrpcore import algorithms as A
    from nrpcore.baselines import random_search
    from nrpcore.instance import NRPInstance

    cpu = os.cpu_count() or 1
    env = {
        "python": platform.python_version(), "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(), "processor": platform.processor(), "logical_cpus": cpu,
        "packages": {p: version(p) for p in ("numpy", "scipy", "pymoo", "highspy", "pandas", "matplotlib")},
    }
    try:
        import psutil
        env["ram_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
        env["physical_cpus"] = psutil.cpu_count(logical=False)
    except ImportError:
        pass
    print(json.dumps(env, indent=1, ensure_ascii=False))

    # Đo nhanh trên một bộ lớn (nrp-m2, 4.368 yêu cầu) với 5.000 lần đánh giá rồi ngoại suy.
    inst = NRPInstance.load(instance_path("nrp-m2"))
    probe = 5_000
    per_eval = {}
    print("\nĐang đo tốc độ (khoảng 1 phút)...")
    for name in ["NSGA-II", "SPEA2", "MOEA/D", "NSGA-II-NRP"]:
        t = time.perf_counter()
        A.run(name, inst, probe, seed=0)
        per_eval[name] = (time.perf_counter() - t) / probe
    t = time.perf_counter()
    random_search(inst, probe, seed=0)
    per_eval["Random"] = (time.perf_counter() - t) / probe

    def cost(algo: str) -> float:
        base = algo.split("+")[0].split("/")[0]
        return per_eval.get(algo, per_eval.get(base, per_eval["NSGA-II-NRP"])) * N_EVAL

    algos = set(A.MAIN_ALGORITHMS + A.ABLATION_ALGORITHMS) - A.DETERMINISTIC
    n_inst = len(ALL_INSTANCES) + len(DEMO)
    # bộ lớn nhất làm mốc nên ước lượng là cận trên; trung bình thực tế thấp hơn khoảng 30–40%
    cpu_hours = sum(cost(a) for a in algos) * N_RUNS * n_inst / 3600
    workers = max(1, cpu - 1)
    eff = 0.6 if cpu >= 8 else 0.8   # luồng siêu phân luồng không nhanh bằng nhân thật
    env["estimate"] = {
        "moea_cpu_hours_upper": round(cpu_hours, 1),
        "moea_wall_hours_upper": round(cpu_hours / (workers * eff), 1),
        "recommended_jobs_moea": workers,
        "recommended_jobs_ilp": max(1, cpu // 4),
    }
    print(f"\nƯớc lượng (cận trên) cho {N_RUNS} lần chạy × {n_inst} bộ × {len(algos)} thuật toán "
          f"× {N_EVAL:,} lần đánh giá:")
    print(f"  Thuật toán tiến hóa: ~{cpu_hours:.1f} giờ CPU → ~{env['estimate']['moea_wall_hours_upper']} giờ "
          f"với {workers} tiến trình")
    print(f"  ILP: tối đa 2 giờ/bộ, {env['estimate']['recommended_jobs_ilp']} tiến trình song song")
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "environment.json").write_text(json.dumps(env, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nĐã ghi {RESULTS / 'environment.json'}")


if __name__ == "__main__":
    main()
