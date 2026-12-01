"""Render — FFmpeg pipeline (doc 06)."""

import subprocess
from pathlib import Path

from ..config import settings
from ..db import session_scope
from ..models import Asset, Video


def render_video(db, settings, video: Video) -> str | None:
    """Render final 1080x1920 MP4 with voice + captions. Returns output path or None."""
    from sqlalchemy import select
    import json as _json

    date_dir = Path(settings.STORAGE_ROOT) / video.idempotency_key.split(":")[-1]

    # gather clips
    concat_path = date_dir / "concat.txt"
    if not concat_path.exists():
        return None
    video_raw = date_dir / "video_raw.mp4"

    r = subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_path),
        "-c", "copy", str(video_raw),
    ], capture_output=True)
    if r.returncode != 0:
        return None

    # voice
    audio_asset = db.execute(
        select(__import__("..models", fromlist=["Asset"]).Asset).where(
            __import__("..models", fromlist=["Asset"]).Asset.video_id == video.id,
            __import__("..models", fromlist=["Asset"]).Asset.kind == "audio",
        )
    ).scalar_one_or_none()
    if not audio_asset:
        return None
    voice_path = Path(audio_asset.path)

    # captions
    cap_asset = db.execute(
        select(__import__("..models", fromlist=["Asset"]).Asset).where(
            __import__("..models", fromlist=["Asset"]).Asset.video_id == video.id,
            __import__("..models", fromlist=["Asset"]).Asset.kind == "subtitle",
        )
    ).scalar_one_or_none()
    ass_path = Path(cap_asset.path) if cap_asset else None

    out_path = date_dir / "out.mp4"

    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1"
    if ass_path and ass_path.exists():
        vf += f",ass={ass_path}:fontsdir=assets/fonts"

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_raw),
        "-i", str(voice_path),
        "-vf", vf,
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        return None

    # persist asset
    asset = Asset(
        video_id=video.id,
        kind="clip",
        path=str(out_path),
        provider="ffmpeg",
        license="local",
    )
    from ..models import Asset as A
    db.add(asset)
    db.commit()
    return str(out_path)