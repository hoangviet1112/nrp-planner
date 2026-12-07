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

from .baselines import greedy_chain, synergy_chain
from .instance import NRPInstance
from .metrics import hypervolume
from .pareto import nondominated
from .problems import CanonicalCustomerRepair, DependencyRepair, make_problem, normalize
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

    def __init__(self, seed_fraction: float = 0.2, synergy: bool = False):
        super().__init__()
        self.seed_fraction = seed_fraction
        self.synergy = synergy

    def _do(self, problem, n_samples, random_state=None, **kwargs):
        rng = random_state if random_state is not None else np.random.default_rng()
        inst: NRPInstance = problem.inst
        k = int(round(self.seed_fraction * n_samples))
        chains = [greedy_chain(inst)[0]] + ([synergy_chain(inst)] if self.synergy else [])
        per = [k // len(chains) + (1 if j < k % len(chains) else 0) for j in range(len(chains))]
        seeds_x = np.vstack([ch[np.unique(np.linspace(0, len(ch) - 1, max(q, 1)).round().astype(int))[:q]]
                             for ch, q in zip(chains, per)])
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


def budget_fill(inst: NRPInstance, y_low: np.ndarray, budget: float, rng, noise: float = 0.1) -> np.ndarray:
    """Lấp khoảng trống theo ngân sách: xuất phát từ lời giải chi phí thấp ``y_low``, lần lượt thêm
    khách hàng theo thứ tự lợi ích / chi phí biên giảm dần (có nhiễu nhỏ để đa dạng), BỎ QUA khách hàng
    làm vượt ``budget`` và thử khách hàng kế tiếp — giống heuristic cho bài toán cái túi.
    Sinh được các điểm Pareto "lõm" nằm giữa hai bước của chuỗi tham lam."""
    c = inst.costs.astype(float)
    w = inst.weights.astype(float)
    y = y_low.astype(bool).copy()
    x = (inst.A.T @ y.astype(float)) > 0
    spent = float(c[x].sum())
    uns = np.flatnonzero(~y)
    if not len(uns):
        return y
    marg = inst.A[uns] @ (c * ~x)
    key = w[uns] / (marg + 1.0) * np.exp(noise * rng.standard_normal(len(uns)))
    for i in uns[np.argsort(-key)]:
        cl = inst.closures[i]
        extra = float(c[cl][~x[cl]].sum())
        if spent + extra <= budget:
            y[i] = True
            x[cl] = True
            spent += extra
    return y


def fill_gaps(inst: NRPInstance, F: np.ndarray, Y: np.ndarray, k: int, per_gap: int, rng) -> np.ndarray:
    """Chọn k khoảng trống lớn nhất (theo chi phí) giữa các điểm kề nhau trên kho lưu trữ và sinh
    ``per_gap`` lời giải bằng budget_fill với ngân sách ngẫu nhiên trong khoảng trống đó."""
    order = np.argsort(F[:, 1])                 # theo chi phí tăng
    if len(order) < 2:
        return np.zeros((0, inst.m), dtype=bool)
    cost = F[order, 1] * inst.total_cost
    gaps = np.diff(cost)
    out = []
    for g in np.argsort(-gaps)[:k]:
        if gaps[g] < 2:
            continue
        lo = order[g]
        for _ in range(per_gap):
            b = rng.uniform(cost[g] + 1, cost[g + 1] - 1)
            out.append(budget_fill(inst, Y[lo], b, rng))
    return np.array(out, dtype=bool) if out else np.zeros((0, inst.m), dtype=bool)


def gap_targets(F: np.ndarray, k: int) -> np.ndarray:
    """Chỉ số các lời giải nằm ở hai đầu của k khoảng trống lớn nhất trên mặt Pareto
    (theo khoảng cách Euclid trong không gian mục tiêu chuẩn hóa), cộng hai điểm cực."""
    order = np.argsort(F[:, 0])
    if len(order) <= 2:
        return order
    gaps = np.linalg.norm(np.diff(F[order], axis=0), axis=1)
    big = np.argsort(-gaps)[: max(1, k // 2)]
    idx = set([order[0], order[-1]])
    for g in big:
        idx.update((order[g], order[g + 1]))
    return np.array(sorted(idx))[:k]


class NSGA2NRP(NSGA2):
    """NSGA-II-NRP: NSGA-II + (1) khởi tạo có hướng + (2) đột biến theo chi phí biên
    + (3) tìm kiếm cục bộ thêm/bớt khách hàng sau mỗi ``ls_every`` thế hệ.

    ``ls_mode``: "random" chọn ngẫu nhiên lời giải trên mặt Pareto để cải thiện;
    "gap" chọn các lời giải ở hai đầu những khoảng trống lớn nhất, nhằm lấp đầy đường biên."""

    def __init__(self, *args, local_search: bool = True, ls_every: int = 10, ls_size: int = 10,
                 ls_mode: str = "gap", **kwargs):
        super().__init__(*args, **kwargs)
        self.local_search = local_search
        self.ls_every = ls_every
        self.ls_size = ls_size
        self.ls_mode = ls_mode

    gap_fill = False
    nrp_archive = None   # ArchiveCallback, gán trong run(); nếu có, tìm kiếm cục bộ lấy mục tiêu từ kho

    def _infill(self):
        off = super()._infill()
        if (self.local_search and self.opt is not None and self.n_gen is not None
                and self.n_gen % self.ls_every == 0):
            if self.nrp_archive is not None and self.nrp_archive.X is not None and len(self.nrp_archive.X):
                Fsrc, Yopt = self.nrp_archive.F, self.nrp_archive.X
            else:
                Fsrc, Yopt = self.opt.get("F"), self.opt.get("X").astype(bool)
            if len(Yopt) > self.ls_size:
                if self.ls_mode == "gap":
                    pick = gap_targets(Fsrc, self.ls_size)
                else:
                    pick = self.random_state.choice(len(Yopt), self.ls_size, replace=False)
                Yopt = Yopt[pick]
            moves = local_moves(self.problem.inst, Yopt)
            if self.gap_fill and self.nrp_archive is not None and self.nrp_archive.X is not None:
                filled = fill_gaps(self.problem.inst, self.nrp_archive.F, self.nrp_archive.X,
                                   self.ls_size, 2, self.random_state)
                if len(filled):
                    moves = np.vstack([moves, filled]) if len(moves) else filled
            if len(moves):
                moves = self.repair(self.problem, Population.new(X=moves)).get("X")
                off = Population.merge(off, Population.new(X=moves))
        return off


# ---------------------------------------------------------------------- lưu trữ ngoài

SNAPSHOT_BUDGETS = (10_000, 20_000, 50_000)   # chụp kho lưu trữ tại các mốc ngân sách này
TRACE_EVERY = 1_000                           # ghi HV của kho mỗi ~1.000 lần đánh giá


class ArchiveCallback(Callback):
    """Giữ mọi lời giải không bị trội đã được đánh giá; ghi vết HV theo số lần đánh giá
    (đường hội tụ) và chụp kho tại các mốc ngân sách để phân tích độ nhạy ngân sách."""

    def __init__(self, budgets=SNAPSHOT_BUDGETS, trace_every: int = TRACE_EVERY):
        super().__init__()
        self.F = np.empty((0, 2))
        self.X = None
        self.trace: list[tuple[int, float]] = []
        self.snapshots: dict[int, list] = {}
        self._budgets = sorted(budgets)
        self._trace_every = trace_every
        self._next_trace = 0
        self.offset = 0   # số lần đánh giá đã dùng trước vòng tiến hóa (chuỗi tham lam)

    def seed_archive(self, F: np.ndarray, X: np.ndarray) -> None:
        self.F, self.X = nondominated(F, X)
        self.offset = len(F)

    def notify(self, algorithm):
        pop = algorithm.off if algorithm.off is not None else algorithm.pop
        F, X = pop.get("F"), pop.get("X").astype(bool)
        if self.X is None:
            self.X = np.empty((0, X.shape[1]), dtype=bool)
        self.F, self.X = nondominated(np.vstack([self.F, F]), np.vstack([self.X, X]))
        self.record(int(algorithm.evaluator.n_eval) + self.offset)

    def record(self, n_eval: int) -> None:
        if n_eval >= self._next_trace:
            self.trace.append((n_eval, round(hypervolume(self.F), 6)))
            self._next_trace = (n_eval // self._trace_every + 1) * self._trace_every
        for b in self._budgets:
            if b not in self.snapshots and n_eval >= b:
                self.snapshots[b] = np.round(self.F, 8).tolist()


# ------------------------------------------------------------------------- nhà máy

# Thuật toán so sánh chính (RQ2). Ba thuật toán chuẩn được chạy với HAI cấu hình khởi tạo:
# - mặc định của thư viện (mỗi bit = 1 với xác suất 0,5), đúng như cách dùng phổ biến;
# - "+DD": khởi tạo mật độ đa dạng giống Random Search, là baseline mạnh hơn và công bằng hơn.
# Hai heuristic xây dựng: Greedy (tỷ lệ lợi ích / chi phí biên, phổ biến trong tài liệu) và
# Greedy-S (tham lam nhận biết cộng hưởng, đề xuất trong đề tài).
MAIN_ALGORITHMS = ["Random", "Greedy", "Greedy-S", "NSGA-II", "SPEA2", "MOEA/D",
                   "NSGA-II+DD", "SPEA2+DD", "MOEA/D+DD", "NSGA-II-NRP"]
# Ablation (RQ4): tắt lần lượt từng thành phần của NSGA-II-NRP.
ABLATION_ALGORITHMS = [
    "NSGA-II-NRP",
    "Greedy-U",                     # chỉ hợp hai chuỗi tham lam, KHÔNG tiến hóa: đo đóng góp của phần tiến hóa
    "NSGA-II-NRP/no-synergy",       # chỉ dùng chuỗi tham lam thường (bỏ Greedy-S)
    "NSGA-II-NRP/no-archive-seed",  # không nạp chuỗi tham lam vào kho, chỉ 20% hạt giống trong quần thể
    "NSGA-II-NRP/no-seed",          # bỏ toàn bộ khởi tạo có hướng
    "NSGA-II-NRP/no-ls",            # bỏ tìm kiếm cục bộ (thêm/bớt và lấp khoảng trống)
    "NSGA-II-NRP/no-gapfill",       # giữ thêm/bớt, bỏ lấp khoảng trống theo ngân sách
    "NSGA-II-NRP/marginal-mut",     # thay đột biến lật bit bằng đột biến theo chi phí biên (phiên bản 1)
    "NSGA-II",                      # mã hóa khách hàng, cấu hình chuẩn
    "NSGA-II/req",                  # mã hóa yêu cầu + sửa phụ thuộc, cấu hình chuẩn
]
DETERMINISTIC = {"Greedy", "Greedy-S", "Greedy-U"}
ALGORITHMS = sorted(set(MAIN_ALGORITHMS + ABLATION_ALGORITHMS) - DETERMINISTIC - {"Random"})


@dataclass
class Settings:
    pop_size: int = 100
    crossover_prob: float = 0.9
    # --- NSGA-II-NRP (phiên bản 2, chốt sau phân tích kết quả phiên bản 1) ---
    seed_fraction: float = 0.2     # tỷ lệ quần thể ban đầu lấy từ các chuỗi tham lam
    synergy_seed: bool = True      # dùng thêm chuỗi tham lam cộng hưởng (Greedy-S)
    greedy_archive: bool = True    # nạp toàn bộ các chuỗi tham lam vào kho lưu trữ (tính vào ngân sách)
    local_search: bool = True
    ls_every: int = 5
    ls_size: int = 20
    ls_mode: str = "gap"
    ls_from_archive: bool = True   # tìm kiếm cục bộ nhắm khoảng trống của kho lưu trữ
    gap_fill: bool = True          # toán tử lấp khoảng trống theo ngân sách
    marginal_mutation: bool = False
    mutation_rate: float = 1.0
    moead_neighbors: int = 15


def variant_settings(name: str, s: Settings) -> Settings:
    """Áp cấu hình của biến thể ablation lên Settings."""
    from dataclasses import replace
    v = name.split("/", 1)[1] if name.startswith("NSGA-II-NRP/") else ""
    return {
        "": s,
        "no-synergy": replace(s, synergy_seed=False),
        "no-archive-seed": replace(s, greedy_archive=False),
        "no-seed": replace(s, seed_fraction=0.0, greedy_archive=False),
        "no-ls": replace(s, local_search=False, gap_fill=False),
        "no-gapfill": replace(s, gap_fill=False),
        "marginal-mut": replace(s, marginal_mutation=True),
    }[v]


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
    if name.startswith("NSGA-II-NRP"):
        v = variant_settings(name, s)
        sampling = (BinaryRandomSampling() if v.seed_fraction == 0
                    else GreedySeededSampling(v.seed_fraction, synergy=v.synergy_seed))
        if v.marginal_mutation:
            common["mutation"] = MarginalCostMutation(rate=v.mutation_rate)
        alg = NSGA2NRP(pop_size=v.pop_size, sampling=sampling, local_search=v.local_search,
                       ls_every=v.ls_every, ls_size=v.ls_size, ls_mode=v.ls_mode, **common)
        alg.gap_fill = v.gap_fill
        return problem, alg
    base, _, opt = name.partition("+")
    sampling = DiverseDensitySampling() if opt == "DD" else BinaryRandomSampling()
    if base in ("NSGA-II", "NSGA-II/req"):
        return problem, NSGA2(pop_size=s.pop_size, sampling=sampling, **common)
    if base == "SPEA2":
        return problem, SPEA2(pop_size=s.pop_size, sampling=sampling, **common)
    if base == "MOEA/D":
        ref = get_reference_directions("uniform", 2, n_partitions=s.pop_size - 1)
        common.pop("eliminate_duplicates")
        return problem, MOEAD(ref, n_neighbors=s.moead_neighbors, prob_neighbor_mating=0.7,
                              sampling=sampling, **common)
    raise ValueError(f"Thuật toán không hỗ trợ: {name}")


def run(name: str, inst: NRPInstance, n_eval: int, seed: int, s: Settings | None = None,
        progress=None) -> RunResult:
    s = s or Settings()
    problem, algorithm = build(name, inst, s)
    cb = ArchiveCallback()
    budget = n_eval
    if isinstance(algorithm, NSGA2NRP):
        s = variant_settings(name, s)
        if s.greedy_archive:
            chain, _ = greedy_chain(inst)
            if s.synergy_seed:
                chain = np.vstack([chain, synergy_chain(inst)])
            Y = (inst.A @ chain.astype(float).T).T >= inst.A_size - 1e-9   # mã hóa khách hàng
            profit, cost = inst.evaluate_requirements(chain)
            cb.seed_archive(normalize(inst, profit, cost), Y)
            budget = n_eval - len(chain)          # chuỗi tham lam tính vào ngân sách
        if s.ls_from_archive or s.gap_fill:
            algorithm.nrp_archive = cb
    if progress is not None:
        orig = cb.notify

        def notify(alg):
            orig(alg)
            progress(alg.evaluator.n_eval + cb.offset, n_eval, cb.F)
        cb.notify = notify
    t0 = time.perf_counter()
    res = minimize(problem, algorithm, ("n_eval", budget), seed=seed, callback=cb, verbose=False)
    elapsed = time.perf_counter() - t0
    used = int(res.algorithm.evaluator.n_eval) + cb.offset
    cb.trace.append((used, round(hypervolume(cb.F), 6)))
    X = problem.to_requirements(cb.X)
    return RunResult.from_requirements(
        inst, name, X, n_eval=used, seed=seed, time_s=elapsed,
        meta={"pop_front": int(len(res.opt)), "hv_trace": cb.trace,
              "snapshots": {str(k): v for k, v in cb.snapshots.items()}})
