import os, sys, tempfile
os.environ.update(DATABASE_URL="sqlite:///" + tempfile.mktemp(), OWNER_EMAIL="owner@x.com", OWNER_BOOTSTRAP_SECRET="s"*20)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
from fastapi.testclient import TestClient
from index import app
c = TestClient(app)
pw = "password123456"
def auth(path, email, **h):
    return c.post("/api/auth/" + path, json={"email": email, "password": pw}, headers=h)
def H(r): return {"Authorization": "Bearer " + r.json()["token"]}

def test_flow():
    assert auth("register", "owner@x.com").status_code == 403
    assert auth("bootstrap", "owner@x.com", **{"X-Bootstrap-Secret": "bad"}).status_code == 403
    o = auth("bootstrap", "owner@x.com", **{"X-Bootstrap-Secret": "s"*20})
    a, b = H(auth("register", "a@x.com")), H(auth("register", "b@x.com"))
    assert o.json()["role"] == "owner" and auth("login", "a@x.com").status_code == 200
    assert c.get("/api/admin/overview", headers=a).status_code == 403
    assert c.get("/api/admin/overview", headers=H(o)).json()["users"] == 3
    pid = c.post("/api/projects", json={"name": "d"}, headers=a).json()["id"]
    for r in (c.put(f"/api/projects/{pid}", json={"name": "x"}, headers=b), c.delete(f"/api/projects/{pid}", headers=b),
              c.get(f"/api/doors/{pid}/export/stl", headers=b)):
        assert r.status_code == 404
    assert c.get("/api/projects", headers=b).json() == []
    assert c.get("/api/projects").status_code == 401
    assert c.get(f"/api/doors/{pid}/export/stl", headers=a).text.count("endfacet") == 12 * 9
    assert "EOF" in c.get(f"/api/doors/{pid}/export/dxf", headers=a).text
    job = dict(tool=6, feed=1200, plunge=300, rpm=18000, travel_x=1300, travel_y=2500)
    for k in ("grbl", "mach3", "linuxcnc"):
        g = c.post(f"/api/cnc/{pid}", json={**job, "controller": k}, headers=a).text
        assert "Z-8.000" in g and "Z-9" not in g
    assert c.post(f"/api/cnc/{pid}", json={**job, "controller": "grbl", "travel_x": 500}, headers=a).status_code == 422

def test_vercel_rewrite():
    r = c.post("/api/index?__path=doors/preview", json={})
    assert r.status_code == 200 and r.json()["boxes"]

def test_furniture_and_users():
    a = H(auth("register", "f@x.com"))
    for kind, n in (("table", 5), ("shelf", 6)):
        d = dict(kind=kind, width=800, height=1800, thickness=18, border=60, panels=3)
        pid = c.post("/api/projects", json={"name": kind, "door": d}, headers=a).json()["id"]
        assert c.get(f"/api/doors/{pid}/export/stl", headers=a).text.count("endfacet") == 12 * (n if kind == "table" else 6)
        assert len(c.get(f"/api/doors/{pid}/export/csv", headers=a).text.splitlines()) == (n if kind == "table" else 6) + 1
        assert c.get(f"/api/doors/{pid}/export/dxf", headers=a).status_code == 422
    assert c.get("/api/admin/users", headers=a).status_code == 403

def test_more_kinds_and_formats():
    a = H(auth("register", "g@x.com"))
    for kind, extra in (("chair", dict(width=450, height=900, thickness=25, border=45, front_depth=450)),
                        ("bed", dict(width=1500, height=900, thickness=25, border=80, front_depth=2000)),
                        ("cabinet", dict(width=900, height=1200, thickness=18, panels=3, front_depth=450)),
                        ("door", {})):
        pid = c.post("/api/projects", json={"name": kind, "door": {"kind": kind, **extra}}, headers=a).json()["id"]
        for fmt in ("stl", "obj", "ply", "csv") + (("svg",) if kind == "door" else ()):
            assert c.get(f"/api/doors/{pid}/export/{fmt}", headers=a).status_code == 200

def test_ai_ticket():
    a = H(auth("register", "h@x.com"))
    assert c.get("/api/ai/ticket", headers=a).status_code == 403
    o = H(auth("login", "owner@x.com"))
    assert c.get("/api/ai/ticket", headers=o).status_code == 503
    os.environ.update(WORKER_URL="https://w.example", WORKER_SECRET="k"*40)
    assert "." in c.get("/api/ai/ticket", headers=o).json()["token"]
