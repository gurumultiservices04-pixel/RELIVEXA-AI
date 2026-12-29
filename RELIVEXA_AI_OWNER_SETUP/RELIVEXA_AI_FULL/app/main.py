import os
from dotenv import load_dotenv
load_dotenv()
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
from .database import Base, engine, get_db
from .models import User, Project
from .security import hash_password, verify_password, create_token, current_user
from .services import tripo
import hmac

def hmac_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())

Base.metadata.create_all(bind=engine)
APP_NAME = os.getenv("APP_NAME", "RELIVEXA AI")
STATIC = Path(__file__).parent / "static"

app = FastAPI(title=APP_NAME, version="1.0.0", description="RELIVEXA AI 3D creation workspace")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

class AuthInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    owner_setup_key: str | None = Field(default=None, max_length=256)

def is_owner_email(email: str) -> bool:
    configured = os.getenv("OWNER_EMAIL", "").strip().lower()
    return bool(configured) and email.strip().lower() == configured

def user_out(user: User):
    owner = is_owner_email(user.email)
    return {"id": user.id, "email": user.email, "role": "owner" if owner else "user",
            "access": "unlimited_owner" if owner else "public_account"}

class TextGeneration(BaseModel):
    prompt: str = Field(min_length=4, max_length=1024)

def project_out(p):
    return {"id":p.id,"title":p.title,"mode":p.mode,"prompt":p.prompt,"task_id":p.task_id,
            "status":p.status,"progress":p.progress,"model_url":p.model_url,
            "preview_url":p.preview_url,"error_message":p.error_message,
            "created_at":p.created_at.isoformat() if p.created_at else None}

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/api/health")
def health():
    return {"status":"ok","app":APP_NAME,"ai_provider":"Tripo" if os.getenv("TRIPO_API_KEY") else "not_configured"}

@app.post("/api/auth/register")
def register(body: AuthInput, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists.")
    if is_owner_email(email):
        setup_key = os.getenv("OWNER_SETUP_KEY", "")
        if not setup_key or not body.owner_setup_key or not hmac_compare(body.owner_setup_key, setup_key):
            raise HTTPException(403, "Owner account setup requires the private OWNER_SETUP_KEY configured by the administrator.")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user); db.commit(); db.refresh(user)
    return {"token":create_token(user.id),"user":user_out(user)}

@app.post("/api/auth/login")
def login(body: AuthInput, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password.")
    return {"token":create_token(user.id),"user":user_out(user)}

@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return user_out(user)

@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db), user: User = Depends(current_user)):
    projects = db.query(Project).filter(Project.user_id == user.id).order_by(desc(Project.created_at)).all()
    return [project_out(p) for p in projects]

@app.post("/api/generate/text")
async def generate_text(body: TextGeneration, db: Session = Depends(get_db), user: User = Depends(current_user)):
    task_id = await tripo.create_text_task(body.prompt)
    p = Project(user_id=user.id, title=body.prompt[:70], mode="text", prompt=body.prompt, task_id=task_id, status="queued")
    db.add(p); db.commit(); db.refresh(p)
    return project_out(p)

@app.post("/api/generate/image")
async def generate_image(image: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    task_id = await tripo.create_image_task(image)
    title = Path(image.filename or "Image project").stem[:70]
    p = Project(user_id=user.id, title=title, mode="image", prompt=title, task_id=task_id, status="queued")
    db.add(p); db.commit(); db.refresh(p)
    return project_out(p)

@app.get("/api/projects/{project_id}/refresh")
async def refresh_project(project_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not p: raise HTTPException(404, "Project not found.")
    if p.task_id and p.status not in ("success","failed","cancelled"):
        result = await tripo.task_status(p.task_id)
        p.status = result.get("status", p.status)
        p.progress = int(result.get("progress") or 0)
        output = result.get("output") or {}
        p.model_url = output.get("model") or output.get("model_url") or output.get("pbr_model") or p.model_url
        p.preview_url = output.get("rendered_image") or output.get("rendered_image_url") or p.preview_url
        if p.status == "failed": p.error_message = result.get("message", "Generation failed.")
        p.updated_at = datetime.now(timezone.utc)
        db.commit(); db.refresh(p)
    return project_out(p)

@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not p: raise HTTPException(404, "Project not found.")
    db.delete(p); db.commit()
    return {"deleted":True}

@app.get("/api/provider/balance")
async def provider_balance(user: User = Depends(current_user)):
    if not os.getenv("TRIPO_API_KEY"):
        return {"configured":False}
    import httpx
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get("https://openapi.tripo3d.ai/v3/account/balance", headers={"Authorization":f"Bearer {os.getenv('TRIPO_API_KEY')}"})
    return {"configured":r.status_code == 200, "details":r.json() if r.status_code == 200 else {"message":"Unable to read provider balance"}}
