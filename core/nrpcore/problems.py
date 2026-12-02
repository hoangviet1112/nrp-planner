"""Bài toán NRP dưới dạng pymoo Problem (hai mục tiêu, cùng chiều cực tiểu, đã chuẩn hóa).

f1 = 1 - lợi_ích / tổng_lợi_ích   (cực tiểu  <=> cực đại lợi ích)
f2 = chi_phí / tổng_chi_phí         (cực tiểu chi phí)

Chuẩn hóa về [0, 1] giúp mọi thuật toán (đặc biệt MOEA/D) nhìn thấy hai mục tiêu cùng thang đo.
"""
from __future__ import annotations

import numpy as np
from pymoo.core.problem import Problem
from pymoo.core.repair import Repair

from .instance import NRPInstance


def normalize(inst: NRPInstance, profit, cost) -> np.ndarray:
    profit = np.asarray(profit, dtype=float)
    cost = np.asarray(cost, dtype=float)
    return np.column_stack([1.0 - profit / inst.total_weight, cost / inst.total_cost])


def denormalize(inst: NRPInstance, F) -> tuple[np.ndarray, np.ndarray]:
    F = np.atleast_2d(F)
    profit = np.rint((1.0 - F[:, 0]) * inst.total_weight).astype(np.int64)
    cost = np.rint(F[:, 1] * inst.total_cost).astype(np.int64)
    return profit, cost


class CustomerEncodedNRP(Problem):
    """Mã hóa (b): nhiễm sắc thể là vector m bit chọn khách hàng; luôn hợp lệ."""

    encoding = "customer"

    def __init__(self, inst: NRPInstance):
        super().__init__(n_var=inst.m, n_obj=2, xl=0, xu=1, vtype=bool)
        self.inst = inst

    def to_requirements(self, X) -> np.ndarray:
        return self.inst.customers_to_requirements(X)

    def _evaluate(self, X, out, *args, **kwargs):
        profit, cost = self.inst.evaluate_customers(X)
        out["F"] = normalize(self.inst, profit, cost)


class RequirementEncodedNRP(Problem):
    """Mã hóa (a): nhiễm sắc thể là vector n bit chọn yêu cầu; cần toán tử sửa phụ thuộc."""

    encoding = "requirement"

    def __init__(self, inst: NRPInstance):
        super().__init__(n_var=inst.n, n_obj=2, xl=0, xu=1, vtype=bool)
        self.inst = inst

    def to_requirements(self, X) -> np.ndarray:
        return np.atleast_2d(X).astype(bool)

    def _evaluate(self, X, out, *args, **kwargs):
        X = self.inst.repair_requirements(X)  # an toàn: đánh giá luôn trên lời giải hợp lệ
        profit, cost = self.inst.evaluate_requirements(X)
        out["F"] = normalize(self.inst, profit, cost)


class CanonicalCustomerRepair(Repair):
    """Chuẩn hóa nhiễm sắc thể khách hàng: y := tập khách hàng thực sự được đáp ứng bởi x(y).

    Hai vector y khác nhau nhưng cho cùng tập yêu cầu sẽ trở thành một, giúp loại trùng lặp
    và để các toán tử biến đổi làm việc trên đúng trạng thái lời giải.
    """

    def _do(self, problem, X, **kwargs):
        inst: NRPInstance = problem.inst
        R = inst.customers_to_requirements(X).astype(np.float64)
        covered = (inst.A @ R.T).T
        return covered >= inst.A_size - 1e-9


class DependencyRepair(Repair):
    """Sửa vector yêu cầu: thêm mọi yêu cầu tiên quyết còn thiếu (Lamarck — lưu lại vào nhiễm sắc thể)."""

    def _do(self, problem, X, **kwargs):
        return problem.inst.repair_requirements(X)


def make_problem(inst: NRPInstance, encoding: str = "customer") -> Problem:
    if encoding == "customer":
        return CustomerEncodedNRP(inst)
    if encoding == "requirement":
        return RequirementEncodedNRP(inst)
    raise ValueError(f"Mã hóa không hợp lệ: {encoding}")
