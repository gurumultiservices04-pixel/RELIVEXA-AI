import os, httpx
from fastapi import HTTPException, UploadFile

BASE = "https://openapi.tripo3d.ai/v3"

def api_key():
    key = os.getenv("TRIPO_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "3D AI is not connected yet. Add TRIPO_API_KEY in your environment settings.")
    return key

def headers():
    return {"Authorization": f"Bearer {api_key()}"}

async def create_text_task(prompt: str):
    payload = {"prompt": prompt, "model": os.getenv("TRIPO_MODEL", "v3.5-20261108")}
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{BASE}/generation/text-to-model", headers={**headers(), "Content-Type":"application/json"}, json=payload)
    data = r.json()
    if r.status_code >= 400 or data.get("code", 0) != 0:
        raise HTTPException(502, data.get("message", "3D provider rejected the request. Check your API key and account credits."))
    return data["data"]["task_id"]

async def create_image_task(upload: UploadFile):
    content = await upload.read()
    if len(content) > int(os.getenv("MAX_UPLOAD_MB", "20")) * 1024 * 1024:
        raise HTTPException(413, "Image is too large.")
    content_type = upload.content_type or "application/octet-stream"
    if content_type not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(415, "Upload a PNG, JPG or WebP image.")
    async with httpx.AsyncClient(timeout=120) as client:
        up = await client.post(f"{BASE}/files", headers=headers(), files={"file": (upload.filename or "image.png", content, content_type)})
        up_data = up.json()
        if up.status_code >= 400 or up_data.get("code", 0) != 0:
            raise HTTPException(502, up_data.get("message", "Image upload to 3D provider failed."))
        token = up_data["data"]["file_token"]
        payload = {"input": token, "model": os.getenv("TRIPO_MODEL", "v3.5-20261108")}
        r = await client.post(f"{BASE}/generation/image-to-model", headers={**headers(), "Content-Type":"application/json"}, json=payload)
        data = r.json()
    if r.status_code >= 400 or data.get("code", 0) != 0:
        raise HTTPException(502, data.get("message", "Image-to-3D request failed."))
    return data["data"]["task_id"]

async def task_status(task_id: str):
    async with httpx.AsyncClient(timeout=45) as client:
        r = await client.get(f"{BASE}/tasks/{task_id}", headers=headers())
    data = r.json()
    if r.status_code >= 400 or data.get("code", 0) != 0:
        raise HTTPException(502, data.get("message", "Could not read task status."))
    return data["data"]
