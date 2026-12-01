"""Voice synthesis — Kokoro primary, Piper fallback (doc 06)."""

import os
from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import settings
from ..db import session_scope
from ..models import Asset, Video


def synth(text: str, out_path: Path, voice: str | None = None) -> Path | None:
    """Synthesize text to WAV. Returns path or None on failure."""
    voice = voice or settings.KOKORO_VOICE
    try:
        from kokoro import KPipeline
        pipe = KPipeline(lang_code="a")
        chunks = [a for _, _, a in pipe(text, voice=voice, speed=1.0)]
        if not chunks:
            return None
        audio = np.concatenate(chunks)
        sf.write(str(out_path), audio, 24000)
        return out_path
    except Exception:  # noqa: BLE001
        pass

    # Fallback: Piper
    try:
        import subprocess
        piper_voice = os.getenv("PIPER_VOICE", "en_US-lessac-medium.onnx")
        result = subprocess.run(
            ["piper", "--model", piper_voice, "--output_file", str(out_path)],
            input=text, capture_output=True, text=True, timeout=120,
        )
        if result.returncode == 0 and out_path.exists():
            return out_path
    except Exception:  # noqa: BLE001
        pass
    return None


def synthesize_voice(db, settings, video: Video) -> str | None:
    """Synthesize the full narration for a video. Persists asset row."""
    if not video.script_id:
        return None
    script = db.query(type(video)).filter_by(id=video.script_id).first() if False else None
    # load script via relationship
    from sqlalchemy import select
    s = db.execute(select(__import__("..models", fromlist=["Script"]).Script).where(__import__("..models", fromlist=["Script"]).Script.id == video.script_id)).scalar_one_or_none()
    if not s:
        return None
    import json as _json
    data = _json.loads(s.script_json)

    narration_parts = [data.get("hook", "")]
    for b in data.get("beats", []):
        narration_parts.append(b.get("narration", ""))
    narration_parts.append(data.get("outro", ""))
    full_text = " ".join(p for p in narration_parts if p).strip()

    date_dir = Path(settings.STORAGE_ROOT) / video.idempotency_key.split(":")[-1]
    date_dir.mkdir(parents=True, exist_ok=True)
    out_path = date_dir / "voice.wav"

    result = synth(full_text, out_path)
    if not result:
        return None

    # measure duration
    info = sf.info(str(out_path))
    duration = info.duration
    if not (15 <= duration <= 55):
        return None

    # persist asset
    asset = Asset(
        video_id=video.id,
        kind="audio",
        path=str(out_path),
        provider="kokoro",
        license="Apache-2.0",
    )
    db.add(asset)
    db.commit()
    return str(out_path)