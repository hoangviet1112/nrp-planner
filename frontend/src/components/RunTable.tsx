import { useNavigate } from "react-router-dom";
import { api, Run } from "../api";
import { colorOf, fmt, secs, STATE_LABEL, when } from "../format";

export default function RunTable({ runs, onChange, showProject = true }: { runs: Run[]; onChange: () => void; showProject?: boolean }) {
  const nav = useNavigate();
  if (!runs.length) return <p className="muted">Chưa có lần chạy nào.</p>;
  return (
    <div className="scroll" style={{ maxHeight: 560 }}>
      <table className="t">
        <thead>
          <tr>
            <th>Thời điểm</th>
            {showProject && <th>Dự án</th>}
            <th>Thuật toán</th>
            <th>Trạng thái</th>
            <th className="num">Số phương án</th>
            <th className="num">HV</th>
            <th className="num">Thời gian</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.id} style={{ cursor: "pointer" }} onClick={() => nav(`/runs/${r.id}`)}>
              <td className="small">{when(r.created)}</td>
              {showProject && <td>{r.project_name}</td>}
              <td>
                <span className="legend-dot" style={{ background: colorOf(r.algorithm) }} />
                {r.algorithm}
                {!["Greedy", "Greedy-S", "ILP"].includes(r.algorithm) && (
                  <span className="muted small"> · {fmt(r.n_eval)} lượt, seed {r.seed}</span>
                )}
              </td>
              <td>
                <span className={`badge ${r.state}`}>{STATE_LABEL[r.state]}</span>
                {r.algorithm === "ILP" && r.state === "done" && r.meta && !r.meta.complete && (
                  <span className="badge cancelled" style={{ marginLeft: 4 }}>hết giờ</span>
                )}
              </td>
              <td className="num">{r.state === "done" ? fmt(r.n_points) : "–"}</td>
              <td className="num">{r.hv != null ? fmt(r.hv, 4) : "–"}</td>
              <td className="num">{secs(r.time_s)}</td>
              <td className="num" onClick={(e) => e.stopPropagation()}>
                {r.state !== "running" && r.state !== "queued" && (
                  <button
                    className="btn ghost sm danger"
                    title="Xóa lần chạy"
                    onClick={async () => {
                      if (confirm("Xóa lần chạy này?")) {
                        await api.deleteRun(r.id);
                        onChange();
                      }
                    }}
                  >
                    Xóa
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
