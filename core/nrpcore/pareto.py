"""Tiện ích về tập không bị trội (cả hai mục tiêu ở dạng cực tiểu)."""
from __future__ import annotations

import numpy as np


def nondominated_mask(F: np.ndarray) -> np.ndarray:
    """Mặt nạ các điểm không bị trội (cực tiểu cả hai cột). O(N log N) cho 2 mục tiêu."""
    F = np.asarray(F, dtype=float)
    if len(F) == 0:
        return np.zeros(0, dtype=bool)
    order = np.lexsort((F[:, 1], F[:, 0]))   # theo f1 tăng, rồi f2 tăng
    mask = np.zeros(len(F), dtype=bool)
    best_f2 = np.inf
    last = None
    for idx in order:
        f = F[idx]
        if f[1] < best_f2:
            mask[idx] = True
            best_f2 = f[1]
            last = f
        elif last is not None and f[0] == last[0] and f[1] == last[1]:
            continue  # trùng hoàn toàn: giữ một bản
    return mask


def nondominated(F: np.ndarray, X: np.ndarray | None = None):
    F = np.asarray(F, dtype=float)
    mask = nondominated_mask(F)
    Fn = F[mask]
    order = np.argsort(Fn[:, 0])
    if X is None:
        return Fn[order]
    return Fn[order], np.asarray(X)[mask][order]
