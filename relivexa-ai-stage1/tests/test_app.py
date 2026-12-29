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
