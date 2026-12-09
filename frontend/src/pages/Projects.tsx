import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ProjectSummary, templateUrl } from "../api";
import Errors, { errorList } from "../components/Errors";
import { fmt, when } from "../format";

const BLANK = {
  name: "Dự án mới",
  description: "",
  requirements: [{ key: "R01", title: "Yêu cầu đầu tiên", cost: 1, depends_on: [] }],
  stakeholders: [{ key: "S01", name: "Bên liên quan 1", weight: 1, requests: ["R01"] }],
};

export default function ProjectsPage() {
  const nav = useNavigate();
  const [items, setItems] = useState<ProjectSummary[] | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [showImport, setShowImport] = useState(false);

  const load = () => api.projects().then(setItems).catch((e) => setErrors(errorList(e)));
  useEffect(() => {
    load();
  }, []);

  const createBlank = async () => {
    try {
      const p = await api.create(BLANK);
      nav(`/projects/${p.id}?tab=backlog`);
    } catch (e) {
      setErrors(errorList(e));
    }
  };

  const mine = items?.filter((p) => p.group === "user") ?? [];
  const classic = items?.filter((p) => p.group === "classic") ?? [];
  const realistic = items?.filter((p) => p.group === "realistic") ?? [];

  return (
    <div className="stack">
      <div className="spread">
        <div>
          <h1>Lập kế hoạch phát hành phần mềm tối ưu</h1>
          <div className="muted">
            Chọn tập yêu cầu cho đợt phát hành tới sao cho <b>lợi ích</b> cho các bên liên quan lớn nhất với <b>chi phí</b> thấp
            nhất — bài toán Next Release Problem (NRP), giải bằng NSGA-II-NRP.
          </div>
        </div>
        <div className="row">
          <button className="btn" onClick={() => setShowImport((v) => !v)}>Nhập từ CSV</button>
          <button className="btn primary" onClick={createBlank}>+ Dự án mới</button>
        </div>
      </div>
      <Errors errors={errors} title="Lỗi" />
      {showImport && <ImportForm onDone={(id) => nav(`/projects/${id}`)} />}

      <section>
        <h2>Dự án của tôi</h2>
        {items === null ? (
          <p className="muted">Đang tải…</p>
        ) : mine.length === 0 ? (
          <p className="muted">Chưa có dự án. Tạo mới hoặc nhập từ CSV.</p>
        ) : (
          <div className="grid g3">
            {mine.map((p) => (
              <div key={p.id} className="panel card" onClick={() => nav(`/projects/${p.id}`)}>
                <h3>{p.name}</h3>
                <div className="muted small" style={{ minHeight: 40 }}>{p.description || "Không có mô tả"}</div>
                <div className="row small" style={{ marginTop: 10 }}>
                  <span className="badge">{fmt(p.requirements)} yêu cầu</span>
                  <span className="badge">{fmt(p.stakeholders)} bên liên quan</span>
                  <span className="muted">· sửa {when(p.updated)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="panel">
        <h2>Bộ dữ liệu chuẩn (chỉ đọc)</h2>
        <p className="muted small" style={{ marginTop: -6 }}>
          Bộ dữ liệu của Xuan và cộng sự (IEEE TSE 2012) dùng trong thực nghiệm của đề tài. Mở để chạy thử; muốn chỉnh sửa thì
          nhân bản thành dự án của bạn.
        </p>
        <div className="grid g2">
          <BenchList title="Kinh điển (tổng hợp, có phụ thuộc nhiều tầng)" items={classic} />
          <BenchList title="Thực tế (khai thác từ kho lỗi Eclipse, Gnome, Mozilla)" items={realistic} />
        </div>
      </section>
    </div>
  );
}

function BenchList({ title, items }: { title: string; items: ProjectSummary[] }) {
  const nav = useNavigate();
  return (
    <div>
      <h3>{title}</h3>
      <div className="row">
        {items.map((p) => (
          <button key={p.id} className="btn sm" onClick={() => nav(`/projects/${p.id}`)}>
            {p.name}
          </button>
        ))}
      </div>
    </div>
  );
}

function ImportForm({ onDone }: { onDone: (id: string) => void }) {
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setErrors([]);
    try {
      const p = await api.importCsv(new FormData(e.currentTarget));
      onDone(p.id);
    } catch (err) {
      setErrors(errorList(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="panel stack" onSubmit={submit}>
      <h2>Nhập backlog từ hai tệp CSV</h2>
      <div className="muted small">
        Tệp yêu cầu gồm các cột <span className="mono">ma, ten, chi_phi, phu_thuoc</span>; tệp bên liên quan gồm{" "}
        <span className="mono">ma, ten, trong_so, yeu_cau</span>. Nhiều mã trong một ô ngăn cách bằng dấu chấm phẩy (;). Tải mẫu:{" "}
        <a href={templateUrl("requirements.csv")}>yêu cầu</a> · <a href={templateUrl("stakeholders.csv")}>bên liên quan</a>.
      </div>
      <div className="grid g3">
        <label className="field">
          <span>Tên dự án</span>
          <input name="name" required defaultValue="Dự án nhập từ CSV" />
        </label>
        <label className="field">
          <span>Tệp yêu cầu (.csv)</span>
          <input name="requirements" type="file" accept=".csv,text/csv" required />
        </label>
        <label className="field">
          <span>Tệp bên liên quan (.csv)</span>
          <input name="stakeholders" type="file" accept=".csv,text/csv" required />
        </label>
      </div>
      <Errors errors={errors} title="Không nhập được" />
      <div>
        <button className="btn primary" disabled={busy}>{busy ? "Đang nhập…" : "Nhập"}</button>
      </div>
    </form>
  );
}
