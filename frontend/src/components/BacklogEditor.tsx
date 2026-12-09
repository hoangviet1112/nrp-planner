import { useMemo, useState } from "react";
import { api, Project, ProjectData, Requirement, Stakeholder } from "../api";
import Errors, { errorList } from "./Errors";
import { fmt } from "../format";

const PAGE = 50;
const splitKeys = (s: string) =>
  s
    .split(/[;,\s]+/)
    .map((x) => x.trim())
    .filter(Boolean);

function nextKey(prefix: string, keys: string[]) {
  let i = keys.length + 1;
  const set = new Set(keys);
  while (set.has(`${prefix}${String(i).padStart(2, "0")}`)) i++;
  return `${prefix}${String(i).padStart(2, "0")}`;
}

export default function BacklogEditor({ project, readOnly, onSaved }: { project: Project; readOnly: boolean; onSaved: (p: Project) => void }) {
  const [d, setD] = useState<ProjectData>(() => ({
    name: project.name,
    description: project.description,
    requirements: project.requirements.map((r) => ({ ...r })),
    stakeholders: project.stakeholders.map((s) => ({ ...s })),
  }));
  const [dirty, setDirty] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  const change = (f: (x: ProjectData) => ProjectData) => {
    setD((x) => f(x));
    setDirty(true);
    setOk("");
  };
  const setReq = (i: number, patch: Partial<Requirement>) =>
    change((x) => ({ ...x, requirements: x.requirements.map((r, j) => (j === i ? { ...r, ...patch } : r)) }));
  const setStk = (i: number, patch: Partial<Stakeholder>) =>
    change((x) => ({ ...x, stakeholders: x.stakeholders.map((s, j) => (j === i ? { ...s, ...patch } : s)) }));

  const save = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const p = await api.update(project.id, d);
      onSaved(p);
      setDirty(false);
      setOk("Đã lưu.");
    } catch (e) {
      setErrors(errorList(e));
    } finally {
      setBusy(false);
    }
  };
  const check = async () => {
    const r = await api.validate(d);
    setErrors(r.errors);
    setOk(r.errors.length ? "" : "Dữ liệu hợp lệ.");
  };

  const reqKeys = useMemo(() => new Set(d.requirements.map((r) => r.key)), [d.requirements]);

  return (
    <div className="stack">
      {readOnly ? (
        <div className="alert info">Bộ dữ liệu chuẩn là chỉ đọc. Bấm “Nhân bản” ở trên để có bản chỉnh sửa được.</div>
      ) : (
        <div className="panel spread" style={{ position: "sticky", top: 0, zIndex: 2 }}>
          <div className="row" style={{ flex: 1 }}>
            <label className="field" style={{ flex: 1, minWidth: 220 }}>
              <span>Tên dự án</span>
              <input value={d.name} onChange={(e) => change((x) => ({ ...x, name: e.target.value }))} />
            </label>
            <label className="field" style={{ flex: 2, minWidth: 260 }}>
              <span>Mô tả</span>
              <input value={d.description} onChange={(e) => change((x) => ({ ...x, description: e.target.value }))} />
            </label>
          </div>
          <div className="row">
            {ok && <span style={{ color: "var(--ok)" }}>{ok}</span>}
            {dirty && <span className="muted small">Có thay đổi chưa lưu</span>}
            <button className="btn" onClick={check}>Kiểm tra</button>
            <button className="btn primary" onClick={save} disabled={!dirty || busy}>{busy ? "Đang lưu…" : "Lưu"}</button>
          </div>
        </div>
      )}
      <Errors errors={errors} />

      <Table
        title="Yêu cầu"
        hint="Chi phí: công sức ước lượng (ví dụ story point). Phụ thuộc: mã các yêu cầu phải làm trước, cách nhau bằng dấu ; hoặc dấu phẩy."
        rows={d.requirements}
        readOnly={readOnly}
        filterText={(r) => `${r.key} ${r.title}`}
        onAdd={() =>
          change((x) => ({ ...x, requirements: [...x.requirements, { key: nextKey("R", x.requirements.map((r) => r.key)), title: "", cost: 1, depends_on: [] }] }))
        }
        onRemove={(i) =>
          change((x) => {
            const key = x.requirements[i].key;
            return {
              ...x,
              requirements: x.requirements.filter((_, j) => j !== i).map((r) => ({ ...r, depends_on: r.depends_on.filter((k) => k !== key) })),
              stakeholders: x.stakeholders.map((s) => ({ ...s, requests: s.requests.filter((k) => k !== key) })),
            };
          })
        }
        head={
          <>
            <th style={{ width: 110 }}>Mã</th>
            <th>Tên yêu cầu</th>
            <th className="num" style={{ width: 100 }}>Chi phí</th>
            <th style={{ width: 240 }}>Phụ thuộc (tiên quyết)</th>
          </>
        }
        cells={(r, i) => (
          <>
            <td><input value={r.key} disabled={readOnly} onChange={(e) => setReq(i, { key: e.target.value.trim() })} /></td>
            <td><input value={r.title} disabled={readOnly} onChange={(e) => setReq(i, { title: e.target.value })} /></td>
            <td><input type="number" min={1} value={r.cost} disabled={readOnly} onChange={(e) => setReq(i, { cost: Math.max(1, +e.target.value || 1) })} style={{ textAlign: "right" }} /></td>
            <td>
              <KeysInput value={r.depends_on} disabled={readOnly} known={reqKeys} onChange={(v) => setReq(i, { depends_on: v })} />
            </td>
          </>
        )}
      />

      <Table
        title="Bên liên quan (khách hàng, nhóm người dùng)"
        hint="Trọng số: mức quan trọng. Yêu cầu: mã các yêu cầu bên này cần (đáp ứng khi có đủ tất cả)."
        rows={d.stakeholders}
        readOnly={readOnly}
        filterText={(s) => `${s.key} ${s.name}`}
        onAdd={() =>
          change((x) => ({ ...x, stakeholders: [...x.stakeholders, { key: nextKey("S", x.stakeholders.map((s) => s.key)), name: "", weight: 1, requests: [] }] }))
        }
        onRemove={(i) => change((x) => ({ ...x, stakeholders: x.stakeholders.filter((_, j) => j !== i) }))}
        head={
          <>
            <th style={{ width: 110 }}>Mã</th>
            <th>Tên</th>
            <th className="num" style={{ width: 100 }}>Trọng số</th>
            <th style={{ width: 320 }}>Yêu cầu cần</th>
          </>
        }
        cells={(s, i) => (
          <>
            <td><input value={s.key} disabled={readOnly} onChange={(e) => setStk(i, { key: e.target.value.trim() })} /></td>
            <td><input value={s.name} disabled={readOnly} onChange={(e) => setStk(i, { name: e.target.value })} /></td>
            <td><input type="number" min={1} value={s.weight} disabled={readOnly} onChange={(e) => setStk(i, { weight: Math.max(1, +e.target.value || 1) })} style={{ textAlign: "right" }} /></td>
            <td>
              <KeysInput value={s.requests} disabled={readOnly} known={reqKeys} onChange={(v) => setStk(i, { requests: v })} />
            </td>
          </>
        )}
      />
    </div>
  );
}

function KeysInput({ value, onChange, known, disabled }: { value: string[]; onChange: (v: string[]) => void; known: Set<string>; disabled: boolean }) {
  const [text, setText] = useState(value.join("; "));
  const [focused, setFocused] = useState(false);
  const shown = focused ? text : value.join("; ");
  const unknown = value.filter((k) => !known.has(k));
  return (
    <input
      value={shown}
      disabled={disabled}
      title={unknown.length ? `Mã không tồn tại: ${unknown.join(", ")}` : undefined}
      style={unknown.length ? { borderColor: "var(--bad)" } : undefined}
      onFocus={() => {
        setText(value.join("; "));
        setFocused(true);
      }}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        setFocused(false);
        const v = splitKeys(text);
        if (v.join(";") !== value.join(";")) onChange(v);
      }}
      placeholder="—"
    />
  );
}

function Table<T>({
  title, hint, rows, head, cells, onAdd, onRemove, readOnly, filterText,
}: {
  title: string;
  hint: string;
  rows: T[];
  head: React.ReactNode;
  cells: (r: T, i: number) => React.ReactNode;
  onAdd: () => void;
  onRemove: (i: number) => void;
  readOnly: boolean;
  filterText: (r: T) => string;
}) {
  const [page, setPage] = useState(0);
  const [q, setQ] = useState("");
  const idx = useMemo(() => {
    const all = rows.map((_, i) => i);
    if (!q.trim()) return all;
    const s = q.toLowerCase();
    return all.filter((i) => filterText(rows[i]).toLowerCase().includes(s));
  }, [rows, q, filterText]);
  const pages = Math.max(1, Math.ceil(idx.length / PAGE));
  const p = Math.min(page, pages - 1);
  const view = idx.slice(p * PAGE, (p + 1) * PAGE);
  return (
    <div className="panel">
      <div className="spread">
        <div>
          <h2 style={{ marginBottom: 2 }}>{title} <span className="muted small">({fmt(rows.length)})</span></h2>
          <div className="muted small">{hint}</div>
        </div>
        <div className="row">
          <input placeholder="Tìm theo mã hoặc tên…" value={q} onChange={(e) => (setQ(e.target.value), setPage(0))} />
          {!readOnly && <button className="btn" onClick={() => (onAdd(), setPage(Math.floor(rows.length / PAGE)))}>+ Thêm dòng</button>}
        </div>
      </div>
      <table className="t" style={{ marginTop: 10 }}>
        <thead>
          <tr>
            {head}
            {!readOnly && <th style={{ width: 50 }} />}
          </tr>
        </thead>
        <tbody>
          {view.map((i) => (
            <tr key={i}>
              {cells(rows[i], i)}
              {!readOnly && (
                <td>
                  <button className="btn ghost sm danger" title="Xóa dòng" onClick={() => onRemove(i)}>✕</button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {pages > 1 && (
        <div className="row" style={{ marginTop: 10 }}>
          <button className="btn sm" disabled={p === 0} onClick={() => setPage(p - 1)}>‹ Trước</button>
          <span className="muted small">Trang {p + 1}/{pages} · {fmt(idx.length)} dòng</span>
          <button className="btn sm" disabled={p >= pages - 1} onClick={() => setPage(p + 1)}>Sau ›</button>
        </div>
      )}
    </div>
  );
}
