"""Tổng hợp kết quả thực nghiệm thành bảng và hình cho báo cáo.

    python experiments/analyze.py                       # mọi bộ dữ liệu, mọi mốc ngân sách
    python experiments/analyze.py --instances nrp1 demo

Phương pháp thống kê (theo Arcuri & Briand 2011; Demšar 2006):
- Mỗi bộ dữ liệu: Wilcoxon rank-sum hai phía (Mann–Whitney U) giữa NSGA-II-NRP và từng thuật toán
  ngẫu nhiên; với heuristic tất định (một giá trị) dùng Wilcoxon signed-rank một mẫu so với giá trị đó;
  hiệu chỉnh Holm cho nhiều phép so sánh, kèm hệ số hiệu ứng Vargha–Delaney Â12.
- Trên toàn bộ các bộ dữ liệu: kiểm định Friedman trên giá trị trung bình, thứ hạng trung bình,
  và kiểm định hậu nghiệm so với thuật toán đối chứng (NSGA-II-NRP) có hiệu chỉnh Holm.

Đầu ra trong results/:
  metrics.csv                       chỉ số của từng lần chạy tại từng mốc ngân sách
  summary_<set>_<budget>.csv/.md    bảng trung bình ± độ lệch chuẩn + kết luận thống kê
  friedman_<set>_<budget>.md        thứ hạng trung bình + Friedman + hậu nghiệm
  figures/                          đường biên, hộp HV, đường hội tụ, khả năng mở rộng ILP
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Console Windows có thể không phải UTF-8: tránh lỗi khi in tiếng Việt
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import friedmanchisquare, mannwhitneyu, norm, rankdata, wilcoxon  # noqa: E402

from config import N_EVAL, RESULTS, instance_path  # noqa: E402
from nrpcore import algorithms as A  # noqa: E402
from nrpcore.instance import NRPInstance  # noqa: E402
from nrpcore.metrics import a12_magnitude, all_metrics, vargha_delaney_a12  # noqa: E402
from nrpcore.pareto import nondominated  # noqa: E402
from nrpcore.result import RunResult  # noqa: E402
from run import expand  # noqa: E402

PROPOSED = "NSGA-II-NRP"
BUDGET_FRACTIONS = (0.1, 0.2, 0.3)   # ngân sách phát hành = 10/20/30% tổng chi phí


def profit_gaps(F: np.ndarray, ref: np.ndarray) -> dict:
    """Khoảng cách lợi ích (%) so với tập tham chiếu tại các mức ngân sách: thước đo thực tế —
    "với ngân sách bằng x% tổng chi phí, kế hoạch tìm được kém kế hoạch tốt nhất bao nhiêu"."""
    out = {}
    for f in BUDGET_FRACTIONS:
        best = (1 - ref[ref[:, 1] <= f + 1e-12, 0]).max(initial=0.0)
        got = (1 - F[F[:, 1] <= f + 1e-12, 0]).max(initial=0.0)
        out[f"gap@{int(f * 100)}"] = 100.0 * (best - got) / best if best > 0 else 0.0
    return out
ALPHA = 0.05
# Làm tròn trước khi kiểm định: kho được lưu với 8 chữ số thập phân, nên sai khác dưới ~1e-6 chỉ là sai số làm tròn.
ROUND = {"HV": 6, "IGD": 6, "IGD+": 6, "Spread": 4, "gap@10": 3, "gap@20": 3, "gap@30": 3}  # gap tính bằng %
BUDGETS = (10_000, 20_000, 50_000)
FIG = RESULTS / "figures"


# ------------------------------------------------------------------ nạp dữ liệu


def load_runs(inst: NRPInstance) -> list[RunResult]:
    return [RunResult.load(f, inst) for f in sorted((RESULTS / "runs" / inst.name).glob("*/*.json"))]


def front_at(r: RunResult, budget: int) -> np.ndarray:
    """Tập lời giải của lần chạy khi mới dùng ``budget`` lần đánh giá."""
    snap = r.meta.get("snapshots", {}).get(str(budget))
    if snap is not None:
        return np.atleast_2d(np.array(snap, dtype=float))
    return r.F   # heuristic tất định hoặc lần chạy có ngân sách bằng đúng mốc này


def load_ilp(inst: NRPInstance) -> RunResult | None:
    f = RESULTS / "ilp" / f"{inst.name}.json"
    return RunResult.load(f, inst) if f.exists() else None


def reference_front(inst: NRPInstance, runs: list[RunResult]) -> tuple[np.ndarray, str]:
    """Đường biên chính xác (ILP hoàn tất) nếu có; ngược lại là hợp các lời giải không bị trội
    của MỌI lần chạy, mọi thuật toán, kể cả phần đường biên ILP tìm được trước khi hết giờ."""
    ilp = load_ilp(inst)
    if ilp is not None and ilp.meta.get("complete"):
        return ilp.F, "ILP (chính xác)"
    parts = [r.F for r in runs] + ([ilp.F] if ilp is not None else [])
    return nondominated(np.vstack(parts)), "hợp các lời giải không bị trội"


# ------------------------------------------------------------------- chỉ số


def compute_metrics(names: list[str]) -> pd.DataFrame:
    rows = []
    (RESULTS / "reference").mkdir(parents=True, exist_ok=True)
    for name in names:
        inst = NRPInstance.load(instance_path(name))
        runs = load_runs(inst)
        if not runs:
            continue
        ref, kind = reference_front(inst, runs)
        np.save(RESULTS / "reference" / f"{name}.npy", ref)
        for r in runs:
            for b in BUDGETS:
                if r.algorithm not in A.DETERMINISTIC and b > r.n_eval:
                    continue
                Fb = front_at(r, b)
                m = {**all_metrics(Fb, ref), **profit_gaps(Fb, ref)}
                rows.append({"instance": name, "algorithm": r.algorithm, "seed": r.seed, "budget": b,
                             "time_s": r.time_s, "reference": kind, "ref_size": len(ref), **m})
        print(f"{name}: {len(runs)} lần chạy, tham chiếu = {kind} ({len(ref)} điểm)")
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "metrics.csv", index=False)
    return df


# ---------------------------------------------------------------- thống kê


def holm(pvals: list[float]) -> list[float]:
    """Hiệu chỉnh Holm–Bonferroni (trả về p đã hiệu chỉnh, giữ thứ tự ban đầu)."""
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for k, i in enumerate(order):
        running = max(running, (len(p) - k) * p[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


METRICS = (("HV", "max"), ("IGD", "min"), ("IGD+", "min"), ("Spread", "min"),
           ("gap@10", "min"), ("gap@20", "min"), ("gap@30", "min"))


def summarize(df: pd.DataFrame, algos: list[str], tag: str, budget: int) -> pd.DataFrame:
    d = df[(df.algorithm.isin(algos)) & (df.budget == budget)].copy()
    for col, nd in ROUND.items():
        if col in d:
            d[col] = d[col].round(nd)
    out = []
    if d.algorithm.nunique() < 2:
        return pd.DataFrame()
    for inst, g in d.groupby("instance", sort=False):
        base = g[g.algorithm == PROPOSED]
        rows = {}
        for algo in algos:
            a = g[g.algorithm == algo]
            if a.empty:
                continue
            row = {"instance": inst, "budget": budget, "algorithm": algo, "runs": len(a),
                   "time_s_mean": a.time_s.mean()}
            for met, _ in METRICS:
                row[f"{met}_mean"] = a[met].mean()
                row[f"{met}_std"] = a[met].std(ddof=1) if len(a) > 1 else 0.0
                row[f"{met}_median"] = a[met].median()
            rows[algo] = row
        for met, better in METRICS[:2] + METRICS[4:]:   # kiểm định cho HV, IGD và khoảng cách lợi ích
            comps = [x for x in rows if x != PROPOSED and len(base) > 1]
            ps = []
            for algo in comps:
                x, y = base[met].to_numpy(), g[g.algorithm == algo][met].to_numpy()
                try:
                    if algo in A.DETERMINISTIC:      # một giá trị duy nhất: Wilcoxon signed-rank một mẫu
                        d = x - y[0]
                        ps.append(1.0 if np.allclose(d, 0) else wilcoxon(d).pvalue)
                    else:
                        ps.append(mannwhitneyu(x, y, alternative="two-sided").pvalue)
                except ValueError:                  # mọi giá trị bằng nhau
                    ps.append(1.0)
            for algo, p, padj in zip(comps, ps, holm(ps) if ps else []):
                x, y = base[met].to_numpy(), g[g.algorithm == algo][met].to_numpy()
                a12 = vargha_delaney_a12(x, y) if better == "max" else vargha_delaney_a12(-x, -y)
                rows[algo].update({f"{met}_p": p, f"{met}_p_holm": padj, f"{met}_A12": a12,
                                   f"{met}_effect": a12_magnitude(a12),
                                   f"{met}_verdict": ("+" if a12 > 0.5 else "−") if padj < ALPHA else "≈"})
        out.extend(rows.values())
    s = pd.DataFrame(out)
    s.to_csv(RESULTS / f"summary_{tag}_{budget}.csv", index=False)
    _markdown(s, algos, tag, budget)
    return s


def _markdown(s: pd.DataFrame, algos: list[str], tag: str, budget: int) -> None:
    algos = [a for a in algos if a in set(s.algorithm)]
    lines = [f"# Kết quả {tag} — ngân sách {budget:,} lần đánh giá\n",
             "Ký hiệu: (+) NSGA-II-NRP tốt hơn, (−) kém hơn, (≈) không khác biệt có ý nghĩa "
             f"(Wilcoxon rank-sum, hiệu chỉnh Holm, α = {ALPHA}). Giá trị tốt nhất mỗi dòng được in đậm.\n"]
    for met, better in METRICS:
        lines.append(f"\n## {met} ({'càng lớn càng tốt' if better == 'max' else 'càng nhỏ càng tốt'})\n")
        lines.append("| Bộ dữ liệu | " + " | ".join(algos) + " |")
        lines.append("|" + "---|" * (len(algos) + 1))
        wins = {a: [0, 0, 0] for a in algos}
        for inst, g in s.groupby("instance", sort=False):
            means = {a: g[g.algorithm == a][f"{met}_mean"].iloc[0] for a in algos if a in set(g.algorithm)}
            best = (max if better == "max" else min)(means.values())
            cells = []
            for a in algos:
                if a not in means:
                    cells.append("–")
                    continue
                r = g[g.algorithm == a].iloc[0]
                v = f"{r[f'{met}_mean']:.4f} ± {r[f'{met}_std']:.4f}"
                if np.isclose(means[a], best):
                    v = f"**{v}**"
                verdict = r.get(f"{met}_verdict")
                if isinstance(verdict, str):
                    v += f" ({verdict})"
                    wins[a]["+−≈".index(verdict)] += 1
                cells.append(v)
            lines.append(f"| {inst} | " + " | ".join(cells) + " |")
        if met in ("HV", "IGD", "gap@10", "gap@20", "gap@30"):
            lines.append("| **NSGA-II-NRP thắng / thua / hòa** | " + " | ".join(
                "–" if a == PROPOSED else f"{wins[a][0]} / {wins[a][1]} / {wins[a][2]}" for a in algos) + " |")
    (RESULTS / f"summary_{tag}_{budget}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def friedman(s: pd.DataFrame, algos: list[str], tag: str, budget: int) -> None:
    """Friedman trên ma trận (bộ dữ liệu × thuật toán) của HV trung bình; hậu nghiệm so với
    đối chứng: z = (R_i − R_0) / sqrt(k(k+1)/(6N)), p hai phía, hiệu chỉnh Holm (Demšar 2006)."""
    lines = [f"# So sánh trên toàn bộ bộ dữ liệu — {tag}, ngân sách {budget:,}\n"]
    for met, better in METRICS[:2]:
        piv = s.pivot(index="instance", columns="algorithm", values=f"{met}_mean")
        piv = piv[[a for a in algos if a in piv.columns]].dropna()
        if piv.shape[0] < 2 or piv.shape[1] < 3:
            continue
        vals = piv.to_numpy()
        ranks = np.array([rankdata(-r if better == "max" else r) for r in vals])
        mean_rank = ranks.mean(axis=0)
        stat, p = friedmanchisquare(*vals.T)
        k, n = vals.shape[1], vals.shape[0]
        se = np.sqrt(k * (k + 1) / (6 * n))
        ctrl = list(piv.columns).index(PROPOSED) if PROPOSED in piv.columns else None
        lines.append(f"\n## {met}: Friedman χ² = {stat:.2f}, p = {p:.2e} (N = {n} bộ, k = {k} thuật toán)\n")
        lines.append("| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |")
        lines.append("|---|---|---|")
        others = [i for i in range(k) if i != ctrl]
        praw = [2 * norm.sf(abs(mean_rank[i] - mean_rank[ctrl]) / se) for i in others] if ctrl is not None else []
        padj = dict(zip(others, holm(praw))) if praw else {}
        for i in np.argsort(mean_rank):
            pv = "đối chứng" if i == ctrl else (f"{padj[i]:.2e}" if i in padj else "–")
            lines.append(f"| {piv.columns[i]} | {mean_rank[i]:.2f} | {pv} |")
    (RESULTS / f"friedman_{tag}_{budget}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------- hình vẽ


def plot_fronts(names: list[str], df: pd.DataFrame, algos: list[str], tag: str, budget: int) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    for name in names:
        inst = NRPInstance.load(instance_path(name))
        all_runs = load_runs(inst)
        runs = [r for r in all_runs if r.algorithm in algos]
        if not runs:
            continue
        ref, kind = reference_front(inst, all_runs)
        g = df[(df.instance == name) & (df.budget == budget)]
        fig, ax = plt.subplots(figsize=(7.5, 5))
        ax.plot(ref[:, 1] * inst.total_cost, (1 - ref[:, 0]) * inst.total_weight, color="black",
                lw=1, label=f"Tham chiếu: {kind}")
        for algo in algos:
            sub = g[g.algorithm == algo]
            if sub.empty:
                continue
            seed = int(sub.iloc[(sub.HV - sub.HV.median()).abs().argsort().iloc[0]].seed)
            r = next(r for r in runs if r.algorithm == algo and r.seed == seed)
            F = front_at(r, budget)
            ax.scatter(F[:, 1] * inst.total_cost, (1 - F[:, 0]) * inst.total_weight, s=7, label=algo)
        ax.set_xlabel("Chi phí")
        ax.set_ylabel("Lợi ích (tổng trọng số khách hàng được đáp ứng)")
        ax.set_title(f"{name}: lần chạy có HV trung vị, ngân sách {budget:,}")
        ax.legend(fontsize=7, ncol=2)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(FIG / f"front_{tag}_{name}_{budget}.png", dpi=150)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(8, 4))
        labels = [a for a in algos if not g[g.algorithm == a].empty]
        if not labels:
            plt.close(fig)
            continue
        ax.boxplot([g[g.algorithm == a].HV.to_numpy() for a in labels], tick_labels=labels)
        ax.set_ylabel("Hypervolume")
        ax.set_title(f"{name}: phân bố HV qua các lần chạy, ngân sách {budget:,}")
        plt.setp(ax.get_xticklabels(), rotation=25, ha="right", fontsize=8)
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        fig.savefig(FIG / f"hv_box_{tag}_{name}_{budget}.png", dpi=150)
        plt.close(fig)


def plot_convergence(names: list[str], algos: list[str], tag: str) -> None:
    """HV của kho lưu trữ theo số lần đánh giá: trung vị và khoảng tứ phân vị qua các lần chạy."""
    for name in names:
        inst = NRPInstance.load(instance_path(name))
        runs = [r for r in load_runs(inst) if r.algorithm in algos and r.meta.get("hv_trace")]
        if not runs:
            continue
        grid = np.linspace(1_000, max(r.n_eval for r in runs), 60)
        fig, ax = plt.subplots(figsize=(7.5, 4.5))
        for algo in algos:
            traces = [np.array(r.meta["hv_trace"], float) for r in runs if r.algorithm == algo]
            if not traces:
                continue
            Y = np.array([np.interp(grid, t[:, 0], t[:, 1]) for t in traces])
            med, q1, q3 = np.median(Y, 0), np.quantile(Y, .25, 0), np.quantile(Y, .75, 0)
            ax.plot(grid, med, lw=1.4, label=algo)
            ax.fill_between(grid, q1, q3, alpha=0.15)
        for b in BUDGETS:
            ax.axvline(b, color="grey", lw=0.6, ls=":")
        ax.set_xlabel("Số lần đánh giá hàm mục tiêu")
        ax.set_ylabel("Hypervolume của kho lưu trữ")
        ax.set_title(f"{name}: đường hội tụ (trung vị, dải tứ phân vị)")
        ax.legend(fontsize=7, ncol=2)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(FIG / f"convergence_{tag}_{name}.png", dpi=150)
        plt.close(fig)


def ilp_scalability(df: pd.DataFrame) -> None:
    """RQ3: thời gian ILP theo quy mô, tiến độ liệt kê đường biên, và so sánh với NSGA-II-NRP."""
    files = sorted(p for p in (RESULTS / "ilp").glob("*.json") if p.name != "summary.json")
    if not files:
        return
    rows, fig, ax = [], *plt.subplots(figsize=(7.5, 4.5))
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        inst = NRPInstance.load(instance_path(p.stem))
        meta = d["meta"]
        ref_size = df[(df.instance == p.stem)].ref_size.max() if not df.empty else np.nan
        prop = df[(df.instance == p.stem) & (df.algorithm == PROPOSED) & (df.budget == N_EVAL)]
        rows.append({"instance": p.stem, "requirements": inst.n, "customers": inst.m,
                     "ilp_complete": meta["complete"], "ilp_points": meta["points"],
                     "ilp_time_s": d["time_s"], "ilp_mean_solve_s": meta.get("mean_solve_s"),
                     "reference_points": ref_size,
                     "nsga2nrp_time_s": prop.time_s.mean() if not prop.empty else np.nan,
                     "nsga2nrp_HV": prop.HV.mean() if not prop.empty else np.nan})
        tr = np.array(meta.get("trace") or [[0, 0]], float)
        ax.plot(tr[:, 0] / 60, tr[:, 1], lw=1.2, label=f"{p.stem} ({'xong' if meta['complete'] else 'hết giờ'})")
    ax.set_xlabel("Thời gian (phút)")
    ax.set_ylabel("Số điểm Pareto đã liệt kê")
    ax.set_title("ILP ε-constraint: tiến độ liệt kê đường biên")
    ax.legend(fontsize=7, ncol=2)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "ilp_progress.png", dpi=150)
    plt.close(fig)
    t = pd.DataFrame(rows).sort_values("requirements")
    t.to_csv(RESULTS / "ilp_scalability.csv", index=False)
    (RESULTS / "ilp_scalability.md").write_text(t.to_markdown(index=False, floatfmt=".3f") + "\n", encoding="utf-8")


# ------------------------------------------------------------------------ main


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instances", nargs="+", default=["demo", "all"])
    ap.add_argument("--from-csv", action="store_true",
                    help="dùng lại results/metrics.csv, chỉ tính lại thống kê và bảng (không vẽ lại hình)")
    a = ap.parse_args()
    names = expand(a.instances)
    if a.from_csv:
        df = pd.read_csv(RESULTS / "metrics.csv")
        for tag, algos in (("main", A.MAIN_ALGORITHMS), ("ablation", A.ABLATION_ALGORITHMS)):
            present = [x for x in algos if x in set(df.algorithm)]
            for b in BUDGETS:
                s = summarize(df, present, tag, b)
                if not s.empty:
                    friedman(s[s.instance != "demo-shop"], present, tag, b)
        print("Đã tính lại thống kê từ metrics.csv")
        return
    df = compute_metrics(names)
    if df.empty:
        print("Chưa có kết quả.")
        return
    for tag, algos in (("main", A.MAIN_ALGORITHMS), ("ablation", A.ABLATION_ALGORITHMS)):
        present = [x for x in algos if x in set(df.algorithm)]
        if len(present) < 2:
            continue
        for b in BUDGETS:
            if df[df.budget == b].empty:
                continue
            s = summarize(df, present, tag, b)
            if s.empty:
                continue
            friedman(s[s.instance != "demo-shop"], present, tag, b)
        ok = [b for b in BUDGETS
              if df[(df.budget == b) & df.algorithm.isin(present)].algorithm.nunique() > 1]
        if not ok:
            continue
        final = max(ok)
        plot_fronts(names, df, present, tag, final)
        plot_convergence(names, [x for x in present if x not in A.DETERMINISTIC], tag)
    ilp_scalability(df)
    print(f"Đã ghi kết quả vào {RESULTS}")


if __name__ == "__main__":
    main()
