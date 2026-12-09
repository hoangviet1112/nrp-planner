"""Lưu trữ đơn giản bằng tệp JSON (công cụ một người dùng, chạy cục bộ).

webdata/
  projects/<id>.json      dự án của người dùng
  runs/<id>.json          kết quả lần chạy (lời giải nén dạng bit, base64)
Bộ dữ liệu chuẩn (data/classic, data/realistic) được nạp chỉ đọc với id "bench-<tên>".
"""
from __future__ import annotations

import base64
import json
import os
import threading
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np

from nrpcore.instance import NRPInstance

from .projects import Project, ProjectIn, from_instance, to_instance

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
WEBDATA = Path(os.environ.get("NRP_WEBDATA", ROOT / "webdata"))
_lock = threading.Lock()


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _dir(name: str) -> Path:
    d = WEBDATA / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------------- dự án


def benchmark_files() -> dict[str, Path]:
    out = {}
    for sub in ("classic", "realistic"):
        for f in sorted((DATA / sub).glob("*.txt")):
            out[f"bench-{f.stem}"] = f
    return out


@lru_cache(maxsize=32)
def _benchmark_project(pid: str) -> Project:
    f = benchmark_files()[pid]
    inst = NRPInstance.load(f)
    p = from_instance(inst)
    kind = "kinh điển (Xuan và cộng sự)" if f.parent.name == "classic" else "thực tế (khai thác từ kho lỗi)"
    return Project(id=pid, source="benchmark", name=inst.name,
                   description=f"Bộ dữ liệu chuẩn {kind}: {inst.n} yêu cầu, {inst.m} khách hàng. Chỉ đọc.",
                   requirements=p.requirements, stakeholders=p.stakeholders)


def ensure_demo() -> None:
    """Lần đầu chạy: tạo dự án minh họa có thể chỉnh sửa từ data/demo/demo-shop.json."""
    d = _dir("projects")
    flag = WEBDATA / ".demo_created"
    if flag.exists():
        return
    inst = NRPInstance.load(DATA / "demo" / "demo-shop.json")
    p = from_instance(inst)
    p.name = "Web bán hàng (minh họa)"
    p.description = ("Backlog hư cấu của một ứng dụng web bán hàng: 25 yêu cầu (chi phí = story point), "
                     "12 nhóm người dùng (trọng số 1–10).")
    create_project(p, pid="demo-shop")
    flag.write_text(now(), encoding="utf-8")
    assert d.exists()


def list_projects() -> list[dict]:
    out = []
    for f in sorted(_dir("projects").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = json.loads(f.read_text(encoding="utf-8"))
        out.append(_summary(d))
    for pid, f in benchmark_files().items():
        out.append({"id": pid, "name": f.stem, "source": "benchmark",
                    "group": "classic" if f.parent.name == "classic" else "realistic",
                    "description": "", "requirements": None, "stakeholders": None, "updated": ""})
    return out


def _summary(d: dict) -> dict:
    return {"id": d["id"], "name": d["name"], "source": d.get("source", "user"), "group": "user",
            "description": d.get("description", ""), "requirements": len(d["requirements"]),
            "stakeholders": len(d["stakeholders"]), "updated": d.get("updated", "")}


def get_project(pid: str) -> Project:
    if pid.startswith("bench-"):
        if pid not in benchmark_files():
            raise KeyError(pid)
        return _benchmark_project(pid)
    f = _dir("projects") / f"{pid}.json"
    if not f.exists():
        raise KeyError(pid)
    return Project(**json.loads(f.read_text(encoding="utf-8")))


def create_project(p: ProjectIn, pid: str | None = None) -> Project:
    pid = pid or uuid.uuid4().hex[:10]
    proj = Project(id=pid, created=now(), updated=now(), **p.model_dump())
    with _lock:
        _write(_dir("projects") / f"{pid}.json", proj.model_dump())
    return proj


def update_project(pid: str, p: ProjectIn) -> Project:
    old = get_project(pid)
    if old.source != "user":
        raise PermissionError("Bộ dữ liệu chuẩn là chỉ đọc; hãy nhân bản để chỉnh sửa.")
    proj = Project(id=pid, created=old.created, updated=now(), **p.model_dump())
    with _lock:
        _write(_dir("projects") / f"{pid}.json", proj.model_dump())
    return proj


def delete_project(pid: str) -> None:
    if pid.startswith("bench-"):
        raise PermissionError("Không thể xóa bộ dữ liệu chuẩn.")
    f = _dir("projects") / f"{pid}.json"
    if not f.exists():
        raise KeyError(pid)
    f.unlink()
    for r in list_runs(pid):
        (_dir("runs") / f"{r['id']}.json").unlink(missing_ok=True)


def project_instance(pid: str) -> NRPInstance:
    return to_instance(get_project(pid), name=pid)


# ------------------------------------------------------------------------ lần chạy


def pack(X: np.ndarray) -> list[str]:
    return [base64.b64encode(np.packbits(x.astype(np.uint8)).tobytes()).decode() for x in X]


def unpack(s: str, n: int) -> np.ndarray:
    return np.unpackbits(np.frombuffer(base64.b64decode(s), dtype=np.uint8))[:n].astype(bool)


def save_run(run: dict) -> None:
    with _lock:
        _write(_dir("runs") / f"{run['id']}.json", run)


def get_run(rid: str) -> dict:
    f = _dir("runs") / f"{rid}.json"
    if not f.exists():
        raise KeyError(rid)
    return json.loads(f.read_text(encoding="utf-8"))


def list_runs(pid: str | None = None) -> list[dict]:
    out = []
    for f in _dir("runs").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if pid is None or d["project_id"] == pid:
            out.append({k: v for k, v in d.items() if k not in ("solutions", "points", "trace", "satisfied", "project")}
                       | {"n_points": len(d.get("points", []))})
    return sorted(out, key=lambda r: r["created"], reverse=True)


def delete_run(rid: str) -> None:
    f = _dir("runs") / f"{rid}.json"
    if not f.exists():
        raise KeyError(rid)
    f.unlink()
