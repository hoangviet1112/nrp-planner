# So sánh trên toàn bộ bộ dữ liệu — ablation, ngân sách 50,000


## HV: Friedman χ² = 143.31, p = 2.14e-26 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 6.50e-01 |
| NSGA-II-NRP | 1.88 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.18 | 4.25e-01 |
| NSGA-II-NRP/no-ls | 4.00 | 1.24e-01 |
| Greedy-U | 5.12 | 7.35e-03 |
| NSGA-II-NRP/no-synergy | 5.94 | 4.64e-04 |
| NSGA-II-NRP/no-archive-seed | 6.47 | 5.97e-05 |
| NSGA-II-NRP/no-seed | 8.00 | 2.69e-08 |
| NSGA-II | 9.12 | 2.59e-11 |
| NSGA-II/req | 9.88 | 1.19e-13 |

## IGD: Friedman χ² = 143.53, p = 1.93e-26 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 6.50e-01 |
| NSGA-II-NRP | 1.88 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.12 | 4.68e-01 |
| NSGA-II-NRP/no-ls | 4.00 | 1.24e-01 |
| Greedy-U | 5.12 | 7.35e-03 |
| NSGA-II-NRP/no-synergy | 6.00 | 3.67e-04 |
| NSGA-II-NRP/no-archive-seed | 6.47 | 5.97e-05 |
| NSGA-II-NRP/no-seed | 8.06 | 1.90e-08 |
| NSGA-II | 9.12 | 2.59e-11 |
| NSGA-II/req | 9.82 | 1.85e-13 |
