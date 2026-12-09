import { CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { fmt, thin } from "../format";

export interface Series {
  id: string;
  label: string;
  color: string;
  points: [number, number][]; // [chi phí, lợi ích]
  main?: boolean;
}

interface Pt {
  cost: number;
  profit: number;
  idx: number;
}

export default function ParetoChart({
  series, budget, selected, pinned, onSelect, height = 420,
}: {
  series: Series[];
  budget?: number;
  selected?: [number, number] | null;
  pinned?: [number, number] | null;
  onSelect?: (idx: number) => void;
  height?: number;
}) {
  const data = series.map((s) => ({
    ...s,
    pts: thin(s.points.length, s.main ? 2500 : 1200).map((i) => ({ cost: s.points[i][0], profit: s.points[i][1], idx: i })),
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 10, right: 20, bottom: 30, left: 20 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e8ecf3" />
        <XAxis type="number" dataKey="cost" name="Chi phí" tickFormatter={(v) => fmt(v)}
          label={{ value: "Chi phí", position: "insideBottom", offset: -18, fill: "#5b6472" }} />
        <YAxis type="number" dataKey="profit" name="Lợi ích" tickFormatter={(v) => fmt(v)} width={70}
          label={{ value: "Lợi ích", angle: -90, position: "insideLeft", offset: -8, fill: "#5b6472" }} />
        <ZAxis range={[26, 26]} />
        <Tooltip
          cursor={{ strokeDasharray: "3 3" }}
          content={({ payload }) => {
            const p = payload?.[0]?.payload as Pt | undefined;
            if (!p) return null;
            return (
              <div className="panel small" style={{ padding: "6px 10px" }}>
                Chi phí <b>{fmt(p.cost)}</b> · Lợi ích <b>{fmt(p.profit)}</b>
                {onSelect && <div className="muted">Bấm để xem kế hoạch</div>}
              </div>
            );
          }}
        />
        <Legend verticalAlign="top" height={30} />
        {budget != null && (
          <ReferenceLine x={budget} stroke="#c0262d" strokeDasharray="5 4"
            label={{ value: `Ngân sách ${fmt(budget)}`, position: "insideTopRight", fill: "#c0262d", fontSize: 12 }} />
        )}
        {data.map((s) => (
          <Scatter
            key={s.id}
            name={s.label}
            data={s.pts}
            fill={s.color}
            fillOpacity={s.main ? 0.9 : 0.55}
            isAnimationActive={false}
            onClick={s.main && onSelect ? (p: unknown) => onSelect((p as Pt).idx) : undefined}
            style={s.main && onSelect ? { cursor: "pointer" } : undefined}
          />
        ))}
        {pinned && (
          <Scatter name="Phương án đã ghim" data={[{ cost: pinned[0], profit: pinned[1] }]} fill="#f59e0b"
            isAnimationActive={false} legendType="diamond"
            shape={(p: { cx?: number; cy?: number }) => (
              <rect x={(p.cx ?? 0) - 7} y={(p.cy ?? 0) - 7} width={14} height={14} fill="#f59e0b" stroke="white" strokeWidth={2}
                transform={`rotate(45 ${p.cx} ${p.cy})`} />
            )} />
        )}
        {selected && (
          <Scatter name="Phương án đang xem" data={[{ cost: selected[0], profit: selected[1] }]} fill="#c0262d"
            isAnimationActive={false} legendType="circle"
            shape={(p: { cx?: number; cy?: number }) => (
              <circle cx={p.cx} cy={p.cy} r={8} fill="#c0262d" stroke="white" strokeWidth={2.5} />
            )} />
        )}
      </ScatterChart>
    </ResponsiveContainer>
  );
}
