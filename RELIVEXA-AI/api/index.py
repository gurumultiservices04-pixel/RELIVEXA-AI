import os, time, hmac, json, base64, hashlib, secrets
from fastapi import FastAPI, HTTPException, Depends, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, Text, ForeignKey, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.pool import NullPool

URL = os.getenv("DATABASE_URL", "")
SECRET = os.getenv("SECRET_KEY", "")
if os.getenv("VERCEL") and (not URL or len(SECRET) < 32):
    raise RuntimeError("Set DATABASE_URL and a SECRET_KEY of 32+ characters")
SECRET = SECRET or secrets.token_hex(32)
URL = (URL or "sqlite:///local.db").replace("postgres://", "postgresql://").replace("postgresql://", "postgresql+psycopg://")
engine = create_engine(URL, poolclass=NullPool)

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = "rx_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    pw: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(10), default="user")
class Project(Base):
    __tablename__ = "rx_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("rx_users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    data: Mapped[str] = mapped_column(Text)
Base.metadata.create_all(engine)
app = FastAPI(title="RELIVEXA AI")

@app.middleware("http")
async def restore_path(request, call_next):   # Vercel rewrites can replace the path with /api/index
    p = request.query_params.get("__path")
    if p is not None:
        request.scope["path"] = "/api/" + p
    return await call_next(request)

def db():
    with Session(engine) as s: yield s

def hashpw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(p.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
def sign(msg): return hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).hexdigest()
def token(u):
    body = base64.urlsafe_b64encode(f"{u.id}:{int(time.time())+86400}".encode()).decode()
    return {"token": body + "." + sign(body), "email": u.email, "role": u.role}
def me(authorization: str = Header(""), s: Session = Depends(db)):
    try:
        body, sig = authorization.removeprefix("Bearer ").split(".")
        assert hmac.compare_digest(sig.encode(), sign(body).encode())
        uid, exp = map(int, base64.urlsafe_b64decode(body).decode().split(":"))
        assert exp > time.time()
        u = s.get(User, uid); assert u
        return u
    except Exception:
        raise HTTPException(401, "Please sign in")

class Creds(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=10, max_length=128)
def owner_email(): return os.getenv("OWNER_EMAIL", "").strip().lower()
def add_user(s, email, password, role):
    if s.scalar(select(User).where(User.email == email)): raise HTTPException(409, "Account already exists")
    u = User(email=email, pw=hashpw(password), role=role); s.add(u); s.commit(); return u

@app.post("/api/auth/register")
def register(c: Creds, s: Session = Depends(db)):
    if c.email.lower() == owner_email(): raise HTTPException(403, "Use owner setup for this email")
    return token(add_user(s, c.email.lower(), c.password, "user"))
@app.post("/api/auth/bootstrap")
def bootstrap(c: Creds, x_bootstrap_secret: str = Header(""), s: Session = Depends(db)):
    want = os.getenv("OWNER_BOOTSTRAP_SECRET", "")
    if len(want) < 16 or not hmac.compare_digest(want.encode(), x_bootstrap_secret.encode()) or c.email.lower() != owner_email():
        raise HTTPException(403, "Owner setup refused")
    if s.scalar(select(User).where(User.role == "owner")): raise HTTPException(409, "Owner already exists")
    return token(add_user(s, c.email.lower(), c.password, "owner"))
@app.post("/api/auth/login")
def login(c: Creds, s: Session = Depends(db)):
    u = s.scalar(select(User).where(User.email == c.email.lower()))
    if not u or not hmac.compare_digest(u.pw, hashpw(c.password, u.pw.split("$")[0])):
        raise HTTPException(401, "Wrong email or password")
    return token(u)
@app.get("/api/auth/me")
def whoami(u: User = Depends(me)): return {"email": u.email, "role": u.role}
@app.get("/api/admin/overview")
def overview(u: User = Depends(me), s: Session = Depends(db)):
    if u.role != "owner": raise HTTPException(403, "Owner only")
    return {"users": len(s.scalars(select(User.id)).all()), "projects": len(s.scalars(select(Project.id)).all())}

@app.get("/api/admin/users")
def users(u: User = Depends(me), s: Session = Depends(db)):
    if u.role != "owner": raise HTTPException(403, "Owner only")
    owned = s.scalars(select(Project.user_id)).all()
    return [{"email": x.email, "role": x.role, "projects": owned.count(x.id)} for x in s.scalars(select(User).order_by(User.id))]

@app.get("/api/ai/ticket")
def ticket(u: User = Depends(me)):
    if u.role != "owner": raise HTTPException(403, "AI generation is owner-only until payments are added")
    url, key = os.getenv("WORKER_URL", "").rstrip("/"), os.getenv("WORKER_SECRET", "")
    if not url or len(key) < 32: raise HTTPException(503, "AI worker is not connected yet (set WORKER_URL and WORKER_SECRET)")
    exp = str(int(time.time()) + 1800)
    return {"url": url, "token": exp + "." + hmac.new(key.encode(), exp.encode(), hashlib.sha256).hexdigest()}

class Door(BaseModel):   # all millimetres
    kind: str = Field("door", pattern="^(door|table|shelf|chair|bed|cabinet)$")
    front_depth: float = Field(600, ge=150, le=2200)
    width: float = Field(900, ge=300, le=1500)
    height: float = Field(2100, ge=600, le=3000)
    thickness: float = Field(35, ge=18, le=80)
    border: float = Field(110, ge=40, le=300)
    panels: int = Field(3, ge=1, le=6)
    depth: float = Field(8, ge=1, le=30)

def layout(d: Door):
    W, H, B, T, D = d.width, d.height, d.border, d.thickness, d.front_depth
    if d.kind == "table":
        if 2 * B >= min(W, D): raise HTTPException(422, "Legs are too large for this table")
        legs = [(x, 0, z, B, H - T, B) for x in (0, W - B) for z in (0, D - B)]
        return [(0, H - T, 0, W, T, D)] + legs, []
    if d.kind in ("chair", "bed"):
        if 2 * B >= min(W, D) or T > B: raise HTTPException(422, "Check leg size against width, depth and thickness")
        if d.kind == "bed" and H < 700: raise HTTPException(422, "Bed headboard height must be 700 mm or more")
        sy = 350 if d.kind == "bed" else min(450, H * 0.55)
        front = sy - T if d.kind == "chair" else 450
        boxes = [(x, 0, 0, B, H, B) for x in (0, W - B)] + [(x, 0, D - B, B, front, B) for x in (0, W - B)]
        deck = D - B if d.kind == "chair" else D - 2 * B
        rest = 150 if d.kind == "chair" else 300
        return boxes + [(0, sy - T, B, W, T, deck), (B, H - rest - 20, 0, W - 2 * B, rest, T)], []
    if d.kind == "cabinet":
        gap = (H - T) / d.panels
        if gap - T < 100: raise HTTPException(422, "Too many shelf spaces for this height")
        boxes = [(0, 0, 0, T, H, D), (W - T, 0, 0, T, H, D), (T, 0, 0, W - 2 * T, H, T)]
        boxes += [(T, i * gap, T, W - 2 * T, T, D - T) for i in range(d.panels + 1)]
        return boxes + [(x, 0, D, W / 2 - 1, H, T) for x in (0, W / 2 + 1)], []
    if d.kind == "shelf":
        gap = (H - T) / d.panels
        if gap - T < 100: raise HTTPException(422, "Too many shelf spaces for this height")
        sides = [(0, 0, 0, T, H, D), (W - T, 0, 0, T, H, D)]
        return sides + [(T, i * gap, 0, W - 2 * T, T, D) for i in range(d.panels + 1)], []
    ph = (d.height - d.border * (d.panels + 1)) / d.panels
    if d.width <= 2 * d.border + 50 or ph < 50: raise HTTPException(422, "Border or panel count too large for this door")
    if d.depth > d.thickness - 6: raise HTTPException(422, "Leave at least 6 mm under the carving")
    W, H, B, T = d.width, d.height, d.border, d.thickness
    boxes = [(0, 0, 0, B, H, T), (W - B, 0, 0, B, H, T)]  # x,y,z,dx,dy,dz
    boxes += [(B, i * (ph + B), 0, W - 2 * B, B, T) for i in range(d.panels + 1)]
    pockets = [(B, B + i * (ph + B), W - 2 * B, ph) for i in range(d.panels)]
    boxes += [(x, y, 0, w, h, T - d.depth) for x, y, w, h in pockets]
    return boxes, pockets

class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    door: Door = Door()
def own(pid: int, u: User = Depends(me), s: Session = Depends(db)):
    p = s.scalar(select(Project).where(Project.id == pid, Project.user_id == u.id))
    if not p: raise HTTPException(404, "Project not found")
    return p, s
def out(p): return {"id": p.id, "name": p.name, "door": json.loads(p.data)}

@app.get("/api/projects")
def projects(u: User = Depends(me), s: Session = Depends(db)):
    return [out(p) for p in s.scalars(select(Project).where(Project.user_id == u.id).order_by(Project.id.desc()))]
@app.post("/api/projects")
def create(b: ProjectIn, u: User = Depends(me), s: Session = Depends(db)):
    layout(b.door)
    p = Project(user_id=u.id, name=b.name, data=b.door.model_dump_json()); s.add(p); s.commit(); return out(p)
@app.put("/api/projects/{pid}")
def update(b: ProjectIn, o=Depends(own)):
    p, s = o; layout(b.door); p.name, p.data = b.name, b.door.model_dump_json(); s.commit(); return out(p)
@app.delete("/api/projects/{pid}")
def delete(o=Depends(own)):
    p, s = o; s.delete(p); s.commit(); return {"ok": True}
@app.post("/api/doors/preview")
def preview(d: Door): return {"boxes": layout(d)[0]}

def stl(d):
    faces = [(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
    r = ["solid door"]
    boxes = layout(d)[0]
    if d.kind != "door":   # stand furniture upright in Z-up CAD software
        boxes = [(x, d.front_depth - z - c, y, a, c, b) for x, y, z, a, b, c in boxes]
    for x, y, z, a, b, c in boxes:
        v = [(x+i*a, y+j*b, z+k*c) for k in (0,1) for i,j in ((0,0),(1,0),(1,1),(0,1))]
        for f in faces:
            r.append("facet normal 0 0 0\nouter loop\n" + "".join("vertex %.3f %.3f %.3f\n" % v[i] for i in f) + "endloop\nendfacet")
    return "\n".join(r + ["endsolid door"])

def dxf(d):
    rects = [(0, 0, d.width, d.height)] + layout(d)[1]
    r = ["0", "SECTION", "2", "ENTITIES"]
    for x, y, w, h in rects:
        pts = [(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)]
        for a, b in zip(pts, pts[1:]):
            r += ["0","LINE","8","CUT","10",f"{a[0]:.3f}","20",f"{a[1]:.3f}","11",f"{b[0]:.3f}","21",f"{b[1]:.3f}"]
    return "\n".join(r + ["0", "ENDSEC", "0", "EOF"])

def parts(d):
    rows = ["part,length_mm,width_mm,thickness_mm"]
    for i, box in enumerate(layout(d)[0], 1):
        t, w, l = sorted(box[3:])
        rows.append(f"{i},{l:.1f},{w:.1f},{t:.1f}")
    return "\n".join(rows) + "\n"

def mesh(d):   # read triangles back from the STL text
    v = [l.split()[1:] for l in stl(d).splitlines() if l.startswith("vertex")]
    return v, [(i, i + 1, i + 2) for i in range(0, len(v), 3)]
def obj(d):
    v, f = mesh(d)
    return "".join("v %s %s %s\n" % tuple(x) for x in v) + "".join("f %d %d %d\n" % (a+1, b+1, c+1) for a, b, c in f)
def ply(d):
    v, f = mesh(d)
    head = f"ply\nformat ascii 1.0\nelement vertex {len(v)}\nproperty float x\nproperty float y\nproperty float z\nelement face {len(f)}\nproperty list uchar int vertex_indices\nend_header\n"
    return head + "".join(" ".join(x) + "\n" for x in v) + "".join("3 %d %d %d\n" % t for t in f)
def svg(d):
    r = "".join(f'<rect x="{x}" y="{d.height-y-h}" width="{w}" height="{h}"/>' for x, y, w, h in [(0, 0, d.width, d.height)] + layout(d)[1])
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{d.width}mm" height="{d.height}mm" viewBox="0 0 {d.width} {d.height}" fill="none" stroke="black">{r}</svg>'

class CNC(BaseModel):
    controller: str = Field(pattern="^(grbl|mach3|linuxcnc)$")
    tool: float = Field(gt=0, le=25)
    stepover: float = Field(0.4, gt=0, le=0.8)
    passdepth: float = Field(3, gt=0, le=10)
    feed: float = Field(gt=0, le=10000)
    plunge: float = Field(gt=0, le=3000)
    rpm: int = Field(ge=1000, le=30000)
    safe: float = Field(10, ge=3, le=100)
    travel_x: float = Field(gt=0)
    travel_y: float = Field(gt=0)

def steps(a, b, s):
    v = []
    while a < b - 1e-6: v.append(a); a += s
    return v + [b]

def gcode(d, c):
    if d.kind != "door": raise HTTPException(422, "G-code is for doors only")
    pockets = layout(d)[1]
    if d.width > c.travel_x or d.height > c.travel_y: raise HTTPException(422, "Door is larger than machine travel")
    if any(c.tool >= min(w, h) for _, _, w, h in pockets): raise HTTPException(422, "Tool too wide for a panel")
    g = ["(RELIVEXA pocket roughing - SIMULATE AND AIR-CUT FIRST)", "(Zero: lower-left corner, top of stock. Square tool corners stay rounded)",
         "G21 G90 G17" + ("" if c.controller == "grbl" else " G40 G49 G80")]
    if c.controller != "grbl": g.append("T1 M6")
    g += [f"G0 Z{c.safe:.3f}", f"M3 S{c.rpm}", "G4 P" + ("3000" if c.controller == "mach3" else "3")]
    r, so = c.tool / 2, c.tool * c.stepover
    for x, y, w, h in pockets:
        x0, x1, y0, y1 = x + r, x + w - r, y + r, y + h - r
        for z in steps(min(c.passdepth, d.depth), d.depth, c.passdepth):
            g += [f"G0 X{x0:.3f} Y{y0:.3f}", f"G1 Z{-z:.3f} F{c.plunge:.0f}"]
            for i, yy in enumerate(steps(y0, y1, so)):
                g += [f"G1 Y{yy:.3f} F{c.feed:.0f}", f"G1 X{(x1 if i % 2 == 0 else x0):.3f}"]
            g += [f"G1 X{x0:.3f} Y{y0:.3f}", f"G1 X{x1:.3f}", f"G1 Y{y1:.3f}", f"G1 X{x0:.3f}", f"G1 Y{y0:.3f}", f"G0 Z{c.safe:.3f}"]
    g += ["M5", "M2" if c.controller == "linuxcnc" else "M30"]
    return "\n".join(g) + "\n"

def file(text, name):
    return Response(text, media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{name}"'})
@app.get("/api/doors/{pid}/export/{fmt}")
def export(fmt: str, o=Depends(own)):
    if fmt not in ("stl", "obj", "ply", "dxf", "svg", "csv"): raise HTTPException(404, "Unknown format")
    p = o[0]; d = Door.model_validate_json(p.data)
    if fmt in ("dxf", "svg") and d.kind != "door": raise HTTPException(422, "DXF and SVG are for doors only")
    return file({"stl": stl, "obj": obj, "ply": ply, "dxf": dxf, "svg": svg, "csv": parts}[fmt](d), f"{d.kind}-{p.id}.{fmt}")
@app.post("/api/cnc/{pid}")
def cnc(c: CNC, o=Depends(own)):
    p = o[0]
    return file(gcode(Door.model_validate_json(p.data), c), f"door-{p.id}-{c.controller}.{'ngc' if c.controller == 'linuxcnc' else 'nc'}")
