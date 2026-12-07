"""Kết quả một lần chạy: tập lời giải không bị trội cùng thông tin đo đạc."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .instance import NRPInstance
from .pareto import nondominated
from .problems import normalize


@dataclass
class RunResult:
    instance: str
    algorithm: str
    seed: int
    F: np.ndarray                 # (k, 2) mục tiêu chuẩn hóa, đã lọc không bị trội, sắp theo f1
    profit: np.ndarray            # (k,)
    cost: np.ndarray              # (k,)
    X: np.ndarray | None = None   # (k, n) tập yêu cầu của từng lời giải (có thể bỏ khi lưu)
    n_eval: int = 0
    time_s: float = 0.0
    meta: dict = field(default_factory=dict)

    @classmethod
    def from_requirements(cls, inst: NRPInstance, algorithm: str, X, *, n_eval: int, seed: int,
                          time_s: float, meta: dict | None = None) -> "RunResult":
        X = inst.repair_requirements(np.atleast_2d(X))
        profit, cost = inst.evaluate_requirements(X)
        F = normalize(inst, profit, cost)
        F, idx = nondominated(F, np.arange(len(F)))
        idx = idx.astype(int)
        return cls(inst.name, algorithm, seed, F, profit[idx], cost[idx], X[idx], n_eval, time_s, meta or {})

    @classmethod
    def from_customers(cls, inst: NRPInstance, algorithm: str, Y, **kw) -> "RunResult":
        return cls.from_requirements(inst, algorithm, inst.customers_to_requirements(Y), **kw)

    def to_dict(self, with_solutions: bool = False) -> dict:
        d = {
            "instance": self.instance, "algorithm": self.algorithm, "seed": self.seed,
            "n_eval": self.n_eval, "time_s": round(self.time_s, 4), "meta": self.meta,
            "profit": self.profit.tolist(), "cost": self.cost.tolist(),
        }
        if with_solutions and self.X is not None:
            d["solutions"] = [np.flatnonzero(x).tolist() for x in self.X]
        return d

    def save(self, path: str | Path, with_solutions: bool = False) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(with_solutions)), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, inst: NRPInstance) -> "RunResult":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        profit, cost = np.array(d["profit"]), np.array(d["cost"])
        return cls(d["instance"], d["algorithm"], d["seed"], normalize(inst, profit, cost),
                   profit, cost, None, d["n_eval"], d["time_s"], d.get("meta", {}))
