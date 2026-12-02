"""Chỉ số chất lượng tập lời giải hai mục tiêu (trên mục tiêu đã chuẩn hóa về [0, 1])."""
from __future__ import annotations

import numpy as np
from pymoo.indicators.hv import HV
from pymoo.indicators.igd import IGD
from pymoo.indicators.igd_plus import IGDPlus

from .pareto import nondominated

REF_POINT = np.array([1.1, 1.1])   # điểm tham chiếu cho Hypervolume


def hypervolume(F: np.ndarray, ref: np.ndarray = REF_POINT) -> float:
    F = np.atleast_2d(F)
    F = F[np.all(F <= ref, axis=1)]
    return float(HV(ref_point=ref)(F)) if len(F) else 0.0


def igd(F: np.ndarray, reference: np.ndarray) -> float:
    return float(IGD(reference)(np.atleast_2d(F)))


def igd_plus(F: np.ndarray, reference: np.ndarray) -> float:
    return float(IGDPlus(reference)(np.atleast_2d(F)))


def spread(F: np.ndarray, reference: np.ndarray) -> float:
    """Chỉ số Spread Δ (Deb và cộng sự, 2002) cho hai mục tiêu; càng nhỏ càng đều và phủ rộng.

    Δ = (d_f + d_l + Σ|d_i - d̄|) / (d_f + d_l + (N-1) d̄)
    d_f, d_l: khoảng cách từ hai điểm cực của đường biên tham chiếu tới hai đầu tập lời giải.
    """
    F = nondominated(F)
    R = nondominated(reference)
    if len(F) < 2:
        return 1.0
    d = np.linalg.norm(np.diff(F, axis=0), axis=1)
    dbar = d.mean()
    df = np.linalg.norm(F[0] - R[0])
    dl = np.linalg.norm(F[-1] - R[-1])
    return float((df + dl + np.abs(d - dbar).sum()) / (df + dl + (len(F) - 1) * dbar))


def all_metrics(F: np.ndarray, reference: np.ndarray) -> dict:
    return {
        "HV": hypervolume(F),
        "IGD": igd(F, reference),
        "IGD+": igd_plus(F, reference),
        "Spread": spread(F, reference),
        "size": int(len(F)),
    }


def vargha_delaney_a12(a, b) -> float:
    """Xác suất một giá trị ngẫu nhiên của a lớn hơn của b (0,5 = như nhau)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    gt = (a[:, None] > b[None, :]).sum()
    eq = (a[:, None] == b[None, :]).sum()
    return float((gt + 0.5 * eq) / (len(a) * len(b)))


def a12_magnitude(a12: float) -> str:
    """Mức hiệu ứng theo Vargha & Delaney (2000)."""
    d = abs(a12 - 0.5)
    if d < 0.06:
        return "không đáng kể"
    if d < 0.14:
        return "nhỏ"
    if d < 0.21:
        return "trung bình"
    return "lớn"
