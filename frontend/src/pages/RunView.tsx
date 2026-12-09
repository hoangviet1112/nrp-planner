import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Front, Live, Plan, Run, watchRun } from "../api";
import Errors, { errorList } from "../components/Errors";
import ParetoChart, { Series } from "../components/ParetoChart";
import PlanDetail from "../components/PlanDetail";
import { bestWithin, colorOf, fmt, pct, secs, STATE_LABEL, when } from "../format";

export default function RunPage() {
  const { id = "" } = useParams();
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const [run, setRun] = useState<Run | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  const load = () => api.run(id).then((r) => (setRun(r), r)).catch((e) => setErrors(errorList(e)));
  useEffect(() => {
    setRun(null);
    setLive(null);
    load().then((r) => {
      if (r && (r.state === "queued" || r.state === "running")) {
        return watchRun(id, (l) => {
          setLive(l);
          if (["done", "error", "cancelled"].includes(l.state)) setTimeout(load, 300);
        });
      }
    });
  }, [id]);

  if (errors.length) return <Errors errors={errors} title="Không mở được lần chạy" />;
  if (!run) return <p className="muted">Đang tải…</p>;
  const active = run.state === "queued" || run.state === "running";

  return (
    <div className="stack">
      <div className="spread">
        <div>
          <div className="muted small">
            <Link to={`/projects/${run.project_id}?tab=optimize`}>{run.project_name}</Link> / lần chạy {when(run.created)}
          </div>
          <h1>
            <span className="legend-dot" style={{ background: colorOf(run.algorithm), width: 14, height: 14 }} />
            {run.algorithm}{" "}
            <span className={`badge ${active && live ? live.state : run.state}`}>{STATE_LABEL[active && live ? live.state : run.state]}</span>
          </h1>
          <div className="muted small">
            {fmt(run.n)} yêu cầu · {fmt(run.m)} bên liên quan
            {!["Greedy", "Greedy-S", "ILP"].includes(run.algorithm) && <> · {fmt(run.n_eval)} lần đánh giá · seed {run.seed}</>}
            {run.algorithm === "ILP" && <> · giới hạn {secs(run.time_limit)}</>}
          </div>
        </div>
        <button className="btn" onClick={() => nav(`/projects/${run.project_id}?tab=optimize`)}>← Chạy lần khác</button>
      </div>
      {active && <Progress run={run} live={live} />}
      {run.state === "error" && <Errors errors={[run.error || "Lỗi không xác định"]} title="Lần chạy bị lỗi" />}
      {run.state === "cancelled" && <div className="alert info">Lần chạy đã bị hủy.</div>}
      {run.state === "done" && <Result run={run} compareIds={(sp.get("compare") || "").split(",").filter(Boolean)}
        setCompare={(ids) => setSp(ids.length ? { compare: ids.join(",") } : {})} />}
    </div>
  );
}

function Progress({ run, live }: { run: Run; live: Live | null }) {
  const frac = live?.total ? Math.min(1, (live.done ?? 0) / live.total) : 0;
  const series: Series[] = live?.preview?.length
    ? [{ id: "live", label: "Đường biên hiện tại", color: colorOf(run.algorithm), points: live.preview, main: true }]
    : [];
  return (
    <div className="panel stack">
      <div className="spread">
        <h2 style={{ margin: 0 }}>{live?.state === "running" ? "Đang tối ưu…" : "Đang chờ tài nguyên…"}</h2>
        <button className="btn danger" onClick={() => api.cancelRun(run.id)}>Hủy</button>
      </div>
      {run.algorithm !== "ILP" ? (
        <>
          <div className="progress"><div style={{ width: `${frac * 100}%` }} /></div>
          <div className="kpi small">
            <div><b>{fmt(live?.done)}</b>/ {fmt(live?.total)} lần đánh giá</div>
            <div><b>{fmt(live?.front_size)}</b>phương án không bị trội</div>
            <div><b>{live?.hv != null ? fmt(live.hv, 4) : "–"}</b>Hypervolume</div>
            <div><b>{secs(live?.elapsed)}</b>đã chạy</div>
          </div>
        </>
      ) : (
        <div className="small">{live?.message || "Đang dựng mô hình…"} · {secs(live?.elapsed)}</div>
      )}
      {series.length > 0 && <ParetoChart series={series} height={300} />}
    </div>
  );
}

function Result({ run, compareIds, setCompare }: { run: Run; compareIds: string[]; setCompare: (ids: string[]) => void }) {
  const [front, setFront] = useState<Front | null>(null);
  const [others, setOthers] = useState<Record<string, { run: Run; front: Front }>>({});
  const [siblings, setSiblings] = useState<Run[]>([]);
  const [budget, setBudget] = useState<number | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [pinned, setPinned] = useState<Plan | null>(null);

  useEffect(() => {
    api.front(run.id).then((f) => {
      setFront(f);
      setBudget(Math.round(f.total_cost * 0.3));
    });
    api.runs(run.project_id).then((rs) => setSiblings(rs.filter((r) => r.state === "done" && r.id !== run.id)));
  }, [run.id]);

  useEffect(() => {
    compareIds.forEach((cid) => {
      if (others[cid]) return;
      Promise.all([api.run(cid), api.front(cid)]).then(([r, f]) => setOthers((o) => ({ ...o, [cid]: { run: r, front: f } })));
    });
  }, [compareIds.join(",")]);

  const pts = front?.points ?? [];
  const rec = budget != null ? bestWithin(pts, budget) : -1;
  const idx = picked ?? rec;

  useEffect(() => {
    if (idx >= 0) api.plan(run.id, idx).then(setPlan);
  }, [idx, run.id]);

  const series: Series[] = useMemo(() => {
    const s: Series[] = [{ id: run.id, label: `${run.algorithm} (lần chạy này)`, color: colorOf(run.algorithm), points: pts, main: true }];
    compareIds.forEach((cid, i) => {
      const o = others[cid];
      if (o) s.push({ id: cid, label: `${o.run.algorithm}${o.run.seed ? ` · seed ${o.run.seed}` : ""}`, color: colorOf(o.run.algorithm, i + 1), points: o.front.points });
    });
    return s;
  }, [pts, others, compareIds.join(",")]);

  if (!front || budget == null) return <p className="muted">Đang tải kết quả…</p>;
  const total = front.total_cost;

  return (
    <div className="stack">
      <div className="grid g4">
        <div className="panel stat"><div className="v">{fmt(pts.length)}</div><div className="l">phương án Pareto (đánh đổi chi phí – lợi ích)</div></div>
        <div className="panel stat"><div className="v">{fmt(run.hv, 4)}</div><div className="l">Hypervolume (chuẩn hóa)</div></div>
        <div className="panel stat"><div className="v">{secs(run.time_s)}</div><div className="l">thời gian chạy</div></div>
        <div className="panel stat">
          <div className="v">{run.algorithm === "ILP" ? (run.meta?.complete ? "Chính xác" : "Một phần") : fmt(run.n_eval)}</div>
          <div className="l">{run.algorithm === "ILP" ? (run.meta?.complete ? "đã liệt kê toàn bộ đường biên" : "hết giờ trước khi xong") : "lần đánh giá đã dùng"}</div>
        </div>
      </div>

      <div className="panel stack">
        <div className="spread">
          <h2 style={{ margin: 0 }}>Đường biên Pareto</h2>
          <CompareSelect siblings={siblings} selected={compareIds} onChange={setCompare} />
        </div>
        <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) 300px", alignItems: "start" }}>
          <ParetoChart series={series} budget={budget} selected={idx >= 0 ? pts[idx] : null}
            pinned={pinned ? [pinned.cost, pinned.profit] : null} onSelect={setPicked} />
          <div className="stack">
            <label className="field">
              <span>Ngân sách cho đợt phát hành</span>
              <input type="range" min={0} max={total} value={budget} onChange={(e) => (setBudget(+e.target.value), setPicked(null))} />
            </label>
            <div className="row">
              <input type="number" min={0} max={total} value={budget} style={{ width: 110 }}
                onChange={(e) => (setBudget(Math.max(0, Math.min(total, +e.target.value))), setPicked(null))} />
              <span className="muted small">/ {fmt(total)} ({pct(budget / total, 0)})</span>
            </div>
            <div className="row">
              {[0.1, 0.2, 0.3, 0.5].map((f) => (
                <button key={f} className="btn sm" onClick={() => (setBudget(Math.round(total * f)), setPicked(null))}>{f * 100}%</button>
              ))}
            </div>
            <div className="alert info small">
              {picked == null ? (
                <>Đang xem <b>phương án tốt nhất trong ngân sách</b>: lợi ích {fmt(pts[rec]?.[1])} với chi phí {fmt(pts[rec]?.[0])}. Bấm một điểm trên đồ thị để xem phương án khác.</>
              ) : (
                <>Đang xem phương án bạn chọn trên đồ thị. <a href="#" onClick={(e) => (e.preventDefault(), setPicked(null))}>Về phương án tốt nhất trong ngân sách</a></>
              )}
            </div>
            {series.length > 1 && <AtBudget series={series} budget={budget} />}
          </div>
        </div>
      </div>

      {plan && <PlanDetail runId={run.id} plan={plan} pinned={pinned} onPin={setPinned} />}
      {run.trace && run.trace.length > 2 && <Convergence trace={run.trace} />}
    </div>
  );
}

function AtBudget({ series, budget }: { series: Series[]; budget: number }) {
  const rows = series.map((s) => {
    const k = bestWithin(s.points, budget);
    return { s, profit: k >= 0 ? s.points[k][1] : 0 };
  });
  const best = Math.max(...rows.map((r) => r.profit));
  return (
    <table className="t small">
      <thead><tr><th>Lợi ích tốt nhất trong ngân sách</th><th className="num" /></tr></thead>
      <tbody>
        {rows.map(({ s, profit }) => (
          <tr key={s.id}>
            <td><span className="legend-dot" style={{ background: s.color }} />{s.label}</td>
            <td className="num"><b>{fmt(profit)}</b>{profit < best && <span className="muted"> (−{pct((best - profit) / best)})</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CompareSelect({ siblings, selected, onChange }: { siblings: Run[]; selected: string[]; onChange: (ids: string[]) => void }) {
  if (!siblings.length) return <span className="muted small">Chạy thêm thuật toán khác trên dự án này để so sánh.</span>;
  return (
    <div className="row small">
      <span className="muted">So sánh với:</span>
      {siblings.slice(0, 8).map((r) => {
        const on = selected.includes(r.id);
        return (
          <label key={r.id} className="row" style={{ gap: 4 }}>
            <input type="checkbox" checked={on} onChange={() => onChange(on ? selected.filter((x) => x !== r.id) : [...selected, r.id])} />
            <span className="legend-dot" style={{ background: colorOf(r.algorithm) }} />
            {r.algorithm}{!["Greedy", "Greedy-S", "ILP"].includes(r.algorithm) && ` · seed ${r.seed}`}
          </label>
        );
      })}
    </div>
  );
}

function Convergence({ trace }: { trace: [number, number][] }) {
  return (
    <div className="panel">
      <h2>Quá trình hội tụ</h2>
      <p className="muted small" style={{ marginTop: -6 }}>Hypervolume của tập phương án tốt nhất theo số lần đánh giá: đường đi ngang là thuật toán đã hội tụ.</p>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={trace.map(([n, hv]) => ({ n, hv }))} margin={{ top: 5, right: 20, bottom: 5, left: 10 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e8ecf3" />
          <XAxis dataKey="n" type="number" tickFormatter={(v) => fmt(v)} />
          <YAxis domain={["auto", "auto"]} tickFormatter={(v) => fmt(v, 3)} width={60} />
          <Tooltip formatter={(v: number) => fmt(v, 4)} labelFormatter={(v) => `${fmt(+v)} lần đánh giá`} />
          <Line dataKey="hv" name="HV" stroke="#2456d6" dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
