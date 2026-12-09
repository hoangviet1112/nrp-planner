"""API của công cụ NRP Planner.

Chạy:  uvicorn app.main:app --port 8000   (trong thư mục backend)
Giao diện (frontend/dist) được phục vụ tại cùng địa chỉ nếu đã build.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import store
from .jobs import ALGORITHMS, JobManager
from .projects import ProjectIn, project_from_csv, requirements_csv, stakeholders_csv, validate

jobs: JobManager | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global jobs
    store.ensure_demo()
    jobs = JobManager(workers=2)
    # lần chạy dở dang của phiên trước: đánh dấu là bị gián đoạn
    for r in store.list_runs():
        if r.get("state") in ("queued", "running"):
            full = store.get_run(r["id"])
            full["state"] = "error"
            full["error"] = "Máy chủ đã dừng khi lần chạy chưa xong"
            store.save_run(full)
    yield
    jobs.shutdown()


app = FastAPI(title="NRP Planner", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def _404(what: str):
    raise HTTPException(404, f"Không tìm thấy {what}")


# ----------------------------------------------------------------------------- dự án


@app.get("/api/projects")
def list_projects():
    return store.list_projects()


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    try:
        return store.get_project(pid)
    except KeyError:
        _404("dự án")


@app.post("/api/projects/validate")
def validate_project(p: ProjectIn):
    return {"errors": validate(p)}


@app.post("/api/projects", status_code=201)
def create_project(p: ProjectIn):
    errors = validate(p)
    if errors:
        raise HTTPException(422, {"errors": errors})
    return store.create_project(p)


@app.put("/api/projects/{pid}")
def update_project(pid: str, p: ProjectIn):
    errors = validate(p)
    if errors:
        raise HTTPException(422, {"errors": errors})
    try:
        return store.update_project(pid, p)
    except KeyError:
        _404("dự án")
    except PermissionError as e:
        raise HTTPException(403, str(e))


@app.post("/api/projects/{pid}/duplicate", status_code=201)
def duplicate_project(pid: str):
    try:
        p = store.get_project(pid)
    except KeyError:
        _404("dự án")
    data = p.model_dump(include={"description", "requirements", "stakeholders"})
    return store.create_project(ProjectIn(name=f"{p.name} (bản sao)", **data))


@app.delete("/api/projects/{pid}", status_code=204)
def delete_project(pid: str):
    try:
        store.delete_project(pid)
    except KeyError:
        _404("dự án")
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return Response(status_code=204)


@app.post("/api/projects/import", status_code=201)
async def import_project(name: str = Form(...), requirements: UploadFile = File(...),
                         stakeholders: UploadFile = File(...)):
    def text(b: bytes) -> str:
        for enc in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
            try:
                return b.decode(enc)
            except UnicodeDecodeError:
                continue
        raise HTTPException(422, {"errors": ["Không đọc được tệp: hãy lưu CSV dạng UTF-8"]})
    try:
        p = project_from_csv(name, text(await requirements.read()), text(await stakeholders.read()))
    except ValueError as e:
        raise HTTPException(422, {"errors": [str(e)]})
    errors = validate(p)
    if errors:
        raise HTTPException(422, {"errors": errors})
    return store.create_project(p)


@app.get("/api/projects/{pid}/export/{kind}")
def export_project(pid: str, kind: str):
    try:
        p = store.get_project(pid)
    except KeyError:
        _404("dự án")
    if kind == "requirements.csv":
        body, mt = requirements_csv(p), "text/csv"
    elif kind == "stakeholders.csv":
        body, mt = stakeholders_csv(p), "text/csv"
    elif kind == "project.json":
        body, mt = json.dumps(p.model_dump(), ensure_ascii=False, indent=1), "application/json"
    else:
        _404("định dạng")
    return Response(body, media_type=f"{mt}; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{p.id}-{kind}"'})


@app.get("/api/templates/{kind}")
def template(kind: str):
    if kind == "requirements.csv":
        body = "ma,ten,chi_phi,phu_thuoc\nR01,Đăng nhập,5,\nR02,Giỏ hàng,8,R01\nR03,Thanh toán,8,R02\n"
    elif kind == "stakeholders.csv":
        body = "ma,ten,trong_so,yeu_cau\nS01,Khách mua lẻ,10,R02;R03\nS02,Quản trị,5,R01\n"
    else:
        _404("mẫu")
    return PlainTextResponse("﻿" + body, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="mau-{kind}"'})


# --------------------------------------------------------------------------- lần chạy


class RunIn(BaseModel):
    project_id: str
    algorithm: str
    n_eval: int = Field(default=20_000, ge=1_000, le=500_000)
    seed: int = Field(default=0, ge=0, le=1_000_000)
    time_limit: float = Field(default=120.0, ge=5, le=7200)


@app.get("/api/algorithms")
def algorithms():
    return [{"name": k, "description": v} for k, v in ALGORITHMS.items()]


@app.post("/api/runs", status_code=201)
def start_run(r: RunIn):
    if r.algorithm not in ALGORITHMS:
        raise HTTPException(422, {"errors": [f"Thuật toán không hỗ trợ: {r.algorithm}"]})
    try:
        project = store.get_project(r.project_id)
    except KeyError:
        _404("dự án")
    errors = validate(project)
    if errors:
        raise HTTPException(422, {"errors": errors})
    inst = store.project_instance(r.project_id)
    snapshot = {"name": project.name, "requirements": [x.model_dump() for x in project.requirements],
                "stakeholders": [x.model_dump() for x in project.stakeholders]}

    def on_done(run: dict) -> None:
        run["project"] = snapshot
        store.save_run(run)

    run = jobs.submit(project, inst, r.algorithm, r.n_eval, r.seed, r.time_limit, on_done)
    store.save_run({**run, "project": snapshot})
    return run


@app.get("/api/runs")
def list_runs(project_id: str | None = None):
    out = store.list_runs(project_id)
    for r in out:
        if r.get("state") in ("queued", "running"):
            live = jobs.get(r["id"])
            if live:
                r.update({k: v for k, v in live.items() if k in ("state", "done", "total")})
    return out


@app.get("/api/runs/{rid}")
def get_run(rid: str):
    try:
        run = store.get_run(rid)
    except KeyError:
        _404("lần chạy")
    run = {k: v for k, v in run.items() if k not in ("solutions", "satisfied", "project")}
    if run.get("state") in ("queued", "running"):
        live = jobs.get(rid)
        run["live"] = live
        if live and live.get("state") in ("queued", "running"):
            run["state"] = live["state"]
    return run


@app.get("/api/runs/{rid}/events")
async def run_events(rid: str):
    """Server-Sent Events: tiến độ lần chạy cho tới khi xong/lỗi/hủy."""
    try:
        store.get_run(rid)
    except KeyError:
        _404("lần chạy")

    async def gen():
        last = None
        while True:
            s = jobs.get(rid) or {"state": store.get_run(rid).get("state", "error")}
            payload = json.dumps(s, ensure_ascii=False)
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            if s.get("state") in ("done", "error", "cancelled"):
                break
            await asyncio.sleep(0.4)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/runs/{rid}/cancel")
def cancel_run(rid: str):
    if not jobs.cancel(rid):
        raise HTTPException(409, "Lần chạy không còn đang chạy")
    return {"ok": True}


@app.delete("/api/runs/{rid}", status_code=204)
def delete_run(rid: str):
    try:
        store.delete_run(rid)
    except KeyError:
        _404("lần chạy")
    return Response(status_code=204)


def _plan(run: dict, k: int) -> dict:
    pts = run.get("points") or []
    if not 0 <= k < len(pts):
        _404("phương án")
    proj = run["project"]
    reqs, sts = proj["requirements"], proj["stakeholders"]
    x = store.unpack(run["solutions"][k], len(reqs))
    pos = {r["key"]: j for j, r in enumerate(reqs)}
    sat = set(run["satisfied"][k])
    total_w = sum(s["weight"] for s in sts)
    total_c = sum(r["cost"] for r in reqs)
    return {
        "index": k, "cost": pts[k][0], "profit": pts[k][1],
        "cost_share": pts[k][0] / total_c if total_c else 0, "profit_share": pts[k][1] / total_w if total_w else 0,
        "requirements": [r for r, on in zip(reqs, x) if on],
        "satisfied": [s | {"index": i} for i, s in enumerate(sts) if i in sat],
        "unsatisfied": [s | {"index": i, "missing": [q for q in s["requests"] if not x[pos[q]]]}
                        for i, s in enumerate(sts) if i not in sat],
    }


@app.get("/api/runs/{rid}/front")
def run_front(rid: str):
    try:
        run = store.get_run(rid)
    except KeyError:
        _404("lần chạy")
    return {"points": run.get("points", []), "algorithm": run["algorithm"],
            "total_cost": run.get("total_cost"), "total_weight": run.get("total_weight")}


@app.get("/api/runs/{rid}/plans/{k}")
def run_plan(rid: str, k: int):
    try:
        run = store.get_run(rid)
    except KeyError:
        _404("lần chạy")
    if run.get("state") != "done":
        raise HTTPException(409, "Lần chạy chưa hoàn tất")
    return _plan(run, k)


@app.get("/api/runs/{rid}/plans/{k}/csv")
def run_plan_csv(rid: str, k: int):
    try:
        run = store.get_run(rid)
    except KeyError:
        _404("lần chạy")
    plan = _plan(run, k)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Kế hoạch phát hành", run["project"]["name"]])
    w.writerow(["Thuật toán", run["algorithm"], "Chi phí", plan["cost"], "Lợi ích", plan["profit"]])
    w.writerow([])
    w.writerow(["ma", "ten", "chi_phi", "phu_thuoc"])
    for r in plan["requirements"]:
        w.writerow([r["key"], r["title"], r["cost"], ";".join(r["depends_on"])])
    w.writerow([])
    w.writerow(["Bên liên quan được đáp ứng", "trong_so"])
    for s in plan["satisfied"]:
        w.writerow([s["name"] or s["key"], s["weight"]])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="ke-hoach-{rid}-{k}.csv"'})


# ------------------------------------------------------------------------- giao diện

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
