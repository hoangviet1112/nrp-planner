import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Algorithm, api, exportUrl, Project, Run } from "../api";
import BacklogEditor from "../components/BacklogEditor";
import Errors, { errorList } from "../components/Errors";
import RunTable from "../components/RunTable";
import { fmt } from "../format";

type Tab = "overview" | "backlog" | "optimize";

export default function ProjectPage() {
  const { id = "" } = useParams();
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get("tab") as Tab) || "overview";
  const nav = useNavigate();
  const [p, setP] = useState<Project | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    setP(null);
    api.project(id).then(setP).catch((e) => setErrors(errorList(e)));
  }, [id]);

  if (errors.length) return <Errors errors={errors} title="Không mở được dự án" />;
  if (!p) return <p className="muted">Đang tải dự án…</p>;
  const readOnly = p.source !== "user";

  const duplicate = async () => {
    const q = await api.duplicate(p.id);
    nav(`/projects/${q.id}?tab=backlog`);
  };
  const remove = async () => {
    if (!confirm(`Xóa dự án "${p.name}" và mọi lần chạy của nó? Không thể hoàn tác.`)) return;
    await api.remove(p.id);
    nav("/");
  };

  return (
    <div>
      <div className="spread" style={{ marginBottom: 14 }}>
        <div>
          <div className="muted small">
            <a href="/" onClick={(e) => (e.preventDefault(), nav("/"))}>Dự án</a> /
          </div>
          <h1>
            {p.name} {readOnly && <span className="badge">bộ dữ liệu chuẩn · chỉ đọc</span>}
          </h1>
        </div>
        <div className="row">
          <button className="btn" onClick={duplicate}>Nhân bản</button>
          {!readOnly && <button className="btn danger" onClick={remove}>Xóa</button>}
          <button className="btn primary" onClick={() => setSp({ tab: "optimize" })}>Chạy tối ưu →</button>
        </div>
      </div>
      <div className="tabs">
        {(
          [
            ["overview", "Tổng quan"],
            ["backlog", `Backlog (${p.requirements.length} yêu cầu)`],
            ["optimize", "Tối ưu & lần chạy"],
          ] as [Tab, string][]
        ).map(([k, label]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setSp({ tab: k })}>
            {label}
          </button>
        ))}
      </div>
      {tab === "overview" && <Overview p={p} />}
      {tab === "backlog" && <BacklogEditor project={p} readOnly={readOnly} onSaved={setP} />}
      {tab === "optimize" && <Optimize p={p} />}
    </div>
  );
}

function Overview({ p }: { p: Project }) {
  const s = useMemo(() => {
    const cost = p.requirements.reduce((a, r) => a + r.cost, 0);
    const weight = p.stakeholders.reduce((a, r) => a + r.weight, 0);
    const deps = p.requirements.reduce((a, r) => a + r.depends_on.length, 0);
    const requested = new Set(p.stakeholders.flatMap((s) => s.requests));
    const top = [...p.stakeholders].sort((a, b) => b.weight - a.weight).slice(0, 6);
    return { cost, weight, deps, unrequested: p.requirements.filter((r) => !requested.has(r.key)).length, top };
  }, [p]);
  return (
    <div className="stack">
      {p.description && <div className="alert info">{p.description}</div>}
      <div className="grid g4">
        <Stat v={fmt(p.requirements.length)} l="Yêu cầu" />
        <Stat v={fmt(p.stakeholders.length)} l="Bên liên quan / khách hàng" />
        <Stat v={fmt(s.cost)} l="Tổng chi phí nếu làm tất cả" />
        <Stat v={fmt(s.weight)} l="Tổng lợi ích nếu đáp ứng tất cả" />
      </div>
      <div className="grid g2">
        <div className="panel">
          <h2>Cấu trúc</h2>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li>{fmt(s.deps)} quan hệ phụ thuộc giữa các yêu cầu</li>
            <li>{fmt(s.unrequested)} yêu cầu không bên liên quan nào trực tiếp cần (chỉ làm nếu là tiên quyết)</li>
            <li>
              Bên liên quan được tính là <b>đáp ứng</b> khi mọi yêu cầu họ cần — kể cả các yêu cầu tiên quyết — đều nằm trong
              đợt phát hành.
            </li>
          </ul>
        </div>
        <div className="panel">
          <h2>Bên liên quan quan trọng nhất</h2>
          <table className="t">
            <tbody>
              {s.top.map((x) => (
                <tr key={x.key}>
                  <td>{x.name || x.key}</td>
                  <td className="num">trọng số {fmt(x.weight)}</td>
                  <td className="muted small">{x.requests.length} yêu cầu</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="panel row">
        <b>Xuất dữ liệu:</b>
        <a className="btn sm" href={exportUrl(p.id, "requirements.csv")}>Yêu cầu (.csv)</a>
        <a className="btn sm" href={exportUrl(p.id, "stakeholders.csv")}>Bên liên quan (.csv)</a>
        <a className="btn sm" href={exportUrl(p.id, "project.json")}>Toàn bộ (.json)</a>
      </div>
    </div>
  );
}

export function Stat({ v, l }: { v: string; l: string }) {
  return (
    <div className="panel stat">
      <div className="v">{v}</div>
      <div className="l">{l}</div>
    </div>
  );
}

const BUDGETS = [5_000, 20_000, 50_000, 100_000];

function Optimize({ p }: { p: Project }) {
  const nav = useNavigate();
  const [algos, setAlgos] = useState<Algorithm[]>([]);
  const [algo, setAlgo] = useState("NSGA-II-NRP");
  const [nEval, setNEval] = useState(20_000);
  const [seed, setSeed] = useState(0);
  const [timeLimit, setTimeLimit] = useState(120);
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const load = () => api.runs(p.id).then(setRuns);
  useEffect(() => {
    api.algorithms().then(setAlgos);
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [p.id]);

  const start = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const r = await api.startRun({ project_id: p.id, algorithm: algo, n_eval: nEval, seed, time_limit: timeLimit });
      nav(`/runs/${r.id}`);
    } catch (e) {
      setErrors(errorList(e));
      setBusy(false);
    }
  };
  const stochastic = !["Greedy", "Greedy-S", "ILP"].includes(algo);
  const bigIlp = algo === "ILP" && p.requirements.length > 300;

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0, 420px) minmax(0, 1fr)" }}>
      <div className="panel stack">
        <h2>Cấu hình lần chạy</h2>
        <div className="stack" style={{ gap: 8 }}>
          {algos.map((a) => (
            <label key={a.name} className={`algo ${algo === a.name ? "on" : ""}`}>
              <input type="radio" name="algo" checked={algo === a.name} onChange={() => setAlgo(a.name)} />
              <div>
                <b>{a.name}</b>
                <div className="muted small">{a.description}</div>
              </div>
            </label>
          ))}
        </div>
        {stochastic && (
          <div className="grid g2">
            <label className="field">
              <span>Ngân sách tìm kiếm (số lần đánh giá)</span>
              <select value={nEval} onChange={(e) => setNEval(+e.target.value)}>
                {BUDGETS.map((b) => (
                  <option key={b} value={b}>{fmt(b)}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Hạt giống ngẫu nhiên (seed)</span>
              <input type="number" min={0} value={seed} onChange={(e) => setSeed(+e.target.value)} />
            </label>
          </div>
        )}
        {algo === "ILP" && (
          <label className="field">
            <span>Giới hạn thời gian (giây)</span>
            <input type="number" min={5} max={7200} value={timeLimit} onChange={(e) => setTimeLimit(+e.target.value)} />
          </label>
        )}
        {bigIlp && (
          <div className="alert info small">
            Dự án có {p.requirements.length} yêu cầu: ILP có thể cần hàng chục phút tới vài giờ để liệt kê toàn bộ đường biên.
            Nếu hết giờ, phần đường biên đã tìm (vùng lợi ích cao) vẫn được lưu.
          </div>
        )}
        <Errors errors={errors} title="Không chạy được" />
        <button className="btn primary" onClick={start} disabled={busy}>
          {busy ? "Đang khởi động…" : `Chạy ${algo}`}
        </button>
      </div>
      <div className="panel">
        <div className="spread">
          <h2>Các lần chạy của dự án</h2>
          {runs && runs.filter((r) => r.state === "done").length >= 2 && (
            <button
              className="btn sm"
              onClick={() => {
                const done = runs.filter((r) => r.state === "done");
                nav(`/runs/${done[0].id}?compare=${done.slice(1, 4).map((r) => r.id).join(",")}`);
              }}
            >
              So sánh các lần chạy gần nhất
            </button>
          )}
        </div>
        {runs === null ? <p className="muted">Đang tải…</p> : <RunTable runs={runs} onChange={load} showProject={false} />}
      </div>
    </div>
  );
}
