"""Validate — ffprobe checks (doc 06)."""

import json
import subprocess
from pathlib import Path

from ..config import settings
from ..db import session_scope
from ..models import Video


def validate_video(db, settings, video: Video) -> bool:
    """Hard-fail unless MP4 meets spec. Returns True if valid."""
    if not video.file_path:
        return False
    path = Path(video.file_path)
    if not path.exists():
        return False

    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True,
        )
        info = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        return False

    video_stream = None
    audio_stream = None
    for s in info.get("streams", []):
        if s.get("codec_type") == "video" and video_stream is None:
            video_stream = s
        elif s.get("codec_type") == "audio" and audio_stream is None:
            audio_stream = s

    if not video_stream or not audio_stream:
        return False

    # resolution
    if video_stream.get("width") != 1080 or video_stream.get("height") != 1920:
        return False

    # codec
    if video_stream.get("codec_name") != "h264":
        return False
    if audio_stream.get("codec_name") not in ("aac", "mp3"):
        return False

    # fps
    try:
        fps = eval(video_stream.get("r_frame_rate", "0/1"))
        if not (29.5 <= fps <= 30.5):
            return False
    except Exception:  # noqa: BLE001
        return False

    # duration
    try:
        duration = float(info.get("format", {}).get("duration", 0))
        if not (15 <= duration <= 59):
            return False
        video.duration = int(duration)
    except Exception:  # noqa: BLE001
        return False

    # size < 100 MB
    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb >= 100:
        return False

    # no errors from ffmpeg null mux
    r2 = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
    )
    if r2.returncode != 0:
        return False

    return True