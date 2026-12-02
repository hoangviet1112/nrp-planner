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
experiments/       Chạy hàng loạt (run.py), ILP (run_ilp.py), tổng hợp (analyze.py)
data/classic/      nrp1–nrp5        (Xuan và cộng sự)
data/realistic/    nrp-e/g/m 1–4    (Eclipse, Gnome, Mozilla)
data/demo/         demo-shop.json   (backlog minh họa tự soạn, 25 yêu cầu, 12 nhóm khách hàng)
results/           Kết quả: runs/, ilp/, metrics.csv, summary_*.md, figures/
```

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
