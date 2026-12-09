import { useMemo, useState } from "react";
import { Plan, planCsvUrl } from "../api";
import { fmt, pct } from "../format";

export default function PlanDetail({ runId, plan, pinned, onPin }: { runId: string; plan: Plan; pinned: Plan | null; onPin: (p: Plan | null) => void }) {
  const [tab, setTab] = useState<"reqs" | "sat" | "unsat" | "diff">("reqs");
  const diff = useMemo(() => {
    if (!pinned) return null;
    const a = new Set(pinned.requirements.map((r) => r.key));
    const b = new Set(plan.requirements.map((r) => r.key));
    const sa = new Set(pinned.satisfied.map((s) => s.key));
    const sb = new Set(plan.satisfied.map((s) => s.key));
    return {
      added: plan.requirements.filter((r) => !a.has(r.key)),
      removed: pinned.requirements.filter((r) => !b.has(r.key)),
      gained: plan.satisfied.filter((s) => !sa.has(s.key)),
      lost: pinned.satisfied.filter((s) => !sb.has(s.key)),
    };
  }, [plan, pinned]);
  const isPinned = pinned?.index === plan.index;

  return (
    <div className="panel stack">
      <div className="spread">
        <h2 style={{ margin: 0 }}>Kế hoạch phát hành #{plan.index + 1}</h2>
        <div className="row">
          <button className="btn sm" onClick={() => onPin(isPinned ? null : plan)}>
            {isPinned ? "Bỏ ghim" : "Ghim để so sánh"}
          </button>
          <a className="btn sm" href={planCsvUrl(runId, plan.index)}>Xuất CSV</a>
        </div>
      </div>
      <div className="kpi">
        <div><b>{fmt(plan.cost)}</b><span className="muted small">chi phí ({pct(plan.cost_share)} tổng)</span></div>
        <div><b>{fmt(plan.profit)}</b><span className="muted small">lợi ích ({pct(plan.profit_share)} tối đa)</span></div>
        <div><b>{plan.requirements.length}</b><span className="muted small">yêu cầu được chọn</span></div>
        <div><b>{plan.satisfied.length}/{plan.satisfied.length + plan.unsatisfied.length}</b><span className="muted small">bên liên quan được đáp ứng</span></div>
      </div>
      <div className="tabs" style={{ marginBottom: 0 }}>
        <button className={tab === "reqs" ? "on" : ""} onClick={() => setTab("reqs")}>Yêu cầu ({plan.requirements.length})</button>
        <button className={tab === "sat" ? "on" : ""} onClick={() => setTab("sat")}>Được đáp ứng ({plan.satisfied.length})</button>
        <button className={tab === "unsat" ? "on" : ""} onClick={() => setTab("unsat")}>Chưa đáp ứng ({plan.unsatisfied.length})</button>
        {diff && <button className={tab === "diff" ? "on" : ""} onClick={() => setTab("diff")}>So với phương án ghim</button>}
      </div>
      <div className="scroll">
        {tab === "reqs" && (
          <table className="t">
            <thead><tr><th>Mã</th><th>Tên</th><th className="num">Chi phí</th><th>Tiên quyết</th></tr></thead>
            <tbody>
              {plan.requirements.map((r) => (
                <tr key={r.key}>
                  <td className="mono">{r.key}</td>
                  <td>{r.title}</td>
                  <td className="num">{fmt(r.cost)}</td>
                  <td>{r.depends_on.map((k) => <span key={k} className="chip">{k}</span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {tab === "sat" && (
          <table className="t">
            <thead><tr><th>Bên liên quan</th><th className="num">Trọng số</th><th>Yêu cầu cần</th></tr></thead>
            <tbody>
              {[...plan.satisfied].sort((a, b) => b.weight - a.weight).map((s) => (
                <tr key={s.key}>
                  <td>{s.name || s.key}</td>
                  <td className="num">{fmt(s.weight)}</td>
                  <td>{s.requests.map((k) => <span key={k} className="chip">{k}</span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {tab === "unsat" && (
          <table className="t">
            <thead><tr><th>Bên liên quan</th><th className="num">Trọng số</th><th>Còn thiếu</th></tr></thead>
            <tbody>
              {[...plan.unsatisfied].sort((a, b) => b.weight - a.weight).map((s) => (
                <tr key={s.key}>
                  <td>{s.name || s.key}</td>
                  <td className="num">{fmt(s.weight)}</td>
                  <td>{s.missing.map((k) => <span key={k} className="chip">{k}</span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {tab === "diff" && diff && pinned && (
          <div className="stack small">
            <div>
              So với phương án ghim #{pinned.index + 1}: chi phí {plan.cost >= pinned.cost ? "+" : ""}{fmt(plan.cost - pinned.cost)}, lợi ích{" "}
              {plan.profit >= pinned.profit ? "+" : ""}{fmt(plan.profit - pinned.profit)}.
            </div>
            <div><b className="diff-add">Thêm yêu cầu:</b> {diff.added.map((r) => <span key={r.key} className="chip">{r.key} {r.title}</span>)}{!diff.added.length && "—"}</div>
            <div><b className="diff-del">Bỏ yêu cầu:</b> {diff.removed.map((r) => <span key={r.key} className="chip">{r.key} {r.title}</span>)}{!diff.removed.length && "—"}</div>
            <div><b className="diff-add">Đáp ứng thêm:</b> {diff.gained.map((s) => <span key={s.key} className="chip">{s.name || s.key}</span>)}{!diff.gained.length && "—"}</div>
            <div><b className="diff-del">Không còn đáp ứng:</b> {diff.lost.map((s) => <span key={s.key} className="chip">{s.name || s.key}</span>)}{!diff.lost.length && "—"}</div>
          </div>
        )}
      </div>
    </div>
  );
}
