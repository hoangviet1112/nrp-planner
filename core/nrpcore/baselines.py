"""Các phương pháp cơ sở: tìm kiếm ngẫu nhiên và tham lam theo chi phí biên."""
from __future__ import annotations

import time

import numpy as np

from .instance import NRPInstance
from .metrics import hypervolume
from .pareto import nondominated
from .problems import normalize
from .result import RunResult


def random_search(inst: NRPInstance, n_eval: int, seed: int = 0, batch: int = 1000,
                  budgets=(10_000, 20_000, 50_000)) -> RunResult:
    """Lấy mẫu ngẫu nhiên n_eval vector khách hàng; mỗi vector có mật độ p ~ U(0, 1)
    (thay vì p = 0,5 cố định) để mẫu phủ cả vùng chi phí thấp lẫn cao của đường biên.
    Ghi vết HV và chụp kho tại các mốc ngân sách giống các thuật toán tiến hóa."""
    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()
    F_all, Y_all = np.empty((0, 2)), np.empty((0, inst.m), dtype=bool)
    trace, snapshots = [], {}
    done = 0
    while done < n_eval:
        k = min(batch, n_eval - done)
        p = rng.random((k, 1))
        Y = rng.random((k, inst.m)) < p
        profit, cost = inst.evaluate_customers(Y)
        F = normalize(inst, profit, cost)
        F_all, Y_all = nondominated(np.vstack([F_all, F]), np.vstack([Y_all, Y]))
        done += k
        trace.append((done, round(hypervolume(F_all), 6)))
        for b in budgets:
            if str(b) not in snapshots and done >= b:
                snapshots[str(b)] = np.round(F_all, 8).tolist()
    return RunResult.from_customers(inst, "Random", Y_all, n_eval=n_eval, seed=seed,
                                    time_s=time.perf_counter() - t0,
                                    meta={"hv_trace": trace, "snapshots": snapshots})


def greedy_chain(inst: NRPInstance) -> tuple[np.ndarray, list[np.ndarray]]:
    """Tham lam thích nghi: lần lượt thêm khách hàng có tỷ lệ lợi ích / chi phí biên lớn nhất.

    Chi phí biên của khách hàng i = tổng chi phí các yêu cầu trong bao đóng của i chưa được chọn.
    Trả về (chuỗi tập yêu cầu x qua từng bước, danh sách khách hàng đã thêm theo thứ tự).
    Mỗi bước sinh một lời giải nên cả chuỗi là một xấp xỉ đường biên.
    """
    x = np.zeros(inst.n, dtype=bool)
    remaining = np.ones(inst.m, dtype=bool)
    chain = [x.copy()]
    order: list[int] = []
    c = inst.costs.astype(np.float64)
    w = inst.weights.astype(np.float64)
    while remaining.any():
        marginal = inst.A @ (c * (~x))                 # (m,)
        ratio = np.where(marginal > 0, w / np.maximum(marginal, 1e-12), np.inf)
        ratio[~remaining] = -np.inf
        i = int(np.argmax(ratio))
        if ratio[i] == -np.inf:
            break
        x[inst.closures[i]] = True
        # đánh dấu mọi khách hàng đã được đáp ứng (kể cả ngẫu nhiên) là xong
        covered = inst.A @ x.astype(np.float64)
        remaining &= covered < inst.A_size - 1e-9
        order.append(i)
        chain.append(x.copy())
    return np.array(chain), order


def greedy(inst: NRPInstance) -> RunResult:
    t0 = time.perf_counter()
    X, _ = greedy_chain(inst)
    return RunResult.from_requirements(inst, "Greedy", X, n_eval=len(X), seed=0,
                                       time_s=time.perf_counter() - t0)
