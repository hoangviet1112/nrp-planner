"""Các phương pháp cơ sở: tìm kiếm ngẫu nhiên và tham lam theo chi phí biên."""
from __future__ import annotations

import time

import numpy as np
from scipy import sparse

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


def synergy_chain(inst: NRPInstance) -> np.ndarray:
    """Tham lam nhận biết cộng hưởng: mỗi bước chọn khách hàng i có tỷ lệ
    (lợi ích THỰC tăng thêm) / (chi phí biên) lớn nhất, trong đó lợi ích thực tăng thêm gồm cả
    các khách hàng khác được đáp ứng kéo theo vì nhu cầu còn thiếu của họ nằm trọn trong của i.
    Trả về chuỗi tập yêu cầu qua từng bước (mỗi bước là một lời giải)."""
    A = inst.A.tocsr()
    c = inst.costs.astype(float)
    w = inst.weights.astype(float)
    x = np.zeros(inst.n, dtype=bool)
    chain = [x.copy()]
    sat = inst.A_size == 0
    while not sat.all():
        missing = A.multiply(sparse.csr_matrix((~x).astype(float))).tocsr()
        marg = missing @ c
        need = np.asarray(missing.sum(axis=1)).ravel()
        inter = (missing @ missing.T).tocoo()           # số yêu cầu còn thiếu chung giữa i và j
        ok = (inter.data >= need[inter.col] - 1e-9) & ~sat[inter.col]
        gain = np.zeros(inst.m)
        np.add.at(gain, inter.row[ok], w[inter.col[ok]])
        score = np.where(marg > 0, gain / np.maximum(marg, 1e-12), np.inf)
        score[sat] = -np.inf
        i = int(np.argmax(score))
        x[inst.closures[i]] = True
        sat = (A @ x.astype(float)) >= inst.A_size - 1e-9
        chain.append(x.copy())
    return np.array(chain)


def synergy_greedy(inst: NRPInstance) -> RunResult:
    t0 = time.perf_counter()
    X = synergy_chain(inst)
    return RunResult.from_requirements(inst, "Greedy-S", X, n_eval=len(X), seed=0,
                                       time_s=time.perf_counter() - t0)


def union_greedy(inst: NRPInstance) -> RunResult:
    """Hợp hai chuỗi tham lam (Greedy và Greedy-S), không tiến hóa — mốc đo đóng góp của phần tiến hóa."""
    t0 = time.perf_counter()
    X = np.vstack([greedy_chain(inst)[0], synergy_chain(inst)])
    return RunResult.from_requirements(inst, "Greedy-U", X, n_eval=len(X), seed=0,
                                       time_s=time.perf_counter() - t0)
