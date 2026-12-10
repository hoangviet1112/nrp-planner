# NRP Planner — Tối ưu hóa đa mục tiêu bài toán lập kế hoạch phát hành phần mềm

Đề tài Chuyên đề Công nghệ phần mềm (Trí tuệ tính toán trong CNPM), K50.KMT — ĐHBK Đà Nẵng.

## Cấu trúc

```
core/nrpcore/      Thư viện lõi
  instance.py      Mô hình NRP, đọc dữ liệu Xuan, bao đóng phụ thuộc, đánh giá vector hóa
  problems.py      Bài toán pymoo: mã hóa theo khách hàng / theo yêu cầu, toán tử sửa
  baselines.py     Random Search (mật độ đa dạng), Greedy theo chi phí biên
  ilp.py           ILP ε-constraint (HiGHS) — liệt kê toàn bộ đường biên Pareto chính xác
  algorithms.py    NSGA-II, SPEA2, MOEA/D, NSGA-II-NRP (đề xuất) và các biến thể ablation
  metrics.py       HV, IGD, IGD+, Spread, Vargha–Delaney Â12
core/tests/        Kiểm thử (ILP so khớp với vét cạn 2^n trên bộ nhỏ, ...)
backend/           API FastAPI cho công cụ web
frontend/          Giao diện React + TypeScript
scripts/           Chạy thực nghiệm, khởi động web
experiments/       Chạy hàng loạt (run.py), ILP (run_ilp.py), tổng hợp (analyze.py)
data/classic/      nrp1–nrp5        (Xuan và cộng sự)
data/realistic/    nrp-e/g/m 1–4    (Eclipse, Gnome, Mozilla)
data/demo/         demo-shop.json   (backlog minh họa tự soạn, 25 yêu cầu, 12 nhóm khách hàng)
                   taskhub-*.csv    (backlog thử hư cấu: bản phát hành v3.0 của phần mềm quản lý công việc
                                     TaskHub, 40 tính năng, 15 nhóm khách hàng — dùng để demo nhập CSV)
results/           Kết quả: runs/, ilp/, metrics.csv, summary_*.md, figures/
```

## Công cụ web (demo)

```powershell
# Windows — tự cài đặt, build giao diện (nếu có Node.js) và mở trình duyệt tại http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\web.ps1
```
```bash
bash scripts/web.sh        # Linux / macOS
```

Chức năng: quản lý dự án (tạo mới, nhân bản, nhập/xuất CSV, 17 bộ dữ liệu chuẩn chỉ đọc + dự án minh họa
"Web bán hàng"), chỉnh sửa backlog có kiểm tra hợp lệ (mã trùng, mã không tồn tại, phụ thuộc vòng tròn),
chạy 8 thuật toán ở tiến trình nền với tiến độ trực tiếp (SSE) và nút hủy, đường biên Pareto tương tác,
chọn phương án tốt nhất theo ngân sách, xem chi tiết kế hoạch (yêu cầu, bên liên quan được/chưa đáp ứng và
yêu cầu còn thiếu), ghim và so sánh hai phương án, so sánh nhiều thuật toán trên cùng đồ thị, xuất kế hoạch CSV.

| Thành phần | Công nghệ | Thư mục |
|---|---|---|
| Thư viện thuật toán | Python, pymoo, HiGHS | `core/` |
| API | FastAPI, tiến trình nền (ProcessPool), lưu trữ JSON | `backend/app/` (kiểm thử: `backend/tests/`) |
| Giao diện | React 18, TypeScript, Vite, Recharts | `frontend/src/` (bản build: `frontend/dist/`) |

Phát triển giao diện: chạy backend (`cd backend; uvicorn app.main:app --port 8000`) và `cd frontend; npm run dev`
(cổng 5173, tự chuyển tiếp `/api`). Dữ liệu người dùng lưu trong `webdata/` (không đưa lên git).

## Cài đặt

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e "core[dev]"
pytest -q core/tests
```

## Chạy thực nghiệm

```bash
# Bộ chính (RQ2): Random, Greedy, NSGA-II, SPEA2, MOEA/D, NSGA-II-NRP × 17 bộ × 30 lần
python experiments/run.py --set main --instances all --runs 30 --jobs 8
# Ablation (RQ4)
python experiments/run.py --set ablation --instances all --runs 30 --jobs 8
# ILP (RQ1, RQ3) — giới hạn thời gian mỗi bộ dữ liệu
python experiments/run_ilp.py --instances demo-shop nrp1 nrp2 nrp5 --time-limit 3600
# Tổng hợp bảng và hình
python experiments/analyze.py
```

Mỗi lần chạy lưu một tệp JSON riêng, nên có thể dừng (Ctrl+C) và chạy lại lệnh để tiếp tục.

## Nguồn dữ liệu

Các bộ nrp1–nrp5 và nrp-e/g/m là bộ chuẩn của Xuan và cộng sự (IEEE TSE 2012), bản gốc trên
Zenodo (nrpClassic). Bản dùng ở đây lấy từ hai kho GitHub công khai độc lập
(`dathpo/Next_Release_Problem_-_Genetic_Algorithm`, `tiggerdine-uni/multi-objective-optimisation`),
đã kiểm tra hai bản trùng khớp từng byte và quy mô khớp bảng công bố (kiểm thử
`test_published_instance_sizes`).

## Chạy toàn bộ trên máy bàn

Yêu cầu: Python 3.10–3.13, CPU nhiều nhân (khuyến nghị ≥ 8 luồng), RAM ≥ 8 GB
(mỗi tiến trình ~150 MB), ổ trống ~1 GB. Không cần GPU.

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
```
```bash
# Linux / macOS
bash scripts/run_all.sh
```

Script tự tạo môi trường ảo, chạy kiểm thử, đo tốc độ máy và in ước lượng thời gian, rồi chạy lần lượt:
thực nghiệm chính → ablation → ILP → tổng hợp. Dừng giữa chừng (Ctrl+C) rồi chạy lại sẽ tiếp tục
từ chỗ dừng. Nên tắt chế độ ngủ của máy trong thời gian chạy.

## Cấu hình thực nghiệm (đã chốt)

| Tham số | Giá trị |
|---|---|
| Số lần chạy độc lập | 30 (seed 0–29) |
| Ngân sách | 50.000 lần đánh giá; báo cáo thêm tại 10.000 và 20.000 (ảnh chụp kho lưu trữ) |
| Quần thể | 100; lai ghép hai điểm p = 0,9; đột biến lật bit 1/n (thuật toán chuẩn) |
| NSGA-II-NRP (v2) | Kho lưu trữ khởi tạo bằng toàn bộ hai chuỗi tham lam (Greedy, Greedy-S; tính vào ngân sách); 20% quần thể là hạt giống từ hai chuỗi; đột biến lật bit 1/m; mỗi 5 thế hệ: tìm kiếm cục bộ thêm/bớt khách hàng tại 20 điểm biên của các khoảng trống lớn nhất trong kho + lấp khoảng trống theo ngân sách (2 lời giải/khoảng) |
| Greedy-S | Tham lam nhận biết cộng hưởng: tỷ lệ (lợi ích thực tăng thêm, gồm khách hàng được đáp ứng kéo theo) / chi phí biên |
| Baseline công bằng | NSGA-II/SPEA2/MOEA/D chạy cả cấu hình mặc định và "+DD" (khởi tạo mật độ đa dạng) |
| ILP | HiGHS 1 luồng, giới hạn 2 giờ/bộ dữ liệu |
| Thống kê | Wilcoxon rank-sum + hiệu chỉnh Holm + Vargha–Delaney Â12 mỗi bộ; Friedman + hậu nghiệm Holm trên toàn bộ |

## Lịch sử phiên bản thuật toán

- **v1** (chạy 06–07/12/2026, lưu trong `results/runs_v1/`): khởi tạo có hướng + đột biến theo chi phí biên
  + tìm kiếm cục bộ trên quần thể. Kết quả: vượt mọi MOEA (Friedman p < 1e-22) nhưng **kém Greedy trên 14/17 bộ**
  (dù cả hai cách đường biên chính xác < 1% HV); ablation cho thấy đột biến theo chi phí biên không có ích.
- **v2**: dùng phân tích của v1 — đường biên tham lam hụt nhiều nhất ở vùng ngân sách thấp (5–10% tổng chi phí,
  thiếu 4–9% lợi ích so với tối ưu) do bỏ qua cộng hưởng giữa các khách hàng dùng chung yêu cầu → thêm Greedy-S,
  nạp cả hai chuỗi vào kho, tìm kiếm cục bộ/lấp khoảng trống trên kho; bỏ đột biến theo chi phí biên.
