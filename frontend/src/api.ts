// Kiểu dữ liệu và hàm gọi API backend.

export interface Requirement {
  key: string;
  title: string;
  cost: number;
  depends_on: string[];
}
export interface Stakeholder {
  key: string;
  name: string;
  weight: number;
  requests: string[];
}
export interface ProjectData {
  name: string;
  description: string;
  requirements: Requirement[];
  stakeholders: Stakeholder[];
}
export interface Project extends ProjectData {
  id: string;
  source: "user" | "benchmark";
  created: string;
  updated: string;
}
export interface ProjectSummary {
  id: string;
  name: string;
  source: "user" | "benchmark";
  group: "user" | "classic" | "realistic";
  description: string;
  requirements: number | null;
  stakeholders: number | null;
  updated: string;
}
export interface Algorithm {
  name: string;
  description: string;
}
export type RunState = "queued" | "running" | "done" | "error" | "cancelled";
export interface Live {
  state: RunState;
  done?: number;
  total?: number;
  hv?: number;
  front_size?: number;
  preview?: [number, number][];
  elapsed?: number;
  message?: string;
  error?: string;
}
export interface Run {
  id: string;
  project_id: string;
  project_name: string;
  algorithm: string;
  n_eval: number;
  seed: number;
  time_limit: number;
  state: RunState;
  created: string;
  n: number;
  m: number;
  total_cost: number;
  total_weight: number;
  time_s?: number;
  hv?: number;
  n_points?: number;
  error?: string;
  trace?: [number, number][];
  meta?: { complete?: boolean; points?: number };
  live?: Live | null;
}
export interface Plan {
  index: number;
  cost: number;
  profit: number;
  cost_share: number;
  profit_share: number;
  requirements: Requirement[];
  satisfied: (Stakeholder & { index: number })[];
  unsatisfied: (Stakeholder & { index: number; missing: string[] })[];
}
export interface Front {
  points: [number, number][]; // [chi phí, lợi ích], sắp theo chi phí tăng
  algorithm: string;
  total_cost: number;
  total_weight: number;
}

export class ApiError extends Error {
  errors: string[];
  constructor(errors: string[]) {
    super(errors.join("\n"));
    this.errors = errors;
  }
}

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "Content-Type": "application/json" };
  }
  const r = await fetch(url, init);
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data?.detail;
    if (d?.errors) throw new ApiError(d.errors);
    if (Array.isArray(d)) throw new ApiError(d.map((e: { loc: string[]; msg: string }) => `${e.loc.slice(1).join(".")}: ${e.msg}`));
    throw new ApiError([typeof d === "string" ? d : `Lỗi ${r.status}`]);
  }
  return data as T;
}

export const api = {
  projects: () => req<ProjectSummary[]>("GET", "/api/projects"),
  project: (id: string) => req<Project>("GET", `/api/projects/${id}`),
  validate: (p: ProjectData) => req<{ errors: string[] }>("POST", "/api/projects/validate", p),
  create: (p: ProjectData) => req<Project>("POST", "/api/projects", p),
  update: (id: string, p: ProjectData) => req<Project>("PUT", `/api/projects/${id}`, p),
  duplicate: (id: string) => req<Project>("POST", `/api/projects/${id}/duplicate`),
  remove: (id: string) => req<void>("DELETE", `/api/projects/${id}`),
  importCsv: (f: FormData) => req<Project>("POST", "/api/projects/import", f),
  algorithms: () => req<Algorithm[]>("GET", "/api/algorithms"),
  runs: (projectId?: string) => req<Run[]>("GET", `/api/runs${projectId ? `?project_id=${projectId}` : ""}`),
  run: (id: string) => req<Run>("GET", `/api/runs/${id}`),
  startRun: (b: { project_id: string; algorithm: string; n_eval: number; seed: number; time_limit: number }) =>
    req<Run>("POST", "/api/runs", b),
  cancelRun: (id: string) => req<{ ok: boolean }>("POST", `/api/runs/${id}/cancel`),
  deleteRun: (id: string) => req<void>("DELETE", `/api/runs/${id}`),
  front: (id: string) => req<Front>("GET", `/api/runs/${id}/front`),
  plan: (id: string, k: number) => req<Plan>("GET", `/api/runs/${id}/plans/${k}`),
};

export const exportUrl = (pid: string, kind: string) => `/api/projects/${pid}/export/${kind}`;
export const planCsvUrl = (rid: string, k: number) => `/api/runs/${rid}/plans/${k}/csv`;
export const templateUrl = (kind: string) => `/api/templates/${kind}`;

/** Theo dõi tiến độ bằng Server-Sent Events; trả về hàm hủy theo dõi. */
export function watchRun(id: string, onUpdate: (l: Live) => void): () => void {
  const es = new EventSource(`/api/runs/${id}/events`);
  es.onmessage = (e) => {
    const l = JSON.parse(e.data) as Live;
    onUpdate(l);
    if (["done", "error", "cancelled"].includes(l.state)) es.close();
  };
  es.onerror = () => es.close();
  return () => es.close();
}
