# So sánh trên toàn bộ bộ dữ liệu — ablation, ngân sách 10,000


## HV: Friedman χ² = 147.02, p = 3.65e-27 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 7.77e-01 |
| NSGA-II-NRP | 1.71 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.06 | 3.85e-01 |
| NSGA-II-NRP/no-ls | 4.06 | 7.04e-02 |
| Greedy-U | 5.12 | 4.07e-03 |
| NSGA-II-NRP/no-synergy | 6.12 | 1.08e-04 |
| NSGA-II-NRP/no-archive-seed | 6.53 | 2.04e-05 |
| NSGA-II-NRP/no-seed | 8.00 | 9.47e-09 |
| NSGA-II | 9.12 | 7.62e-12 |
| NSGA-II/req | 9.88 | 3.10e-14 |

## IGD: Friedman χ² = 146.62, p = 4.42e-27 (N = 17 bộ, k = 10 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/marginal-mut | 1.41 | 7.77e-01 |
| NSGA-II-NRP | 1.71 | đối chứng |
| NSGA-II-NRP/no-gapfill | 3.06 | 3.85e-01 |
| NSGA-II-NRP/no-ls | 4.06 | 7.04e-02 |
| Greedy-U | 5.12 | 4.07e-03 |
| NSGA-II-NRP/no-synergy | 6.12 | 1.08e-04 |
| NSGA-II-NRP/no-archive-seed | 6.53 | 2.04e-05 |
| NSGA-II-NRP/no-seed | 8.06 | 6.65e-09 |
| NSGA-II | 9.12 | 7.62e-12 |
| NSGA-II/req | 9.82 | 4.87e-14 |
