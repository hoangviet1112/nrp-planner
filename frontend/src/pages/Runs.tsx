import { useEffect, useState } from "react";
import { api, Run } from "../api";
import RunTable from "../components/RunTable";

export default function RunsPage() {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const load = () => api.runs().then(setRuns);
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="stack">
      <h1>Tất cả lần chạy</h1>
      <div className="panel">{runs === null ? <p className="muted">Đang tải…</p> : <RunTable runs={runs} onChange={load} />}</div>
    </div>
  );
}
