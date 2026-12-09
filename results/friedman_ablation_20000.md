# So sánh trên toàn bộ bộ dữ liệu — ablation, ngân sách 20,000


## HV: Friedman χ² = 144.76, p = 1.07e-26 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 6.92e-01 |
| NSGA-II-NRP | 1.82 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.18 | 3.85e-01 |
| NSGA-II-NRP/no-ls | 3.94 | 1.24e-01 |
| Greedy-U | 5.12 | 6.05e-03 |
| NSGA-II-NRP/no-synergy | 6.00 | 2.89e-04 |
| NSGA-II-NRP/no-archive-seed | 6.53 | 3.51e-05 |
| NSGA-II-NRP/no-seed | 8.00 | 1.90e-08 |
| NSGA-II | 9.12 | 1.73e-11 |
| NSGA-II/req | 9.88 | 7.63e-14 |

## IGD: Friedman χ² = 144.21, p = 1.39e-26 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 6.92e-01 |
| NSGA-II-NRP | 1.82 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.18 | 3.85e-01 |
| NSGA-II-NRP/no-ls | 4.00 | 1.08e-01 |
| Greedy-U | 5.12 | 6.05e-03 |
| NSGA-II-NRP/no-synergy | 6.00 | 2.89e-04 |
| NSGA-II-NRP/no-archive-seed | 6.47 | 4.59e-05 |
| NSGA-II-NRP/no-seed | 8.00 | 1.90e-08 |
| NSGA-II | 9.12 | 1.73e-11 |
| NSGA-II/req | 9.88 | 7.63e-14 |
