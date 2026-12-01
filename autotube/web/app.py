"""FastAPI dashboard — Jinja2 + HTMX, single admin login (doc 09)."""

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request, Form, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import URLSafeTimedSerializer as Serializer
from argon2 import PasswordHasher

from ..config import settings
from ..db import session_scope, init_db
from ..models import Video, JobEvent, SettingsRow, Analytics, Asset, Script, Topic

app = FastAPI(title="AutoTube AI Dashboard")

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

# ensure tables exist
init_db()


def _serializer():
    return Serializer(settings.SESSION_SECRET, salt="autotube-session")


def _password_hash() -> str | None:
    return settings.ADMIN_PASSWORD_HASH or None


def _verify_password(password: str) -> bool:
    h = _password_hash()
    if not h:
        return False
    try:
        return PasswordHasher().verify(h, password)
    except Exception:
        return False


def _redact(text: str) -> str:
    """Redact anything resembling keys/tokens."""
    return re.sub(r'(api[_-]?key|secret|token|authorization)[\s=:]+[\w\-]+', r'\1=***', text, flags=re.IGNORECASE)


def _get_user(request: Request):
    token = request.cookies.get("session")
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=86400 * 7)
        return data.get("user")
    except Exception:
        return None


def _require_user(request: Request):
    user = _get_user(request)
    if not user:
        raise HTTPException(status_code=status.HTTP_302_FOUND, headers={"location": "/login"})
    return user


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
def login(request: Request, password: str = Form(...)):
    if _verify_password(password):
        token = _serializer().dump({"user": "admin"}).decode()
        resp = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
        resp.set_cookie("session", token, httponly=True, samesite="lax", secure=False)
        return resp
    return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid password"}, status_code=401)


@app.get("/logout")
def logout():
    resp = RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie("session")
    return resp


@app.get("/", response_class=HTMLResponse)
def index(request: Request, user=Depends(_require_user)):
    with session_scope() as db:
        videos = db.execute("SELECT * FROM videos ORDER BY created_at DESC LIMIT 7").fetchall()
        settings_row = db.execute("SELECT * FROM settings LIMIT 1").first()
    v_list = [dict(zip([c[0] for c in videos.cursor.description], v)) for v in videos] if videos else []
    s_row = dict(zip([c[0] for c in settings_row.cursor.description], settings_row)) if settings_row else {}
    return templates.TemplateResponse("index.html", {"request": request, "user": user, "videos": v_list, "settings": s_row})


@app.get("/videos", response_class=HTMLResponse)
def videos_list(request: Request, user=Depends(_require_user)):
    with session_scope() as db:
        rows = db.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()
    cols = [c[0] for c in rows.cursor.description] if rows else []
    video_list = [dict(zip(cols, v)) for v in rows] if rows else []
    return templates.TemplateResponse("videos.html", {"request": request, "user": user, "videos": video_list})


@app.get("/videos/{video_id}", response_class=HTMLResponse)
def video_detail(request: Request, video_id: int, user=Depends(_require_user)):
    with session_scope() as db:
        video = db.execute("SELECT * FROM videos WHERE id = :id", {"id": video_id}).fetchone()
        if not video:
            raise HTTPException(status_code=404)
        video = dict(zip([c[0] for c in video.cursor.description], video))
        events = db.execute("SELECT * FROM job_events WHERE video_id = :id ORDER BY at DESC", {"id": video_id}).fetchall()
        events = [dict(zip([c[0] for c in events.cursor.description], e)) for e in events] if events else []
        assets = db.execute("SELECT * FROM assets WHERE video_id = :id", {"id": video_id}).fetchall()
        assets = [dict(zip([c[0] for c in assets.cursor.description], a)) for a in assets] if assets else []
        script = None
        if video.get("script_id"):
            s = db.execute("SELECT * FROM scripts WHERE id = :id", {"id": video["script_id"]}).fetchone()
            if s:
                script = dict(zip([c[0] for c in s.cursor.description], s))
    return templates.TemplateResponse("video_detail.html", {
        "request": request, "user": user, "video": video,
        "events": events, "assets": assets, "script": script,
    })


@app.post("/videos/{video_id}/approve")
def approve_video(request: Request, video_id: int, user=Depends(_require_user)):
    with session_scope() as db:
        db.execute("UPDATE videos SET state = 'UPLOADING' WHERE id = :id", {"id": video_id})
        db.add(__import__("..models", fromlist=["JobEvent"]).JobEvent(
            video_id=video_id, stage="review", level="info", message="Approved via dashboard"))
    return RedirectResponse(url=f"/videos/{video_id}", status_code=status.HTTP_302_FOUND)


@app.post("/videos/{video_id}/reject")
def reject_video(request: Request, video_id: int, user=Depends(_require_user)):
    with session_scope() as db:
        db.execute("UPDATE videos SET state = 'REJECTED' WHERE id = :id", {"id": video_id})
        db.add(__import__("..models", fromlist=["JobEvent"]).JobEvent(
            video_id=video_id, stage="review", level="info", message="Rejected via dashboard"))
    return RedirectResponse(url="/videos", status_code=status.HTTP_302_FOUND)


@app.post("/videos/{video_id}/retry")
def retry_video(request: Request, video_id: int, user=Depends(_require_user)):
    with session_scope() as db:
        db.execute("UPDATE videos SET state = 'TOPIC_SELECTED', attempts = 0, next_retry_at = NULL, last_error = NULL WHERE id = :id", {"id": video_id})
        db.add(__import__("..models", fromlist=["JobEvent"]).JobEvent(
            video_id=video_id, stage="review", level="info", message="Retried via dashboard"))
    return RedirectResponse(url=f"/videos/{video_id}", status_code=status.HTTP_302_FOUND)


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user=Depends(_require_user)):
    with session_scope() as db:
        row = db.execute("SELECT * FROM settings LIMIT 1").first()
    s = dict(zip([c[0] for c in row.cursor.description], row)) if row else {}
    return templates.TemplateResponse("settings.html", {"request": request, "user": user, "settings": s})


@app.post("/settings")
def update_settings(request: Request, review_mode: str = Form("false"), daily_enabled: str = Form("false"),
                   create_time: str = Form("16:30"), publish_time: str = Form("19:00"),
                   niche: str = Form(""), language: str = Form("en"), user=Depends(_require_user)):
    with session_scope() as db:
        db.execute("UPDATE settings SET review_mode = :rm, daily_enabled = :de, create_time = :ct, publish_time = :pt, niche = :n, language = :l, updated_at = :u",
                   {"rm": review_mode == "on", "de": daily_enabled == "on", "ct": create_time, "pt": publish_time,
                    "n": niche, "l": language, "u": datetime.now(timezone.utc)})
    return RedirectResponse(url="/settings", status_code=status.HTTP_302_FOUND)


@app.get("/logs", response_class=HTMLResponse)
def logs_page(request: Request, user=Depends(_require_user)):
    with session_scope() as db:
        rows = db.execute("SELECT * FROM job_events ORDER BY at DESC LIMIT 100").fetchall()
    events = [dict(zip([c[0] for c in rows.cursor.description], e)) for e in rows] if rows else []
    for e in events:
        e["message"] = _redact(e["message"])
    return templates.TemplateResponse("logs.html", {"request": request, "user": user, "events": events})


@app.get("/health")
def health():
    ffmpeg_ok = False
    try:
        import subprocess
        r = subprocess.run(["ffmpeg", "-version"], capture_output=True)
        ffmpeg_ok = r.returncode == 0
    except Exception:
        pass
    token_ok = "unknown"
    try:
        from .auth import load_creds
        load_creds()
        token_ok = "ok"
    except Exception:
        token_ok = "expired"
    return {"db": "ok", "ffmpeg": "ok" if ffmpeg_ok else "missing", "token": token_ok}


@app.get("/media/{video_id}")
def media(video_id: int, user=Depends(_require_user)):
    from ..models import Video
    with session_scope() as db:
        v = db.get(Video, video_id)
        if not v or not v.file_path:
            raise HTTPException(status_code=404)
        resolved = Path(v.file_path).resolve()
        storage_root = Path(settings.STORAGE_ROOT).resolve()
        if not str(resolved).startswith(str(storage_root)):
            raise HTTPException(status_code=403)
        if not resolved.exists():
            raise HTTPException(status_code=404)
        return FileResponse(resolved, media_type="video/mp4")