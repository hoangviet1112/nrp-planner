export const fmt = (n: number | undefined | null, digits = 0) =>
  n == null || Number.isNaN(n) ? "–" : n.toLocaleString("vi-VN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const pct = (x: number | undefined | null, digits = 1) => (x == null ? "–" : `${fmt(x * 100, digits)}%`);

export const secs = (s: number | undefined | null) => {
  if (s == null) return "–";
  if (s < 1) return `${fmt(s * 1000)} ms`;
  if (s < 90) return `${fmt(s, 1)} giây`;
  return `${fmt(s / 60, 1)} phút`;
};

export const when = (iso: string) => (iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "");

export const STATE_LABEL: Record<string, string> = {
  queued: "Đang chờ",
  running: "Đang chạy",
  done: "Hoàn tất",
  error: "Lỗi",
  cancelled: "Đã hủy",
};

// Màu cố định theo thuật toán để các đồ thị nhất quán
export const ALGO_COLOR: Record<string, string> = {
  "NSGA-II-NRP": "#2456d6",
  "Greedy-S": "#0f9d76",
  Greedy: "#e08a00",
  "NSGA-II": "#c2410c",
  SPEA2: "#8b5cf6",
  "MOEA/D": "#db2777",
  Random: "#64748b",
  ILP: "#111827",
};
export const colorOf = (a: string, i = 0) => ALGO_COLOR[a] ?? ["#0891b2", "#65a30d", "#9333ea"][i % 3];

/** Phương án lợi ích lớn nhất với chi phí <= ngân sách (điểm sắp theo chi phí tăng). */
export function bestWithin(points: [number, number][], budget: number): number {
  let best = -1;
  for (let i = 0; i < points.length; i++) {
    if (points[i][0] > budget) break;
    if (best < 0 || points[i][1] > points[best][1]) best = i;
  }
  return best;
}

/** Rút gọn số điểm hiển thị (giữ hai đầu), trả về chỉ số gốc. */
export function thin(n: number, max = 1500): number[] {
  if (n <= max) return Array.from({ length: n }, (_, i) => i);
  const step = (n - 1) / (max - 1);
  return Array.from({ length: max }, (_, i) => Math.round(i * step));
}
