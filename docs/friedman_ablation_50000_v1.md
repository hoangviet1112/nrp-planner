# So sánh trên toàn bộ bộ dữ liệu — ablation, ngân sách 50,000


## HV: Friedman χ² = 129.60, p = 3.42e-24 (N = 17 bộ, k = 9 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/no-mut | 1.18 | 6.95e-01 |
| NSGA-II-NRP | 2.06 | đối chứng |
| NSGA-II-NRP/ls-random | 2.88 | 6.95e-01 |
| NSGA-II-NRP/seed-only | 4.24 | 6.15e-02 |
| NSGA-II-NRP/no-ls | 4.88 | 1.06e-02 |
| NSGA-II-NRP/no-greedy | 6.06 | 1.03e-04 |
| NSGA-II-NRP/no-seed | 6.71 | 4.52e-06 |
| NSGA-II | 8.12 | 7.82e-10 |
| NSGA-II/req | 8.88 | 3.00e-12 |

## IGD: Friedman χ² = 128.28, p = 6.42e-24 (N = 17 bộ, k = 9 thuật toán)

| Thuật toán | Thứ hạng TB | p hậu nghiệm (Holm) so với NSGA-II-NRP |
|---|---|---|
| NSGA-II-NRP/no-mut | 1.24 | 6.95e-01 |
| NSGA-II-NRP | 2.00 | đối chứng |
| NSGA-II-NRP/ls-random | 2.88 | 6.95e-01 |
| NSGA-II-NRP/seed-only | 4.29 | 4.38e-02 |
| NSGA-II-NRP/no-ls | 4.94 | 6.97e-03 |
| NSGA-II-NRP/no-greedy | 6.06 | 7.77e-05 |
| NSGA-II-NRP/no-seed | 6.59 | 6.22e-06 |
| NSGA-II | 8.12 | 5.17e-10 |
| NSGA-II/req | 8.88 | 1.89e-12 |
