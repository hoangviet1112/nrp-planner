"""Kiểm thử API end-to-end (dùng thư mục dữ liệu tạm)."""
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app

SMALL = {
    "name": "Dự án thử",
    "requirements": [
        {"key": "A", "title": "Đăng nhập", "cost": 3, "depends_on": []},
        {"key": "B", "title": "Giỏ hàng", "cost": 5, "depends_on": ["A"]},
        {"key": "C", "title": "Thanh toán", "cost": 4, "depends_on": ["B"]},
        {"key": "D", "title": "Báo cáo", "cost": 2, "depends_on": []},
    ],
    "stakeholders": [
        {"key": "S1", "name": "Khách", "weight": 10, "requests": ["C"]},
        {"key": "S2", "name": "Quản lý", "weight": 4, "requests": ["D"]},
        {"key": "S3", "name": "Nhân viên", "weight": 3, "requests": ["A", "D"]},
    ],
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def wait(client, rid, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        r = client.get(f"/api/runs/{rid}").json()
        if r["state"] in ("done", "error", "cancelled"):
            return r
        time.sleep(0.3)
    raise TimeoutError


def test_demo_and_benchmarks_listed(client):
    ps = client.get("/api/projects").json()
    ids = {p["id"] for p in ps}
    assert "demo-shop" in ids and "bench-nrp1" in ids and "bench-nrp-m4" in ids
    demo = client.get("/api/projects/demo-shop").json()
    assert len(demo["requirements"]) == 25 and demo["requirements"][0]["key"] == "R01"


def test_validation_errors(client):
    bad = {**SMALL, "requirements": SMALL["requirements"] + [{"key": "A", "cost": 1}]}
    assert client.post("/api/projects", json=bad).status_code == 422
    cyc = {**SMALL, "requirements": [{"key": "A", "cost": 1, "depends_on": ["B"]},
                                     {"key": "B", "cost": 1, "depends_on": ["A"]}],
           "stakeholders": [{"key": "S", "weight": 1, "requests": ["A"]}]}
    errs = client.post("/api/projects/validate", json=cyc).json()["errors"]
    assert any("vòng tròn" in e for e in errs)
    assert client.put("/api/projects/bench-nrp1", json=SMALL).status_code == 403


def test_crud_and_csv_roundtrip(client):
    p = client.post("/api/projects", json=SMALL).json()
    rq = client.get(f"/api/projects/{p['id']}/export/requirements.csv").content
    st = client.get(f"/api/projects/{p['id']}/export/stakeholders.csv").content
    imp = client.post("/api/projects/import", data={"name": "Nhập CSV"},
                      files={"requirements": ("r.csv", rq), "stakeholders": ("s.csv", st)})
    assert imp.status_code == 201, imp.text
    q = imp.json()
    assert [r["key"] for r in q["requirements"]] == ["A", "B", "C", "D"]
    assert q["requirements"][2]["depends_on"] == ["B"]
    assert client.delete(f"/api/projects/{q['id']}").status_code == 204


@pytest.mark.parametrize("algo", ["NSGA-II-NRP", "Greedy-S", "ILP"])
def test_run_and_plan(client, algo):
    p = client.post("/api/projects", json=SMALL).json()
    run = client.post("/api/runs", json={"project_id": p["id"], "algorithm": algo, "n_eval": 2000}).json()
    res = wait(client, run["id"])
    assert res["state"] == "done", res
    front = client.get(f"/api/runs/{run['id']}/front").json()["points"]
    assert front[0] == [0, 0]
    best = front[-1]
    assert best[1] == 17          # đáp ứng cả 3 bên liên quan
    plan = client.get(f"/api/runs/{run['id']}/plans/{len(front) - 1}").json()
    assert {r["key"] for r in plan["requirements"]} == {"A", "B", "C", "D"}
    assert plan["cost"] == 14 and len(plan["unsatisfied"]) == 0
    k = [i for i, pt in enumerate(front) if pt[0] <= 5][-1]          # ngân sách 5
    plan5 = client.get(f"/api/runs/{run['id']}/plans/{k}").json()
    if algo != "Greedy-S":                                            # heuristic không bảo đảm tối ưu
        assert plan5["profit"] == 7                                   # D + A đáp ứng S2, S3
    csv = client.get(f"/api/runs/{run['id']}/plans/{k}/csv")
    assert csv.status_code == 200 and "Báo cáo" in csv.content.decode("utf-8-sig")


def test_events_stream_ends_with_done(client):
    run = client.post("/api/runs", json={"project_id": "demo-shop", "algorithm": "NSGA-II-NRP",
                                         "n_eval": 3000}).json()
    states = []
    with client.stream("GET", f"/api/runs/{run['id']}/events") as s:
        for line in s.iter_lines():
            if line.startswith("data:"):
                states.append(line)
    assert '"done"' in states[-1]


def test_cancel_running_job(client):
    run = client.post("/api/runs", json={"project_id": "bench-nrp-m1", "algorithm": "NSGA-II",
                                         "n_eval": 500000}).json()
    t = time.time()
    while client.get(f"/api/runs/{run['id']}").json()["state"] != "running" and time.time() - t < 60:
        time.sleep(0.3)
    resp = client.post(f"/api/runs/{run['id']}/cancel")
    assert resp.status_code == 200, resp.text
    assert wait(client, run["id"])["state"] == "cancelled"
