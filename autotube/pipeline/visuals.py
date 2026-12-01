"""Visuals — Pexels → Pixabay → Pillow text-card fallback (doc 06)."""

import os
import subprocess
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from ..config import settings
from ..db import session_scope
from ..models import Asset, Video


def _download_clip(query: str, out_path: Path, min_duration: float) -> bool:
    """Try Pexels then Pixabay for a vertical video clip."""
    # Pexels
    if settings.PEXELS_API_KEY:
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.get(
                    "https://api.pexels.com/videos/search",
                    headers={"Authorization": settings.PEXELS_API_KEY},
                    params={"query": query, "orientation": "portrait", "per_page": 5},
                )
                data = resp.json()
            for item in data.get("videos", []):
                for f in item.get("video_files", []):
                    if f.get("width", 0) >= 1080 and f.get("height", 0) >= 1920:
                        video_url = f["link"]
                        with httpx.Client(timeout=60) as client:
                            r = client.get(video_url)
                            if r.status_code == 200:
                                out_path.write_bytes(r.content)
                                return True
        except Exception:  # noqa: BLE001
            pass

    # Pixabay fallback
    if settings.PIXABAY_API_KEY:
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": settings.PIXABAY_API_KEY, "q": query, "orientation": "vertical", "per_page": 5},
                )
                data = resp.json()
            for item in data.get("hits", []):
                for f in item.get("videos", {}).values():
                    if isinstance(f, dict) and f.get("width", 0) >= 1080:
                        video_url = f.get("url", "")
                        if video_url:
                            with httpx.Client(timeout=60) as client:
                                r = client.get(video_url)
                                if r.status_code == 200:
                                    out_path.write_bytes(r.content)
                                    return True
        except Exception:  # noqa: BLE001
            pass
    return False


def _make_text_card(text: str, out_path: Path, duration: float):
    """Create a simple gradient text card with Pillow + FFmpeg zoompan."""
    img = Image.new("RGB", (1080, 1920), color=(20, 30, 48))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("assets/fonts/Montserrat-Bold.ttf", 60)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    draw.text(((1080 - w) / 2, (1920 - h) / 2), text, font=font, fill=(255, 255, 255))
    img.save(out_path)

    # Convert still image to video of given duration via FFmpeg
    tmp = out_path.with_suffix(".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(out_path),
        "-c:v", "libx264", "-t", str(duration), "-pix_fmt", "yuv420p",
        "-vf", "scale=1080:1920,fps=30", str(tmp),
    ], check=True, capture_output=True)
    tmp.replace(out_path.with_suffix(".mp4"))
    out_path.unlink(missing_ok=True)


def fetch_visuals(db, settings, video: Video) -> bool:
    """Download/prepare visual clips for each beat. Returns True on success."""
    from sqlalchemy import select
    import json as _json

    s = db.execute(select(__import__("..models", fromlist=["Script"]).Script).where(__import__("..models", fromlist=["Script"]).Script.id == video.script_id)).scalar_one_or_none()
    if not s:
        return False
    data = _json.loads(s.script_json)
    beats = data.get("beats", [])

    date_dir = Path(settings.STORAGE_ROOT) / video.idempotency_key.split(":")[-1]
    date_dir.mkdir(parents=True, exist_ok=True)

    total_words = sum(len(b.get("narration", "").split()) for b in beats)
    if total_words == 0:
        return False

    # get audio duration for scaling
    from ..models import Asset
    audio_asset = db.execute(
        select(Asset).where(Asset.video_id == video.id, Asset.kind == "audio")
    ).scalar_one_or_none()
    if not audio_asset:
        return False
    import soundfile as sf
    audio_dur = sf.info(audio_asset.path).duration

    clip_paths = []
    for idx, beat in enumerate(beats):
        beat_words = len(beat.get("narration", "").split())
        beat_dur = max(2.0, audio_dur * (beat_words / total_words))
        query = beat.get("visual_query", beat.get("on_screen_text", "") or video.title or "science")

        clip_path = date_dir / f"clip_{idx:02d}.mp4"
        ok = _download_clip(query, clip_path, beat_dur)
        if not ok:
            # text-card fallback
            card_path = date_dir / f"card_{idx:02d}.png"
            _make_text_card(query, card_path, beat_dur)
            clip_path = date_dir / f"card_{idx:02d}.mp4"
        clip_paths.append(str(clip_path))

        # persist asset row
        asset = Asset(
            video_id=video.id,
            kind="clip",
            path=str(clip_path),
            source_url=query,
            provider="pexels" if settings.PEXELS_API_KEY else "fallback",
            license="Pexels/Pixabay or local",
        )
        db.add(asset)

    # write concat file
    concat_path = date_dir / "concat.txt"
    with open(concat_path, "w") as f:
        for p in clip_paths:
            f.write(f"file '{p}'\n")

    db.commit()
    return True