"""Chạy hàng loạt thực nghiệm; mỗi lần chạy lưu một tệp JSON nên có thể dừng và chạy tiếp.

Ví dụ:
    python experiments/run.py --set main --instances nrp1 nrp2 --runs 30 --jobs 8
    python experiments/run.py --set ablation --instances classic --runs 30 --jobs 8
    python experiments/run.py --algos NSGA-II-NRP --instances nrp1 --runs 3   # chạy thử
"""
from __future__ import annotations

import argparse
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

import warnings  # noqa: E402

warnings.filterwarnings("ignore")

from config import ALL_INSTANCES, CLASSIC, DEMO, N_EVAL, N_RUNS, REALISTIC, RESULTS, instance_path, safe  # noqa: E402
from nrpcore import algorithms as A  # noqa: E402
from nrpcore.baselines import greedy, random_search, synergy_greedy, union_greedy  # noqa: E402
from nrpcore.instance import NRPInstance  # noqa: E402


def out_path(inst: str, algo: str, seed: int) -> Path:
    return RESULTS / "runs" / inst / safe(algo) / f"seed{seed:02d}.json"


def one(inst_name: str, algo: str, seed: int, n_eval: int) -> tuple[str, str, int, float]:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    inst = NRPInstance.load(instance_path(inst_name))
    if algo == "Random":
        r = random_search(inst, n_eval, seed=seed)
    elif algo == "Greedy":
        r = greedy(inst)
    elif algo == "Greedy-S":
        r = synergy_greedy(inst)
    elif algo == "Greedy-U":
        r = union_greedy(inst)
    else:
        r = A.run(algo, inst, n_eval, seed=seed)
    r.save(out_path(inst_name, algo, seed), with_solutions=False)
    return inst_name, algo, seed, r.time_s


def expand(names: list[str]) -> list[str]:
    out = []
    for n in names:
        out += {"classic": CLASSIC, "realistic": REALISTIC, "all": ALL_INSTANCES, "demo": DEMO}.get(n, [n])
    return list(dict.fromkeys(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["main", "ablation"], default=None)
    ap.add_argument("--algos", nargs="*", default=None)
    ap.add_argument("--instances", nargs="+", default=["demo", "all"])
    ap.add_argument("--runs", type=int, default=N_RUNS)
    ap.add_argument("--n-eval", type=int, default=N_EVAL)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--force", action="store_true", help="chạy lại cả những lần đã có kết quả")
    a = ap.parse_args()

    algos = a.algos or (A.ABLATION_ALGORITHMS if a.set == "ablation" else A.MAIN_ALGORITHMS)
    tasks = []
    for inst in expand(a.instances):
        for algo in algos:
            seeds = [0] if algo in A.DETERMINISTIC else range(a.runs)   # thuật toán tất định chạy 1 lần
            for s in seeds:
                if a.force or not out_path(inst, algo, s).exists():
                    tasks.append((inst, algo, s, a.n_eval))
    print(f"{len(tasks)} lần chạy cần thực hiện, {a.jobs} tiến trình song song")
    t0 = time.time()
    done = 0
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(one, *t) for t in tasks]
        for f in as_completed(futs):
            inst, algo, seed, ts = f.result()
            done += 1
            if done % 10 == 0 or done == len(tasks):
                el = time.time() - t0
                eta = el / done * (len(tasks) - done)
                print(f"[{done}/{len(tasks)}] {inst} {algo} seed={seed} {ts:.1f}s | "
                      f"đã chạy {el/60:.1f} phút, còn ~{eta/60:.1f} phút", flush=True)


if __name__ == "__main__":
    main()
