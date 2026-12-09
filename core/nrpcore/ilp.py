"""Lời giải chính xác bằng quy hoạch nguyên tuyến tính (ILP) với phương pháp ε-constraint.

Mô hình: biến nhị phân x_j (chọn yêu cầu j), y_i (khách hàng i được đáp ứng)
    y_i <= x_j        với mọi j thuộc bao đóng phụ thuộc của R_i
    x_b <= x_a        với mọi phụ thuộc (a, b)
    sum c_j x_j <= eps

Mỗi điểm Pareto được tìm bằng MỘT lần giải với mục tiêu từ điển (lexicographic) gộp:
    min  -W * sum w_i y_i + sum c_j x_j ,   W = tổng chi phí + 1
Vì lợi ích và chi phí đều nguyên, tăng 1 đơn vị lợi ích luôn đáng giá hơn toàn bộ chi phí,
nên nghiệm tối ưu là: lợi ích lớn nhất với chi phí <= eps, và chi phí nhỏ nhất ở mức lợi ích đó.
Sau đó đặt eps = chi phí tìm được - 1 và lặp, cho tới khi eps < 0. Kết quả là TOÀN BỘ
đường biên Pareto (các điểm không bị trội phân biệt) nếu không hết thời gian.
"""
from __future__ import annotations

import time

import highspy
import numpy as np

from .instance import NRPInstance
from .result import RunResult


def _build(inst: NRPInstance, threads: int = 1) -> tuple[highspy.Highs, int]:
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_abs_gap", 0.5)       # mục tiêu nguyên -> khe < 1 là tối ưu
    h.setOptionValue("threads", threads)
    n, m = inst.n, inst.m
    W = float(inst.total_cost + 1)
    cost = np.concatenate([inst.costs.astype(float), -W * inst.weights.astype(float)])
    inf = highspy.kHighsInf
    h.addCols(n + m, cost, np.zeros(n + m), np.ones(n + m), 0, np.array([], np.int32),
              np.array([], np.int32), np.array([], float))
    h.changeColsIntegrality(n + m, np.arange(n + m, dtype=np.int32),
                            np.full(n + m, highspy.HighsVarType.kInteger))
    # y_i - x_j <= 0
    rows_i, rows_j = [], []
    for i, cl in enumerate(inst.closures):
        rows_i.extend([i] * len(cl))
        rows_j.extend(cl.tolist())
    pairs = [(n + i, j) for i, j in zip(rows_i, rows_j)] + [(b, a) for a, b in inst.dependencies]
    k = len(pairs)
    if k:
        starts = np.arange(0, 2 * k, 2, dtype=np.int32)
        idx = np.array([v for p in pairs for v in p], dtype=np.int32)
        val = np.tile([1.0, -1.0], k)
        h.addRows(k, np.full(k, -inf), np.zeros(k), 2 * k, starts, idx, val)
    # hàng ngân sách
    h.addRows(1, np.array([-inf]), np.array([float(inst.total_cost)]), n,
              np.array([0], np.int32), np.arange(n, dtype=np.int32), inst.costs.astype(float))
    return h, k  # chỉ số hàng ngân sách = k


def exact_front(inst: NRPInstance, time_limit: float = 600.0, threads: int = 1,
                verbose: bool = False, progress=None) -> RunResult:
    """Liệt kê toàn bộ đường biên Pareto. ``meta['complete']`` cho biết đã xong hay hết giờ.
    ``progress(số_điểm, chi_phí_vừa_tìm, giây)`` được gọi sau mỗi điểm (dùng cho giao diện web)."""
    t0 = time.perf_counter()
    h, budget_row = _build(inst, threads)
    n = inst.n
    eps = inst.total_cost
    sols: list[np.ndarray] = []
    solve_times: list[float] = []
    trace: list[tuple[float, int]] = []   # (giây, số điểm đã tìm) — đường tiến độ cho RQ3
    complete = True
    while eps >= 0:
        left = time_limit - (time.perf_counter() - t0)
        if left <= 0:
            complete = False
            break
        h.setOptionValue("time_limit", left)
        h.changeRowBounds(budget_row, -highspy.kHighsInf, float(eps))
        ts = time.perf_counter()
        h.run()
        solve_times.append(time.perf_counter() - ts)
        status = h.getModelStatus()
        if status != highspy.HighsModelStatus.kOptimal:
            complete = False
            break
        col = np.array(h.getSolution().col_value)
        x = col[:n] > 0.5
        c = int(inst.costs[x].sum())
        sols.append(x)
        trace.append((round(time.perf_counter() - t0, 3), len(sols)))
        if progress is not None:
            progress(len(sols), c, time.perf_counter() - t0)   # có thể ném ngoại lệ để hủy
        if verbose and len(sols) % 50 == 0:
            print(f"  {inst.name}: {len(sols)} điểm, eps={eps}, {time.perf_counter() - t0:.1f}s")
        if c == 0:
            break
        eps = c - 1
    X = np.array(sols) if sols else np.zeros((1, n), dtype=bool)
    return RunResult.from_requirements(
        inst, "ILP", X, n_eval=len(sols), seed=0, time_s=time.perf_counter() - t0,
        meta={"complete": complete, "points": len(sols),
              "mean_solve_s": float(np.mean(solve_times)) if solve_times else None,
              "time_limit": time_limit,
              "trace": trace[:: max(1, len(trace) // 200)] + trace[-1:]})
