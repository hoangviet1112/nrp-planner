"""Các thuật toán tiến hóa đa mục tiêu cho NRP (dựa trên pymoo) và giải thuật đề xuất NSGA-II-NRP.

Mọi thuật toán dùng chung:
- bài toán đã chuẩn hóa hai mục tiêu (problems.py);
- ngân sách dừng là số lần đánh giá hàm mục tiêu (n_eval) để so sánh công bằng;
- một kho lưu trữ ngoài (archive) giữ mọi lời giải không bị trội đã gặp, giống cách
  Random/Greedy được báo cáo, nên kết quả không bị giới hạn bởi kích thước quần thể.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from pymoo.algorithms.moo.moead import MOEAD
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.algorithms.moo.spea2 import SPEA2
from pymoo.core.callback import Callback
from pymoo.core.mutation import Mutation
from pymoo.core.population import Population
from pymoo.core.sampling import Sampling
from pymoo.operators.crossover.pntx import TwoPointCrossover
from pymoo.operators.mutation.bitflip import BitflipMutation
from pymoo.operators.sampling.rnd import BinaryRandomSampling
from pymoo.optimize import minimize
from pymoo.util.ref_dirs import get_reference_directions

from .baselines import greedy_chain
from .instance import NRPInstance
from .pareto import nondominated
from .problems import CanonicalCustomerRepair, DependencyRepair, make_problem
from .result import RunResult

# ----------------------------------------------------------------------------- toán tử


class DiverseDensitySampling(Sampling):
    """Mỗi cá thể có mật độ bit riêng p ~ U(0, 1) để quần thể ban đầu trải dọc trục chi phí."""

    def _do(self, problem, n_samples, random_state=None, **kwargs):
        rng = random_state if random_state is not None else np.random.default_rng()
        p = rng.random((n_samples, 1))
        return rng.random((n_samples, problem.n_var)) < p


class GreedySeededSampling(Sampling):
    """Khởi tạo có hướng: một phần quần thể lấy từ chuỗi lời giải tham lam (rải đều theo
    chi phí), phần còn lại theo mật độ đa dạng."""

    def __init__(self, seed_fraction: float = 0.2):
        super().__init__()
        self.seed_fraction = seed_fraction

    def _do(self, problem, n_samples, random_state=None, **kwargs):
        rng = random_state if random_state is not None else np.random.default_rng()
        inst: NRPInstance = problem.inst
        k = int(round(self.seed_fraction * n_samples))
        chain, _ = greedy_chain(inst)
        idx = np.unique(np.linspace(0, len(chain) - 1, max(k, 1)).round().astype(int))[:k]
        seeds_x = chain[idx]
        if problem.encoding == "customer":
            covered = (inst.A @ seeds_x.astype(float).T).T
            seeds = covered >= inst.A_size - 1e-9
        else:
            seeds = seeds_x
        rest = DiverseDensitySampling()._do(problem, n_samples - len(seeds), random_state=rng)
        return np.vstack([seeds, rest]).astype(bool)


class MarginalCostMutation(Mutation):
    """Đột biến nhận biết phụ thuộc (mã hóa khách hàng).

    Số bước biến đổi ~ 1 + Poisson(rate). Mỗi bước, với xác suất 0,5:
    - THÊM một khách hàng chưa chọn: chọn bằng giải đấu nhị phân theo tỷ lệ
      lợi ích / (chi phí biên + 1), trong đó chi phí biên chỉ tính các yêu cầu chưa có
      (yêu cầu dùng chung với khách hàng đã chọn được miễn phí);
    - BỎ một khách hàng đã chọn: giải đấu nhị phân, ưu tiên khách hàng có tỷ lệ
      lợi ích / chi phí bao đóng thấp.
    Giải đấu (thay vì chọn tốt nhất) giữ tính ngẫu nhiên để không làm sụp đa dạng.
    """

    def __init__(self, rate: float = 1.0, prob: float = 1.0):
        super().__init__(prob=prob)
        self.rate = rate

    def _do(self, problem, X, random_state=None, **kwargs):
        rng = random_state if random_state is not None else np.random.default_rng()
        inst: NRPInstance = problem.inst
        c = inst.costs
        w = inst.weights.astype(float)
        closure_cost = np.array([c[cl].sum() for cl in inst.closures], dtype=float)
        density = w / np.maximum(closure_cost, 1.0)
        Y = X.astype(bool).copy()
        R = inst.customers_to_requirements(Y)
        for t in range(len(Y)):
            y, x = Y[t], R[t]
            for _ in range(1 + rng.poisson(self.rate)):
                sel = np.flatnonzero(y)
                uns = np.flatnonzero(~y)
                add = len(uns) > 0 and (len(sel) == 0 or rng.random() < 0.5)
                if add:
                    cand = rng.choice(uns, size=min(2, len(uns)), replace=False)
                    marg = np.array([c[inst.closures[i]][~x[inst.closures[i]]].sum() for i in cand])
                    score = w[cand] / (marg + 1.0)
                    i = cand[int(np.argmax(score))]
                    y[i] = True
                    x[inst.closures[i]] = True
                elif len(sel):
                    cand = rng.choice(sel, size=min(2, len(sel)), replace=False)
                    i = cand[int(np.argmin(density[cand]))]
                    y[i] = False
                    x = inst.customers_to_requirements(y)[0]
            Y[t] = y
        return Y


# ------------------------------------------------------------------ tìm kiếm cục bộ


def local_moves(inst: NRPInstance, Y: np.ndarray) -> np.ndarray:
    """Với mỗi lời giải (mã hóa khách hàng), sinh hai láng giềng:
    - thêm khách hàng có lợi ích / chi phí biên lớn nhất (đi lên đường biên);
    - bỏ khách hàng có lợi ích / chi phí tiết kiệm được nhỏ nhất (đi xuống đường biên).
    Chi phí tiết kiệm của khách hàng i = tổng chi phí các yêu cầu trong bao đóng của i
    mà không khách hàng đã chọn nào khác cần."""
    c = inst.costs.astype(float)
    w = inst.weights.astype(float)
    out = []
    A = inst.A
    for y in Y:
        y = y.astype(bool)
        x = (A.T @ y.astype(float)) > 0
        uns = np.flatnonzero(~y)
        if len(uns):
            marg = A[uns] @ (c * ~x)
            j = uns[int(np.argmax(w[uns] / (marg + 1.0)))]
            z = y.copy()
            z[j] = True
            out.append(z)
        sel = np.flatnonzero(y)
        if len(sel):
            usage = A.T @ y.astype(float)             # số khách hàng đã chọn cần mỗi yêu cầu
            only = (usage == 1).astype(float)
            saving = A[sel] @ (c * only)
            ok = saving > 0
            if ok.any():
                s = sel[ok]
                j = s[int(np.argmin(w[s] / saving[ok]))]
                z = y.copy()
                z[j] = False
                out.append(z)
    return np.array(out, dtype=bool) if out else np.zeros((0, inst.m), dtype=bool)


class NSGA2NRP(NSGA2):
    """NSGA-II-NRP: NSGA-II + (1) khởi tạo có hướng + (2) đột biến theo chi phí biên
    + (3) tìm kiếm cục bộ thêm/bớt khách hàng trên mặt Pareto sau mỗi ``ls_every`` thế hệ."""

    def __init__(self, *args, local_search: bool = True, ls_every: int = 10, ls_size: int = 10, **kwargs):
        super().__init__(*args, **kwargs)
        self.local_search = local_search
        self.ls_every = ls_every
        self.ls_size = ls_size

    def _infill(self):
        off = super()._infill()
        if (self.local_search and self.opt is not None and self.n_gen is not None
                and self.n_gen % self.ls_every == 0):
            Yopt = self.opt.get("X").astype(bool)
            if len(Yopt) > self.ls_size:
                pick = self.random_state.choice(len(Yopt), self.ls_size, replace=False)
                Yopt = Yopt[pick]
            moves = local_moves(self.problem.inst, Yopt)
            if len(moves):
                moves = self.repair(self.problem, Population.new(X=moves)).get("X")
                off = Population.merge(off, Population.new(X=moves))
        return off


# ---------------------------------------------------------------------- lưu trữ ngoài


class ArchiveCallback(Callback):
    """Giữ mọi lời giải không bị trội đã được đánh giá trong suốt quá trình chạy."""

    def __init__(self):
        super().__init__()
        self.F = np.empty((0, 2))
        self.X = None
        self.history: list[tuple[int, float]] = []   # (n_eval, số điểm trong kho)

    def notify(self, algorithm):
        pop = algorithm.off if algorithm.off is not None else algorithm.pop
        F, X = pop.get("F"), pop.get("X").astype(bool)
        if self.X is None:
            self.X = np.empty((0, X.shape[1]), dtype=bool)
        self.F, self.X = nondominated(np.vstack([self.F, F]), np.vstack([self.X, X]))
        self.history.append((algorithm.evaluator.n_eval, len(self.F)))


# ------------------------------------------------------------------------- nhà máy

ALGORITHMS = [
    "NSGA-II", "SPEA2", "MOEA/D", "NSGA-II-NRP",
    # biến thể ablation
    "NSGA-II-NRP/no-greedy",  # khởi tạo mật độ đa dạng, bỏ hạt giống tham lam
    "NSGA-II-NRP/no-seed",    # bỏ toàn bộ khởi tạo có hướng (về lấy mẫu p = 0,5 như NSGA-II)
    "NSGA-II-NRP/no-mut", "NSGA-II-NRP/no-ls",
    "NSGA-II/req",            # NSGA-II chuẩn với mã hóa theo yêu cầu + sửa phụ thuộc
]
MAIN_ALGORITHMS = ["Random", "Greedy", "NSGA-II", "SPEA2", "MOEA/D", "NSGA-II-NRP"]
ABLATION_ALGORITHMS = ["NSGA-II-NRP", "NSGA-II-NRP/no-greedy", "NSGA-II-NRP/no-seed",
                       "NSGA-II-NRP/no-mut", "NSGA-II-NRP/no-ls", "NSGA-II", "NSGA-II/req"]


@dataclass
class Settings:
    pop_size: int = 100
    crossover_prob: float = 0.9
    seed_fraction: float = 0.2
    mutation_rate: float = 1.0
    ls_every: int = 10
    ls_size: int = 10
    moead_neighbors: int = 15


def build(name: str, inst: NRPInstance, s: Settings | None = None):
    """Trả về (problem, algorithm) cho tên thuật toán."""
    s = s or Settings()
    encoding = "requirement" if name == "NSGA-II/req" else "customer"
    problem = make_problem(inst, encoding)
    repair = DependencyRepair() if encoding == "requirement" else CanonicalCustomerRepair()
    common = dict(
        crossover=TwoPointCrossover(prob=s.crossover_prob),
        mutation=BitflipMutation(prob=1.0, prob_var=1.0 / problem.n_var),
        repair=repair,
        eliminate_duplicates=True,
    )
    if name in ("NSGA-II", "NSGA-II/req"):
        return problem, NSGA2(pop_size=s.pop_size, sampling=BinaryRandomSampling(), **common)
    if name == "SPEA2":
        return problem, SPEA2(pop_size=s.pop_size, sampling=BinaryRandomSampling(), **common)
    if name == "MOEA/D":
        ref = get_reference_directions("uniform", 2, n_partitions=s.pop_size - 1)
        common.pop("eliminate_duplicates")
        return problem, MOEAD(ref, n_neighbors=s.moead_neighbors, prob_neighbor_mating=0.7,
                              sampling=BinaryRandomSampling(), **common)
    if name.startswith("NSGA-II-NRP"):
        variant = name.split("/")[1] if "/" in name else ""
        if variant == "no-seed":
            sampling = BinaryRandomSampling()
        elif variant == "no-greedy":
            sampling = DiverseDensitySampling()
        else:
            sampling = GreedySeededSampling(s.seed_fraction)
        mutation = (BitflipMutation(prob=1.0, prob_var=1.0 / problem.n_var) if variant == "no-mut"
                    else MarginalCostMutation(rate=s.mutation_rate))
        common["mutation"] = mutation
        return problem, NSGA2NRP(pop_size=s.pop_size, sampling=sampling,
                                 local_search=(variant != "no-ls"),
                                 ls_every=s.ls_every, ls_size=s.ls_size, **common)
    raise ValueError(f"Thuật toán không hỗ trợ: {name}")


def run(name: str, inst: NRPInstance, n_eval: int, seed: int, s: Settings | None = None,
        progress=None) -> RunResult:
    problem, algorithm = build(name, inst, s)
    cb = ArchiveCallback()
    if progress is not None:
        orig = cb.notify

        def notify(alg):
            orig(alg)
            progress(alg.evaluator.n_eval, n_eval, cb.F)
        cb.notify = notify
    t0 = time.perf_counter()
    res = minimize(problem, algorithm, ("n_eval", n_eval), seed=seed, callback=cb, verbose=False)
    elapsed = time.perf_counter() - t0
    X = problem.to_requirements(cb.X)
    return RunResult.from_requirements(
        inst, name, X, n_eval=int(res.algorithm.evaluator.n_eval), seed=seed, time_s=elapsed,
        meta={"pop_front": int(len(res.opt)), "archive_history": cb.history[::max(1, len(cb.history) // 50)]})
