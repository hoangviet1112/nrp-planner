"""Dự án (backlog) của người dùng: kiểm tra hợp lệ, chuyển đổi sang NRPInstance, nhập/xuất CSV.

Một dự án gồm:
- requirements: [{key, title, cost, depends_on: [key, ...]}]   (depends_on = yêu cầu tiên quyết)
- stakeholders: [{key, name, weight, requests: [key, ...]}]
"""
from __future__ import annotations

import csv
import io
import re

from pydantic import BaseModel, Field

from nrpcore.instance import NRPInstance


class Requirement(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    title: str = Field(default="", max_length=300)
    cost: int = Field(ge=1, le=10_000_000)
    depends_on: list[str] = Field(default_factory=list)


class Stakeholder(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(default="", max_length=300)
    weight: int = Field(ge=1, le=10_000_000)
    requests: list[str] = Field(default_factory=list)


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    requirements: list[Requirement] = Field(default_factory=list)
    stakeholders: list[Stakeholder] = Field(default_factory=list)


class Project(ProjectIn):
    id: str
    source: str = "user"          # "user" | "benchmark"
    created: str = ""
    updated: str = ""


def validate(p: ProjectIn) -> list[str]:
    """Trả về danh sách lỗi (rỗng nếu hợp lệ)."""
    errors: list[str] = []
    keys = [r.key for r in p.requirements]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        errors.append(f"Mã yêu cầu bị trùng: {', '.join(dup[:10])}")
    skeys = [s.key for s in p.stakeholders]
    sdup = sorted({k for k in skeys if skeys.count(k) > 1})
    if sdup:
        errors.append(f"Mã bên liên quan bị trùng: {', '.join(sdup[:10])}")
    known = set(keys)
    for r in p.requirements:
        bad = [d for d in r.depends_on if d not in known]
        if bad:
            errors.append(f"Yêu cầu {r.key} phụ thuộc vào mã không tồn tại: {', '.join(bad)}")
        if r.key in r.depends_on:
            errors.append(f"Yêu cầu {r.key} phụ thuộc vào chính nó")
    for s in p.stakeholders:
        bad = [q for q in s.requests if q not in known]
        if bad:
            errors.append(f"Bên liên quan {s.key} yêu cầu mã không tồn tại: {', '.join(bad)}")
        if not s.requests:
            errors.append(f"Bên liên quan {s.key} chưa có yêu cầu nào")
    if not p.requirements:
        errors.append("Dự án chưa có yêu cầu nào")
    if not p.stakeholders:
        errors.append("Dự án chưa có bên liên quan nào")
    if not errors:
        try:
            to_instance(p)
        except ValueError as e:
            errors.append(str(e))
    return errors


def to_instance(p: ProjectIn, name: str | None = None) -> NRPInstance:
    idx = {r.key: i for i, r in enumerate(p.requirements)}
    deps = [(idx[d], idx[r.key]) for r in p.requirements for d in r.depends_on if d in idx]
    try:
        return NRPInstance(
            name or p.name,
            [r.cost for r in p.requirements],
            [s.weight for s in p.stakeholders],
            [sorted({idx[q] for q in s.requests if q in idx}) for s in p.stakeholders],
            deps,
            [f"{r.key} {r.title}".strip() for r in p.requirements],
            [s.name or s.key for s in p.stakeholders],
        )
    except ValueError as e:
        if "chu trình" in str(e):
            m = re.search(r"yêu cầu (\d+)", str(e))
            key = p.requirements[int(m.group(1))].key if m else "?"
            raise ValueError(f"Phụ thuộc vòng tròn (chu trình) đi qua yêu cầu {key}") from e
        raise


def from_instance(inst: NRPInstance) -> ProjectIn:
    """Chuyển một bộ dữ liệu (chuẩn hoặc minh họa) thành dự án. Nhãn dạng "R01 Tên" được tách thành mã + tên."""
    keys, titles = [], []
    for j in range(inst.n):
        label = (inst.req_labels or [None] * inst.n)[j]
        if label:
            k, _, t = label.partition(" ")
            keys.append(k)
            titles.append(t)
        else:
            keys.append(f"R{j + 1}")
            titles.append("")
    reqs = [Requirement(key=keys[j], title=titles[j], cost=int(inst.costs[j]),
                        depends_on=[keys[a] for a in inst.prereqs[j]]) for j in range(inst.n)]
    names = inst.cust_labels or [f"Khách hàng {i + 1}" for i in range(inst.m)]
    sts = [Stakeholder(key=f"S{i + 1}", name=names[i], weight=int(inst.weights[i]),
                       requests=[keys[j] for j in inst.requests[i]]) for i in range(inst.m)]
    return ProjectIn(name=inst.name, description="", requirements=reqs, stakeholders=sts)


# ------------------------------------------------------------------------------ CSV

REQ_COLS = {"key": ("ma", "mã", "key", "id"), "title": ("ten", "tên", "title", "name"),
            "cost": ("chi_phi", "chi phí", "cost", "story_points"),
            "depends_on": ("phu_thuoc", "phụ thuộc", "depends_on", "dependencies")}
STK_COLS = {"key": ("ma", "mã", "key", "id"), "name": ("ten", "tên", "name"),
            "weight": ("trong_so", "trọng số", "weight", "priority"),
            "requests": ("yeu_cau", "yêu cầu", "requests", "requirements")}


def _read_csv(text: str, cols: dict) -> list[dict]:
    text = text.lstrip("﻿")
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    if not rows:
        return []
    header = {h.strip().lower(): h for h in rows[0].keys() if h}
    mapping = {}
    for field, aliases in cols.items():
        for a in aliases:
            if a in header:
                mapping[field] = header[a]
                break
    missing = [f for f in cols if f not in mapping and f not in ("title", "name", "depends_on")]
    if missing:
        raise ValueError(f"Thiếu cột: {', '.join(missing)} (các cột nhận: "
                         + "; ".join(f"{f}={'/'.join(a)}" for f, a in cols.items()) + ")")
    out = []
    for i, r in enumerate(rows, start=2):
        if not any((v or "").strip() for v in r.values()):
            continue
        out.append({f: (r.get(h) or "").strip() for f, h in mapping.items()} | {"_line": i})
    return out


def _split(v: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;|]", v or "") if x.strip()]


def _int(v: str, what: str, line: int) -> int:
    try:
        return int(float(v.replace(",", ".")))
    except ValueError as e:
        raise ValueError(f"Dòng {line}: {what} '{v}' không phải số") from e


def project_from_csv(name: str, req_csv: str, stk_csv: str) -> ProjectIn:
    reqs = [Requirement(key=r["key"], title=r.get("title", ""), cost=_int(r["cost"], "chi phí", r["_line"]),
                        depends_on=_split(r.get("depends_on", "")))
            for r in _read_csv(req_csv, REQ_COLS)]
    sts = [Stakeholder(key=r["key"], name=r.get("name", ""), weight=_int(r["weight"], "trọng số", r["_line"]),
                       requests=_split(r["requests"]))
           for r in _read_csv(stk_csv, STK_COLS)]
    return ProjectIn(name=name, requirements=reqs, stakeholders=sts)


def requirements_csv(p: ProjectIn) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ma", "ten", "chi_phi", "phu_thuoc"])
    for r in p.requirements:
        w.writerow([r.key, r.title, r.cost, ";".join(r.depends_on)])
    return "﻿" + buf.getvalue()   # BOM để Excel mở đúng tiếng Việt


def stakeholders_csv(p: ProjectIn) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ma", "ten", "trong_so", "yeu_cau"])
    for s in p.stakeholders:
        w.writerow([s.key, s.name, s.weight, ";".join(s.requests)])
    return "﻿" + buf.getvalue()
