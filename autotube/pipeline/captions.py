"""Caption generation — faster-whisper → ASS (doc 06)."""

import os
from pathlib import Path

from ..config import settings
from ..db import session_scope
from ..models import Asset, Video


def build_captions(db, settings, video: Video) -> str | None:
    """Build an ASS subtitle file from voice audio using faster-whisper."""
    from sqlalchemy import select
    from ..models import Asset

    audio_asset = db.execute(
        select(Asset).where(Asset.video_id == video.id, Asset.kind == "audio")
    ).scalar_one_or_none()
    if not audio_asset:
        return None
    audio_path = audio_asset.path

    date_dir = Path(settings.STORAGE_ROOT) / video.idempotency_key.split(":")[-1]
    date_dir.mkdir(parents=True, exist_ok=True)
    ass_path = date_dir / "captions.ass"

    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
        segments, _ = model.transcribe(audio_path, word_timestamps=True, language=settings.LANGUAGE)
        words = [(w.word.strip(), w.start, w.end) for seg in segments for w in (seg.words or [])]
    except Exception:  # noqa: BLE001
        return None

    if not words:
        return None

    # Build ASS
    lines = []
    lines.append("[Script Info]")
    lines.append("Title: AutoTube Captions")
    lines.append("PlayResX: 1080")
    lines.append("PlayResY: 1920")
    lines.append("")
    lines.append("[V4+ Styles]")
    lines.append("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")
    lines.append("Style: Default,Montserrat,80,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,100,100,420,1")
    lines.append("")
    lines.append("[Events]")
    lines.append("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text")

    # Group 2-4 words per line
    i = 0
    layer = 0
    while i < len(words):
        group = words[i:i+4]
        start = group[0][1]
        end = group[-1][2]
        text = "\\kf" + str(int((group[0][2] - group[0][1]) * 100))
        for word, wstart, wend in group:
            dur = int((wend - wstart) * 100)
            text += f"\\kf{dur}{word}"
        lines.append(f"Dialogue: {layer},{format_ts(start)},{format_ts(end)},Default,,0,0,0,,{text}")
        i += 4
        layer = (layer + 1) % 4

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # persist asset
    asset = Asset(
        video_id=video.id,
        kind="subtitle",
        path=str(ass_path),
        provider="faster-whisper",
        license="MIT",
    )
    db.add(asset)
    db.commit()
    return str(ass_path)


def format_ts(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int((seconds - int(seconds)) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"