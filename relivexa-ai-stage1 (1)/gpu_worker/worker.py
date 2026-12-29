"""Image-to-3D worker (Hunyuan3D-2, shape only). Run on an NVIDIA GPU machine, not on Vercel."""
import os, io, time, hmac, hashlib, uuid, threading
from fastapi import FastAPI, UploadFile, Form, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from hy3dgen.rembg import BackgroundRemover
from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

SECRET = os.environ["WORKER_SECRET"]
assert len(SECRET) >= 32, "WORKER_SECRET must be 32+ characters"
pipeline = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("tencent/Hunyuan3D-2")
rembg = BackgroundRemover()
jobs, lock = {}, threading.Lock()
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=[os.environ["APP_ORIGIN"]], allow_methods=["*"], allow_headers=["*"])

def check(authorization):
    try:
        exp, sig = authorization.removeprefix("Bearer ").split(".")
        good = hmac.new(SECRET.encode(), exp.encode(), hashlib.sha256).hexdigest()
        assert hmac.compare_digest(sig.encode(), good.encode()) and int(exp) > time.time()
    except Exception:
        raise HTTPException(401, "Ticket expired or invalid")

def run(jid, image, size):
    with lock:   # one job on the GPU at a time
        try:
            mesh = pipeline(image=rembg(image))[0]
            mesh.apply_scale(size / max(mesh.extents))   # longest side in mm
            jobs[jid] = {"status": "done", "stl": mesh.export(file_type="stl")}
        except Exception as e:
            print(e)
            jobs[jid] = {"status": "failed"}

@app.post("/jobs")
def start(image: UploadFile, size: float = Form(300), authorization: str = Header("")):
    check(authorization)
    data = image.file.read(10_000_001)
    if len(data) > 10_000_000 or not 10 <= size <= 3000: raise HTTPException(422, "Use an image under 10 MB and a size of 10-3000 mm")
    try:
        img = Image.open(io.BytesIO(data)); assert img.format in ("PNG", "JPEG", "WEBP") and img.width * img.height <= 25_000_000
        img = img.convert("RGB")
    except Exception:
        raise HTTPException(422, "Upload a JPG, PNG or WebP image")
    if sum(j["status"] == "working" for j in jobs.values()) >= 3: raise HTTPException(429, "Worker is busy")
    jid = uuid.uuid4().hex; jobs[jid] = {"status": "working"}
    threading.Thread(target=run, args=(jid, img, size), daemon=True).start()
    return {"id": jid}

@app.get("/jobs/{jid}")
def status(jid: str, authorization: str = Header("")):
    check(authorization)
    if jid not in jobs: raise HTTPException(404, "Unknown job")
    return {"status": jobs[jid]["status"]}

@app.get("/jobs/{jid}/stl")
def result(jid: str, authorization: str = Header("")):
    check(authorization)
    if "stl" not in jobs.get(jid, {}): raise HTTPException(404, "Not ready")
    return Response(jobs[jid]["stl"], media_type="application/octet-stream")
