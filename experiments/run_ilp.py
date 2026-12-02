"""Chạy ILP ε-constraint cho RQ1 (đường biên chính xác) và RQ3 (khả năng mở rộng).

    python experiments/run_ilp.py --instances nrp1 demo-shop --time-limit 3600
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import ILP_TIME_LIMIT, RESULTS, instance_path  # noqa: E402
from run import expand  # noqa: E402
from nrpcore.ilp import exact_front  # noqa: E402
from nrpcore.instance import NRPInstance  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instances", nargs="+", default=["nrp1"])
    ap.add_argument("--time-limit", type=float, default=ILP_TIME_LIMIT)
    ap.add_argument("--threads", type=int, default=1)
    a = ap.parse_args()
    for name in expand(a.instances):
        out = RESULTS / "ilp" / f"{name}.json"
        if out.exists():
            print(f"{name}: đã có, bỏ qua")
            continue
        inst = NRPInstance.load(instance_path(name))
        r = exact_front(inst, time_limit=a.time_limit, threads=a.threads, verbose=True)
        r.save(out, with_solutions=False)
        print(f"{name}: {r.meta['points']} điểm, hoàn tất={r.meta['complete']}, {r.time_s:.1f}s")
        summary = RESULTS / "ilp" / "summary.json"
        s = json.loads(summary.read_text()) if summary.exists() else {}
        s[name] = {"n": inst.n, "m": inst.m, "time_s": r.time_s, **r.meta}
        summary.write_text(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
