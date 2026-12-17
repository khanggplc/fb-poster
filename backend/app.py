"""FastAPI Backend cho công cụ đăng bài nhóm Facebook."""

from pathlib import Path
from typing import List

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
from poster_worker import IMAGES_DIR, IMAGE_EXTENSIONS, manager

db.init_db()
IMAGES_DIR.mkdir(exist_ok=True)

app = FastAPI(title="FB Group Poster API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")


class GroupCreate(BaseModel):
    name: str = ""
    url: str


class GroupToggle(BaseModel):
    enabled: bool


class PostCreate(BaseModel):
    title: str
    content: str


class PostUpdate(BaseModel):
    title: str
    content: str
    enabled: bool = True


class SettingsPayload(BaseModel):
    min_delay_seconds: int
    max_delay_seconds: int
    max_groups_per_run: int
    dry_run: bool
    use_installed_chrome: bool


@app.get("/api/status")
def get_status():
    return manager.get_state()


@app.post("/api/login")
def start_login():
    if not manager.start_login():
        raise HTTPException(status_code=409, detail="Đang có tiến trình khác chạy.")
    return {"ok": True}


@app.post("/api/run")
def start_run():
    if not manager.start_posting():
        raise HTTPException(status_code=409, detail="Đang có tiến trình khác chạy.")
    return {"ok": True}


@app.post("/api/stop")
def stop_run():
    manager.stop()
    return {"ok": True}


@app.get("/api/groups")
def list_groups():
    return db.list_groups()


@app.post("/api/groups")
def create_group(payload: GroupCreate):
    if not payload.url.strip():
        raise HTTPException(status_code=400, detail="URL nhóm không được để trống.")
    try:
        return db.add_group(payload.name, payload.url)
    except Exception:
        raise HTTPException(status_code=400, detail="Link nhóm này đã tồn tại.")


@app.patch("/api/groups/{group_id}")
def toggle_group(group_id: int, payload: GroupToggle):
    db.toggle_group(group_id, payload.enabled)
    return {"ok": True}


@app.delete("/api/groups/{group_id}")
def remove_group(group_id: int):
    db.delete_group(group_id)
    return {"ok": True}


@app.get("/api/posts")
def list_posts():
    return db.list_posts()


@app.post("/api/posts")
def create_post(payload: PostCreate):
    if not payload.content.strip():
        raise HTTPException(status_code=400, detail="Nội dung bài viết không được để trống.")
    return db.add_post(payload.title or "Mẫu mới", payload.content)


@app.put("/api/posts/{post_id}")
def edit_post(post_id: int, payload: PostUpdate):
    db.update_post(post_id, payload.title, payload.content, payload.enabled)
    return {"ok": True}


@app.delete("/api/posts/{post_id}")
def remove_post(post_id: int):
    db.delete_post(post_id)
    return {"ok": True}


@app.get("/api/images")
def list_images():
    files = [
        {
            "name": p.name,
            "url": f"http://localhost:8000/static/images/{p.name}",
            "size": p.stat().st_size,
        }
        for p in sorted(IMAGES_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    return files


@app.post("/api/images")
async def upload_images(files: List[UploadFile] = File(...)):
    saved = []
    for file in files:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            continue
        safe_name = Path(file.filename or "image.jpg").name
        dest = IMAGES_DIR / safe_name
        content = await file.read()
        dest.write_bytes(content)
        saved.append(safe_name)
    return {"uploaded": saved}


@app.delete("/api/images/{filename}")
def delete_image(filename: str):
    target = IMAGES_DIR / Path(filename).name
    if target.exists() and target.is_file():
        target.unlink()
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    return db.get_settings()


@app.put("/api/settings")
def update_settings(payload: SettingsPayload):
    return db.save_settings(payload.model_dump())


@app.get("/api/history")
def get_history():
    return db.list_history(100)
