"""Chạy tối ưu ở tiến trình nền và theo dõi tiến độ.

Mỗi lần chạy là một tiến trình riêng (thư viện tính toán thuần Python giữ GIL). Tiến độ được ghi vào
một dict dùng chung (multiprocessing.Manager) để API đọc và đẩy cho trình duyệt qua SSE.
"""
from __future__ import annotations

import multiprocessing as mp
import time
import traceback
import uuid
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ALGORITHMS = {
    "NSGA-II-NRP": "Giải thuật đề xuất: NSGA-II lai heuristic tham lam (khuyến nghị)",
    "Greedy-S": "Tham lam nhận biết cộng hưởng (rất nhanh, một lời giải mỗi bước)",
    "Greedy": "Tham lam theo tỷ lệ lợi ích / chi phí biên",
    "NSGA-II": "NSGA-II chuẩn (Deb và cộng sự, 2002)",
    "SPEA2": "SPEA2 chuẩn",
    "MOEA/D": "MOEA/D chuẩn",
    "Random": "Tìm kiếm ngẫu nhiên",
    "ILP": "Quy hoạch nguyên ε-constraint: đường biên CHÍNH XÁC (chậm với dự án lớn)",
}


class Cancelled(Exception):
    pass


def _worker(rid: str, pid: str, inst_dict: dict, algorithm: str, n_eval: int, seed: int,
            time_limit: float, status) -> dict:
    """Chạy trong tiến trình con. Trả về dict kết quả (đã nén lời giải)."""
    from nrpcore import algorithms as A
    from nrpcore.baselines import greedy, random_search, synergy_greedy
    from nrpcore.ilp import exact_front
    from nrpcore.instance import NRPInstance
    from nrpcore.metrics import hypervolume

    from .store import pack

    inst = NRPInstance.from_dict(inst_dict)
    t0 = time.perf_counter()
    trace: list[list[float]] = []

    def check_cancel():
        if status.get(rid, {}).get("cancel"):
            raise Cancelled()

    def progress(done, total, F):
        check_cancel()
        hv = hypervolume(F) if len(F) else 0.0
        trace.append([int(done), round(hv, 6)])
        idx = np.linspace(0, len(F) - 1, min(len(F), 150)).astype(int) if len(F) else []
        pts = [[int(round(f[1] * inst.total_cost)), int(round((1 - f[0]) * inst.total_weight))] for f in F[idx]]
        status[rid] = {**status.get(rid, {}), "state": "running", "done": int(done), "total": int(total),
                       "hv": hv, "front_size": int(len(F)), "preview": pts,
                       "elapsed": round(time.perf_counter() - t0, 1)}

    try:
        if algorithm == "ILP":
            def ilp_progress(points, cost, secs):
                check_cancel()
                status[rid] = {**status.get(rid, {}), "state": "running", "done": int(points), "total": 0,
                               "elapsed": round(secs, 1), "front_size": int(points),
                               "message": f"đã liệt kê {points} điểm Pareto, chi phí hiện tại {cost}"}
            r = exact_front(inst, time_limit=time_limit, progress=ilp_progress)
        elif algorithm == "Greedy":
            r = greedy(inst)
        elif algorithm == "Greedy-S":
            r = synergy_greedy(inst)
        elif algorithm == "Random":
            r = random_search(inst, n_eval, seed=seed)
        else:
            r = A.run(algorithm, inst, n_eval, seed=seed, progress=progress)
    except Cancelled:
        return {"state": "cancelled"}
    order = np.argsort(r.cost)
    X = r.X[order]
    sat = [inst.satisfied_customers(x).tolist() for x in X]
    return {
        "state": "done",
        "time_s": round(time.perf_counter() - t0, 3),
        "n_eval": int(r.n_eval),
        "hv": hypervolume(r.F),
        "points": [[int(c), int(p)] for c, p in zip(r.cost[order], r.profit[order])],
        "solutions": pack(X),
        "satisfied": sat,
        "trace": r.meta.get("hv_trace") or trace,
        "meta": {k: v for k, v in r.meta.items() if k in ("complete", "points", "mean_solve_s")},
    }


class JobManager:
    def __init__(self, workers: int = 2):
        ctx = mp.get_context("spawn")          # chạy được như nhau trên Windows/Linux/macOS
        self.manager = ctx.Manager()
        self.status = self.manager.dict()
        self.pool = ProcessPoolExecutor(max_workers=workers, mp_context=ctx)
        self.futures = {}

    def submit(self, project, inst, algorithm: str, n_eval: int, seed: int, time_limit: float, on_done):
        rid = uuid.uuid4().hex[:10]
        run = {"id": rid, "project_id": project.id, "project_name": project.name, "algorithm": algorithm,
               "n_eval": n_eval, "seed": seed, "time_limit": time_limit, "state": "queued",
               "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "n": inst.n, "m": inst.m,
               "total_cost": inst.total_cost, "total_weight": inst.total_weight}
        self.status[rid] = {"state": "queued", "done": 0, "total": n_eval}
        fut = self.pool.submit(_worker, rid, project.id, inst.to_dict(), algorithm, n_eval, seed,
                               time_limit, self.status)

        def finish(f):
            try:
                res = f.result()
            except Exception as e:  # lỗi trong tiến trình con
                res = {"state": "error", "error": f"{type(e).__name__}: {e}",
                       "traceback": traceback.format_exc()[-2000:]}
            run.update(res)
            self.futures.pop(rid, None)
            on_done(run)
            try:
                self.status[rid] = {**self.status.get(rid, {}), "state": run["state"],
                                    "error": run.get("error")}
            except (OSError, EOFError, BrokenPipeError):   # máy chủ đang tắt
                pass

        self.futures[rid] = fut
        fut.add_done_callback(finish)
        return run

    def cancel(self, rid: str) -> bool:
        fut = self.futures.get(rid)
        if fut is None:
            return False
        if fut.cancel():
            self.status[rid] = {"state": "cancelled"}
            return True
        self.status[rid] = {**self.status.get(rid, {}), "cancel": True}
        return True

    def get(self, rid: str) -> dict | None:
        try:
            s = self.status.get(rid)
        except (OSError, EOFError, BrokenPipeError):
            return None
        return dict(s) if s is not None else None

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.manager.shutdown()
