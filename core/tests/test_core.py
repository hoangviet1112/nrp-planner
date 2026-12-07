"""Kiểm thử tính đúng đắn của mô hình, toán tử sửa, ILP và các thuật toán trên bài toán nhỏ."""
import itertools
from pathlib import Path

import numpy as np
import pytest

from nrpcore import algorithms as A
from nrpcore.baselines import greedy, greedy_chain, random_search
from nrpcore.ilp import exact_front
from nrpcore.instance import NRPInstance
from nrpcore.metrics import hypervolume, igd, spread, vargha_delaney_a12
from nrpcore.pareto import nondominated
from nrpcore.problems import normalize

DATA = Path(__file__).resolve().parents[2] / "data"


def tiny(seed=0, n=10, m=7):
    rng = np.random.default_rng(seed)
    costs = rng.integers(1, 9, n)
    deps = [(a, b) for a in range(n) for b in range(a + 1, n) if rng.random() < 0.12]
    req = [sorted(rng.choice(n, rng.integers(1, 4), replace=False).tolist()) for _ in range(m)]
    return NRPInstance(f"tiny{seed}", costs, rng.integers(1, 20, m), req, deps)


def brute_force_front(inst):
    """Liệt kê mọi tập yêu cầu hợp lệ (2^n) để có đường biên chuẩn tuyệt đối."""
    X = np.array(list(itertools.product([0, 1], repeat=inst.n)), dtype=bool)
    valid = (inst.repair_requirements(X) == X).all(axis=1)
    profit, cost = inst.evaluate_requirements(X[valid])
    return nondominated(normalize(inst, profit, cost))


def test_closure_contains_transitive_prereqs():
    inst = NRPInstance("t", [1, 1, 1, 1], [1], [[3]], [(0, 1), (1, 2), (2, 3)])
    assert inst.closures[0].tolist() == [0, 1, 2, 3]


def test_cycle_rejected():
    with pytest.raises(ValueError):
        NRPInstance("t", [1, 1], [1], [[0]], [(0, 1), (1, 0)])


def test_repair_is_idempotent_and_valid():
    inst = tiny(1)
    rng = np.random.default_rng(0)
    X = rng.random((50, inst.n)) < 0.4
    R = inst.repair_requirements(X)
    assert (R >= X).all()                                   # chỉ thêm, không bớt
    assert (inst.repair_requirements(R) == R).all()         # lặp lại không đổi
    for a, b in inst.dependencies:
        assert not np.any(R[:, b] & ~R[:, a])


def test_customer_and_requirement_evaluation_agree():
    inst = tiny(2)
    rng = np.random.default_rng(1)
    Y = rng.random((30, inst.m)) < 0.5
    p1, c1 = inst.evaluate_customers(Y)
    p2, c2 = inst.evaluate_requirements(inst.customers_to_requirements(Y))
    assert (p1 == p2).all() and (c1 == c2).all()
    # lợi ích không nhỏ hơn tổng trọng số của khách hàng đã chọn
    assert (p1 >= Y @ inst.weights).all()


@pytest.mark.parametrize("seed", [0, 3, 7])
def test_ilp_matches_brute_force(seed):
    inst = tiny(seed)
    exact = brute_force_front(inst)
    ilp = exact_front(inst, time_limit=60)
    assert ilp.meta["complete"]
    assert np.allclose(np.sort(ilp.F, axis=0), np.sort(exact, axis=0))


@pytest.mark.parametrize("name", A.ALGORITHMS)
def test_moeas_return_valid_nondominated_solutions(name):
    inst = tiny(4, n=14, m=10)
    r = A.run(name, inst, 2000, seed=1, s=A.Settings(pop_size=20))
    assert len(r.F) >= 1
    assert (nondominated(r.F).shape == r.F.shape)
    profit, cost = inst.evaluate_requirements(r.X)
    assert (profit == r.profit).all() and (cost == r.cost).all()
    assert (inst.repair_requirements(r.X) == r.X).all()
    # không lời giải nào tốt hơn đường biên chính xác
    exact = brute_force_front(inst)
    assert igd(exact, exact) == 0
    assert hypervolume(r.F) <= hypervolume(exact) + 1e-12


def test_greedy_chain_monotone():
    inst = NRPInstance.load(DATA / "classic" / "nrp1.txt")
    chain, order = greedy_chain(inst)
    costs = chain.astype(float) @ inst.costs
    assert np.all(np.diff(costs) >= 0)
    assert len(order) <= inst.m
    assert greedy(inst).F.shape[1] == 2


def test_random_search_respects_budget():
    inst = tiny(5)
    assert random_search(inst, 1234, seed=0).n_eval == 1234


def test_metrics_basic():
    ref = np.array([[0.0, 1.0], [0.5, 0.5], [1.0, 0.0]])
    assert igd(ref, ref) == 0
    assert hypervolume(ref) > hypervolume(ref[:2])
    assert 0 <= spread(ref, ref) <= 1
    assert vargha_delaney_a12([2, 3], [1, 1]) == 1.0


def test_published_instance_sizes():
    """Đối chiếu quy mô với bảng đã công bố (arXiv 2402.04586, Bảng 1)."""
    expected = {"nrp1": (140, 100), "nrp2": (620, 500), "nrp3": (1500, 500), "nrp4": (3250, 750),
                "nrp5": (1500, 1000), "nrp-e1": (3502, 536), "nrp-g4": (2246, 294), "nrp-m2": (4368, 617)}
    for name, (n, m) in expected.items():
        sub = "classic" if name[3] != "-" else "realistic"
        inst = NRPInstance.load(DATA / sub / f"{name}.txt")
        assert (inst.n, inst.m) == (n, m)


def test_synergy_and_union_greedy_valid():
    from nrpcore.baselines import synergy_chain, union_greedy
    inst = tiny(6, n=14, m=10)
    chain = synergy_chain(inst)
    assert (inst.repair_requirements(chain) == chain).all()
    costs = chain.astype(float) @ inst.costs
    assert np.all(np.diff(costs) >= 0)
    exact = brute_force_front(inst)
    assert hypervolume(union_greedy(inst).F) <= hypervolume(exact) + 1e-12


def test_hybrid_never_worse_than_its_greedy_seeds():
    from nrpcore.baselines import union_greedy
    inst = NRPInstance.load(DATA / "classic" / "nrp1.txt")
    r = A.run("NSGA-II-NRP", inst, 3000, seed=0)
    assert hypervolume(r.F) >= hypervolume(union_greedy(inst).F) - 1e-12
    assert r.n_eval <= 3000 + 100   # chuỗi tham lam tính vào ngân sách
