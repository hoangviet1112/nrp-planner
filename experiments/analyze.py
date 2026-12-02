"""Tổng hợp kết quả: tập tham chiếu, chỉ số từng lần chạy, bảng thống kê và hình vẽ.

    python experiments/analyze.py               # toàn bộ
    python experiments/analyze.py --instances nrp1
Đầu ra trong results/: metrics.csv, summary_<set>.csv/.md, figures/*.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import mannwhitneyu  # noqa: E402

from config import RESULTS, instance_path  # noqa: E402
from nrpcore import algorithms as A  # noqa: E402
from nrpcore.instance import NRPInstance  # noqa: E402
from nrpcore.metrics import a12_magnitude, all_metrics, vargha_delaney_a12  # noqa: E402
from nrpcore.pareto import nondominated  # noqa: E402
from nrpcore.result import RunResult  # noqa: E402
from run import expand  # noqa: E402

PROPOSED = "NSGA-II-NRP"
ALPHA = 0.05


def load_runs(inst: NRPInstance) -> list[RunResult]:
    base = RESULTS / "runs" / inst.name
    runs = []
    for f in sorted(base.glob("*/*.json")):
        runs.append(RunResult.load(f, inst))
    return runs


def reference_front(inst: NRPInstance, runs: list[RunResult]) -> tuple[np.ndarray, str]:
    ilp_file = RESULTS / "ilp" / f"{inst.name}.json"
    if ilp_file.exists():
        ilp = RunResult.load(ilp_file, inst)
        if ilp.meta.get("complete"):
            return ilp.F, "ILP (chính xác)"
        runs = runs + [ilp]
    F = np.vstack([r.F for r in runs])
    return nondominated(F), "hợp các lời giải không bị trội"


def compute_metrics(names: list[str]) -> pd.DataFrame:
    rows = []
    for name in names:
        inst = NRPInstance.load(instance_path(name))
        runs = load_runs(inst)
        if not runs:
            continue
        ref, kind = reference_front(inst, runs)
        np.save(RESULTS / "reference" / f"{name}.npy", ref) if (RESULTS / "reference").mkdir(
            parents=True, exist_ok=True) is None else None
        for r in runs:
            m = all_metrics(r.F, ref)
            rows.append({"instance": name, "algorithm": r.algorithm, "seed": r.seed,
                         "time_s": r.time_s, "n_eval": r.n_eval, "reference": kind, **m})
        print(f"{name}: {len(runs)} lần chạy, tham chiếu = {kind} ({len(ref)} điểm)")
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "metrics.csv", index=False)
    return df


def summarize(df: pd.DataFrame, algos: list[str], tag: str) -> pd.DataFrame:
    """Trung bình ± độ lệch chuẩn; so sánh từng thuật toán với NSGA-II-NRP bằng
    Wilcoxon rank-sum (Mann–Whitney U, hai phía) và hệ số Vargha–Delaney Â12."""
    out = []
    d = df[df.algorithm.isin(algos)]
    for inst, g in d.groupby("instance", sort=False):
        base = g[g.algorithm == PROPOSED]
        for algo in algos:
            a = g[g.algorithm == algo]
            if a.empty:
                continue
            row = {"instance": inst, "algorithm": algo, "runs": len(a)}
            for met, better in (("HV", "max"), ("IGD", "min"), ("IGD+", "min"), ("Spread", "min"),
                                ("time_s", "min")):
                row[f"{met}_mean"] = a[met].mean()
                row[f"{met}_std"] = a[met].std(ddof=1) if len(a) > 1 else 0.0
            if algo != PROPOSED and len(base) > 1 and len(a) >= 1:
                for met, better in (("HV", "max"), ("IGD", "min")):
                    x, y = base[met].to_numpy(), a[met].to_numpy()
                    try:
                        p = mannwhitneyu(x, y, alternative="two-sided").pvalue
                    except ValueError:
                        p = 1.0
                    a12 = vargha_delaney_a12(x, y) if better == "max" else vargha_delaney_a12(-x, -y)
                    row[f"{met}_p"] = p
                    row[f"{met}_A12"] = a12   # > 0,5: NSGA-II-NRP tốt hơn
                    row[f"{met}_effect"] = a12_magnitude(a12)
                    row[f"{met}_verdict"] = ("+" if a12 > 0.5 else "−") if p < ALPHA else "≈"
            out.append(row)
    s = pd.DataFrame(out)
    s.to_csv(RESULTS / f"summary_{tag}.csv", index=False)
    _markdown(s, algos, tag)
    return s


def _markdown(s: pd.DataFrame, algos: list[str], tag: str) -> None:
    lines = []
    for met in ("HV", "IGD"):
        lines.append(f"\n### {met} (trung bình ± độ lệch chuẩn; +/−/≈: NSGA-II-NRP tốt hơn/kém hơn/"
                     f"không khác biệt có ý nghĩa, α = {ALPHA})\n")
        lines.append("| Bộ dữ liệu | " + " | ".join(algos) + " |")
        lines.append("|" + "---|" * (len(algos) + 1))
        for inst, g in s.groupby("instance", sort=False):
            cells = []
            for algo in algos:
                r = g[g.algorithm == algo]
                if r.empty:
                    cells.append("–")
                    continue
                r = r.iloc[0]
                v = f"{r[f'{met}_mean']:.4f} ± {r[f'{met}_std']:.4f}"
                verdict = r.get(f"{met}_verdict")
                if isinstance(verdict, str):
                    v += f" ({verdict})"
                cells.append(v)
            lines.append(f"| {inst} | " + " | ".join(cells) + " |")
    (RESULTS / f"summary_{tag}.md").write_text("\n".join(lines))


def plot_fronts(names: list[str], df: pd.DataFrame, algos: list[str], tag: str) -> None:
    fig_dir = RESULTS / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        inst = NRPInstance.load(instance_path(name))
        runs = [r for r in load_runs(inst) if r.algorithm in algos]
        if not runs:
            continue
        ref, kind = reference_front(inst, load_runs(inst))
        fig, ax = plt.subplots(figsize=(7, 5))
        rp = (1 - ref[:, 0]) * inst.total_weight
        rc = ref[:, 1] * inst.total_cost
        ax.plot(rc, rp, color="black", lw=1, label=f"Tham chiếu: {kind}")
        g = df[(df.instance == name)]
        for algo in algos:
            sub = g[g.algorithm == algo]
            if sub.empty:
                continue
            med_seed = int(sub.iloc[(sub.HV - sub.HV.median()).abs().argsort().iloc[0]].seed)
            r = next(r for r in runs if r.algorithm == algo and r.seed == med_seed)
            ax.scatter(r.cost, r.profit, s=8, label=f"{algo} (lần chạy trung vị HV)")
        ax.set_xlabel("Chi phí")
        ax.set_ylabel("Lợi ích (tổng trọng số khách hàng được đáp ứng)")
        ax.set_title(f"Đường biên Pareto — {name}")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(fig_dir / f"front_{tag}_{name}.png", dpi=150)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(7, 4))
        data = [g[g.algorithm == a].HV.to_numpy() for a in algos if not g[g.algorithm == a].empty]
        labels = [a for a in algos if not g[g.algorithm == a].empty]
        ax.boxplot(data, tick_labels=labels)
        ax.set_ylabel("Hypervolume")
        ax.set_title(f"Phân bố HV qua các lần chạy — {name}")
        plt.setp(ax.get_xticklabels(), rotation=25, ha="right", fontsize=8)
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        fig.savefig(fig_dir / f"hv_box_{tag}_{name}.png", dpi=150)
        plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instances", nargs="+", default=["all"])
    a = ap.parse_args()
    names = expand(a.instances)
    df = compute_metrics(names)
    if df.empty:
        print("Chưa có kết quả.")
        return
    for tag, algos in (("main", A.MAIN_ALGORITHMS), ("ablation", A.ABLATION_ALGORITHMS)):
        present = [x for x in algos if x in set(df.algorithm)]
        if len(present) > 1:
            summarize(df, present, tag)
            plot_fronts(names, df, present, tag)
    print(f"Đã ghi {RESULTS}/metrics.csv, summary_*.csv/.md, figures/")


if __name__ == "__main__":
    main()
