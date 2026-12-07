"""Mô hình dữ liệu bài toán Next Release Problem (NRP).

Quy ước:
- Yêu cầu (requirement) và khách hàng (customer) đánh chỉ số từ 0.
- ``prereqs[b]`` là danh sách các yêu cầu phải làm trước khi làm được yêu cầu ``b``.
- Khách hàng i được đáp ứng khi MỌI yêu cầu trong bao đóng phụ thuộc của R_i đều được chọn.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import sparse


@dataclass
class NRPInstance:
    name: str
    costs: np.ndarray                      # (n,) chi phí từng yêu cầu
    weights: np.ndarray                    # (m,) lợi ích / trọng số từng khách hàng
    requests: list[list[int]]              # m danh sách yêu cầu mong muốn R_i
    dependencies: list[tuple[int, int]] = field(default_factory=list)  # (a, b): b cần a
    req_labels: list[str] | None = None    # nhãn hiển thị (backlog minh họa)
    cust_labels: list[str] | None = None

    # các trường dẫn xuất, tính trong __post_init__
    prereqs: list[list[int]] = field(init=False, repr=False)
    closures: list[np.ndarray] = field(init=False, repr=False)
    A: sparse.csr_matrix = field(init=False, repr=False)  # (m, n) bao đóng nhu cầu của khách hàng
    A_size: np.ndarray = field(init=False, repr=False)    # (m,) |bao đóng|

    def __post_init__(self) -> None:
        self.costs = np.asarray(self.costs, dtype=np.int64)
        self.weights = np.asarray(self.weights, dtype=np.int64)
        n, m = self.n, self.m
        self.prereqs = [[] for _ in range(n)]
        for a, b in self.dependencies:
            if not (0 <= a < n and 0 <= b < n):
                raise ValueError(f"Phụ thuộc ngoài phạm vi: ({a}, {b})")
            self.prereqs[b].append(a)
        self._check_acyclic()
        self.closures = [self.closure(r) for r in self.requests]
        rows = np.concatenate([np.full(len(c), i) for i, c in enumerate(self.closures)]) if m else np.array([], int)
        cols = np.concatenate(self.closures) if m else np.array([], int)
        self.A = sparse.csr_matrix((np.ones(len(cols), dtype=np.float64), (rows, cols)), shape=(m, n))
        self.A_size = np.array([len(c) for c in self.closures], dtype=np.int64)

    # ------------------------------------------------------------------ cơ bản
    @property
    def n(self) -> int:
        return len(self.costs)

    @property
    def m(self) -> int:
        return len(self.weights)

    @property
    def total_cost(self) -> int:
        return int(self.costs.sum())

    @property
    def total_weight(self) -> int:
        return int(self.weights.sum())

    def closure(self, reqs) -> np.ndarray:
        """Bao đóng phụ thuộc của một tập yêu cầu (gồm cả các yêu cầu tiên quyết bắc cầu)."""
        seen = set()
        stack = list(reqs)
        while stack:
            r = stack.pop()
            if r in seen:
                continue
            seen.add(r)
            stack.extend(self.prereqs[r])
        return np.array(sorted(seen), dtype=np.int64)

    def _check_acyclic(self) -> None:
        state = [0] * self.n  # 0 chưa thăm, 1 đang thăm, 2 xong
        for start in range(self.n):
            if state[start]:
                continue
            stack = [(start, iter(self.prereqs[start]))]
            state[start] = 1
            while stack:
                node, it = stack[-1]
                nxt = next(it, None)
                if nxt is None:
                    state[node] = 2
                    stack.pop()
                elif state[nxt] == 1:
                    raise ValueError(f"Đồ thị phụ thuộc có chu trình qua yêu cầu {nxt}")
                elif state[nxt] == 0:
                    state[nxt] = 1
                    stack.append((nxt, iter(self.prereqs[nxt])))

    # ---------------------------------------------------------- đánh giá lời giải
    def repair_requirements(self, X: np.ndarray) -> np.ndarray:
        """Sửa vector yêu cầu (pop, n) để thỏa phụ thuộc: thêm mọi yêu cầu tiên quyết còn thiếu."""
        X = np.atleast_2d(X).astype(bool).copy()
        # Duyệt ngược thứ tự tô-pô (phụ thuộc trước, tiên quyết sau) để lan truyền bắc cầu một lượt.
        for b in reversed(self.topological_order()):
            if self.prereqs[b]:
                sel = X[:, b]
                if sel.any():
                    for a in self.prereqs[b]:
                        X[:, a] |= sel
        return X

    def topological_order(self) -> list[int]:
        """Thứ tự tô-pô: yêu cầu tiên quyết đứng trước yêu cầu phụ thuộc vào nó."""
        if not hasattr(self, "_topo"):
            indeg = [0] * self.n
            dependents = [[] for _ in range(self.n)]
            for a, b in self.dependencies:
                indeg[b] += 1
                dependents[a].append(b)
            queue = [i for i in range(self.n) if indeg[i] == 0]
            order = []
            while queue:
                v = queue.pop()
                order.append(v)
                for w in dependents[v]:
                    indeg[w] -= 1
                    if indeg[w] == 0:
                        queue.append(w)
            self._topo = order
        return self._topo

    def evaluate_requirements(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """X: (pop, n) bool đã hợp lệ. Trả về (lợi ích, chi phí)."""
        X = np.atleast_2d(X).astype(np.float64)
        cost = X @ self.costs
        covered = np.asarray(self.A @ X.T).T          # (pop, m) số yêu cầu trong bao đóng đã chọn
        satisfied = covered >= self.A_size - 1e-9
        profit = satisfied @ self.weights
        return profit.astype(np.int64), np.rint(cost).astype(np.int64)

    def customers_to_requirements(self, Y: np.ndarray) -> np.ndarray:
        """Y: (pop, m) bool khách hàng được chọn -> X: (pop, n) hợp lệ (hợp các bao đóng)."""
        Y = sparse.csr_matrix(np.atleast_2d(Y).astype(np.float64))
        return (Y @ self.A).toarray() > 0

    def evaluate_customers(self, Y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Đánh giá theo mã hóa khách hàng. Lợi ích tính trên MỌI khách hàng được đáp ứng
        (kể cả khách hàng không được chọn nhưng nhu cầu đã được phủ hết)."""
        return self.evaluate_requirements(self.customers_to_requirements(Y))

    def satisfied_customers(self, X: np.ndarray) -> np.ndarray:
        x = np.asarray(X, dtype=np.float64).reshape(-1)
        covered = self.A @ x
        return np.flatnonzero(covered >= self.A_size - 1e-9)

    # ------------------------------------------------------------- vào / ra
    @classmethod
    def from_xuan_file(cls, path: str | Path) -> "NRPInstance":
        """Đọc định dạng của Xuan và cộng sự (bộ nrp1–nrp5 và nrp-e/g/m).

        Cấu trúc: số tầng; mỗi tầng: số yêu cầu, rồi chi phí từng yêu cầu; số phụ thuộc;
        mỗi phụ thuộc ``a b`` (b cần a, chỉ số từ 1); số khách hàng; mỗi khách hàng:
        lợi ích, số yêu cầu, danh sách yêu cầu (chỉ số từ 1).
        """
        path = Path(path)
        tok = iter(path.read_text(encoding="utf-8").split())
        nxt = lambda: int(next(tok))
        costs: list[int] = []
        for _ in range(nxt()):
            k = nxt()
            costs.extend(nxt() for _ in range(k))
        deps = []
        for _ in range(nxt()):
            a, b = nxt() - 1, nxt() - 1
            deps.append((a, b))
        weights, requests = [], []
        for _ in range(nxt()):
            weights.append(nxt())
            k = nxt()
            requests.append(sorted({nxt() - 1 for _ in range(k)}))
        rest = list(tok)
        if rest:
            raise ValueError(f"{path.name}: còn {len(rest)} token thừa cuối tệp")
        return cls(path.stem, np.array(costs), np.array(weights), requests, deps)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "costs": self.costs.tolist(),
            "weights": self.weights.tolist(),
            "requests": self.requests,
            "dependencies": [list(d) for d in self.dependencies],
            "req_labels": self.req_labels,
            "cust_labels": self.cust_labels,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "NRPInstance":
        return cls(
            d["name"], np.array(d["costs"]), np.array(d["weights"]),
            [list(map(int, r)) for r in d["requests"]],
            [tuple(map(int, p)) for p in d.get("dependencies", [])],
            d.get("req_labels"), d.get("cust_labels"),
        )

    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "NRPInstance":
        path = Path(path)
        if path.suffix == ".json":
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        return cls.from_xuan_file(path)

    def summary(self) -> dict:
        return {
            "name": self.name, "requirements": self.n, "customers": self.m,
            "dependencies": len(self.dependencies), "total_cost": self.total_cost,
            "total_weight": self.total_weight,
            "avg_request": float(np.mean([len(r) for r in self.requests])) if self.m else 0.0,
            "avg_closure": float(self.A_size.mean()) if self.m else 0.0,
        }
