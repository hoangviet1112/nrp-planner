"""Chạy ILP ε-constraint cho RQ1 (đường biên chính xác) và RQ3 (khả năng mở rộng).

Mỗi bộ dữ liệu chạy trong một tiến trình riêng (HiGHS 1 luồng), có giới hạn thời gian.
Bộ nào hết giờ vẫn lưu phần đường biên đã tìm được (vùng lợi ích cao) để góp vào tập tham chiếu.

    python experiments/run_ilp.py --instances all --time-limit 7200 --jobs 6
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

# Console Windows có thể không phải UTF-8: tránh lỗi khi in tiếng Việt
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import ILP_TIME_LIMIT, RESULTS, instance_path  # noqa: E402
from run import expand  # noqa: E402
from nrpcore.ilp import exact_front  # noqa: E402
from nrpcore.instance import NRPInstance  # noqa: E402


def one(name: str, time_limit: float) -> tuple[str, dict]:
    inst = NRPInstance.load(instance_path(name))
    r = exact_front(inst, time_limit=time_limit, threads=1)
    r.save(RESULTS / "ilp" / f"{name}.json")
    return name, {"n": inst.n, "m": inst.m, "time_s": round(r.time_s, 2),
                  **{k: v for k, v in r.meta.items() if k != "trace"}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instances", nargs="+", default=["demo-shop", "all"])
    ap.add_argument("--time-limit", type=float, default=ILP_TIME_LIMIT)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    names = [n for n in expand(a.instances)
             if a.force or not (RESULTS / "ilp" / f"{n}.json").exists()]
    # bộ nhỏ chạy trước để có kết quả sớm
    names.sort(key=lambda n: NRPInstance.load(instance_path(n)).n)
    print(f"ILP cho {len(names)} bộ dữ liệu, giới hạn {a.time_limit:.0f}s/bộ, {a.jobs} tiến trình")
    (RESULTS / "ilp").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(one, n, a.time_limit): n for n in names}
        for f in as_completed(futs):
            name, info = f.result()
            print(f"[{(time.time()-t0)/60:6.1f} phút] {name}: {info['points']} điểm, "
                  f"hoàn tất={info['complete']}, {info['time_s']:.0f}s", flush=True)
    summary = {}
    for p in sorted((RESULTS / "ilp").glob("*.json")):
        if p.name == "summary.json":
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        summary[p.stem] = {"time_s": d["time_s"], **{k: v for k, v in d["meta"].items() if k != "trace"}}
    (RESULTS / "ilp" / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
