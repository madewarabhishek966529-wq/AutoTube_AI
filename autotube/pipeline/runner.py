"""Pipeline runner — tick / run-daily orchestration (doc 04, 05, 08)."""

import datetime as dt
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

# Cross-platform file lock
if sys.platform == "win32":
    import msvcrt

    def _flock_ex_nb(fd):
        try:
            msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _flock_unlock(fd):
        try:
            msvcrt.locking(fd.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
else:
    import fcntl

    def _flock_ex_nb(fd):
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except (BlockingIOError, OSError):
            return False

    def _flock_unlock(fd):
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except Exception:
            pass


from sqlalchemy import select

from ..config import settings
from ..db import session_scope
from ..models import Video, JobEvent
from ..notify import send_message
from ..pipeline.topics import select_topic
from ..pipeline.script import generate_script
from ..pipeline.quality import quality_gate
from ..pipeline.voice import synthesize_voice
from ..pipeline.captions import build_captions
from ..pipeline.visuals import fetch_visuals
from ..pipeline.render import render_video
from ..pipeline.validate import validate_video
from ..youtube.upload import upload_video
from ..youtube.status import check_status


STAGES = ["topic", "script", "voice", "captions", "visuals", "render", "validate", "publish"]

LOCK_FILE = Path(settings.DATA_ROOT) / "tick.lock"


def today_key(tz_name: str | None = None) -> str:
    """Return idempotency key like 'main:2026-12-02' in the configured tz."""
    import zoneinfo

    tz = zoneinfo.ZoneInfo(tz_name or settings.TIMEZONE)
    today = dt.datetime.now(tz).date()
    return f"main:{today.isoformat()}"


def log_event(db, video_id, stage, level, message):
    db.add(JobEvent(video_id=video_id, stage=stage, level=level, message=message))


def doctor() -> bool:
    """Health check. Returns True if everything is OK."""
    ok = True

    if sys.version_info < (3, 11):
        print("FAIL: Python >= 3.11 required")
        ok = False
    else:
        print(f"OK: Python {sys.version.split()[0]}")

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool):
            print(f"OK: {tool} on PATH")
        else:
            print(f"FAIL: {tool} not on PATH")
            ok = False

    if shutil.which("espeak-ng"):
        print("OK: espeak-ng on PATH")
    else:
        print("WARN: espeak-ng not on PATH (Kokoro may need it)")

    for d in (settings.DATA_ROOT, settings.STORAGE_ROOT):
        p = Path(d)
        p.mkdir(parents=True, exist_ok=True)
        if os.access(p, os.W_OK):
            print(f"OK: {d}/ writable")
        else:
            print(f"FAIL: {d}/ not writable")
            ok = False

    keys = [
        ("GEMINI_API_KEY", settings.GEMINI_API_KEY),
        ("GROQ_API_KEY", settings.GROQ_API_KEY),
        ("OPENROUTER_API_KEY", settings.OPENROUTER_API_KEY),
        ("PEXELS_API_KEY", settings.PEXELS_API_KEY),
        ("PIXABAY_API_KEY", settings.PIXABAY_API_KEY),
        ("TELEGRAM_BOT_TOKEN", settings.TELEGRAM_BOT_TOKEN),
    ]
    for name, val in keys:
        if val:
            print(f"OK: {name} configured")
        else:
            print(f"WARN: {name} not configured (provider will be skipped)")

    try:
        import zoneinfo
        zoneinfo.ZoneInfo(settings.TIMEZONE)
        print(f"OK: timezone {settings.TIMEZONE} valid")
    except Exception:
        print(f"FAIL: timezone {settings.TIMEZONE} invalid")
        ok = False

    if settings.FERNET_KEY:
        print("OK: FERNET_KEY configured")
    else:
        print("WARN: FERNET_KEY not configured (token encryption disabled)")

    return ok


def _acquire_lock():
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = open(LOCK_FILE, "w")
    if not _flock_ex_nb(lock_fd):
        print("Another tick is running; exiting.")
        lock_fd.close()
        sys.exit(0)
    return lock_fd


def _advance(db, settings, video: Video, dry_run: bool = False):
    """Advance a single video through the next unfinished stage."""
    state = video.state

    if state == "TOPIC_SELECTED":
        _stage_topic(db, video, dry_run)
    elif state == "SCRIPT_READY":
        _stage_script(db, video, dry_run)
    elif state == "VOICE_READY":
        _stage_voice(db, video, dry_run)
    elif state == "CAPTIONS_READY":
        _stage_captions(db, video, dry_run)
    elif state == "VISUALS_READY":
        _stage_visuals(db, video, dry_run)
    elif state == "RENDERED":
        _stage_render(db, video, dry_run)
    elif state == "VALIDATED":
        _stage_validate(db, video, dry_run)
    elif state == "AWAITING_REVIEW":
        log_event(db, video.id, "review", "info", "Video awaiting review approval")
    elif state in ("SCHEDULED", "UPLOADING"):
        _stage_publish(db, video, dry_run)


def _stage_topic(db, video: Video, dry_run: bool):
    topic = select_topic(db, settings)
    if not topic:
        video.state = "FAILED"
        video.last_error = "No suitable topic found"
        log_event(db, video.id, "topic", "error", "No suitable topic found")
        return
    video.topic_id = topic.id
    video.state = "SCRIPT_READY"
    db.commit()
    log_event(db, video.id, "topic", "info", f"Topic selected: {topic.title}")


def _stage_script(db, video: Video, dry_run: bool):
    if not video.topic:
        return
    script = generate_script(db, settings, video.topic, dry_run=dry_run)
    if not script:
        video.state = "FAILED"
        video.last_error = "Script generation failed"
        log_event(db, video.id, "script", "error", "Script generation failed")
        return
    video.script_id = script.id
    video.state = "VOICE_READY"
    db.commit()
    log_event(db, video.id, "script", "info", f"Script ready ({script.word_count} words)")


def _stage_voice(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "CAPTIONS_READY"
        db.commit()
        log_event(db, video.id, "voice", "info", "Dry-run: skipping TTS")
        return
    audio_path = synthesize_voice(db, settings, video)
    if not audio_path:
        video.state = "RETRY_PENDING"
        video.attempts += 1
        video.next_retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
        log_event(db, video.id, "voice", "error", "TTS synthesis failed")
        return
    video.state = "CAPTIONS_READY"
    db.commit()
    log_event(db, video.id, "voice", "info", f"Voice synthesized: {audio_path}")


def _stage_captions(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "VISUALS_READY"
        db.commit()
        log_event(db, video.id, "captions", "info", "Dry-run: skipping captions")
        return
    caption_path = build_captions(db, settings, video)
    if not caption_path:
        video.state = "RETRY_PENDING"
        video.attempts += 1
        video.next_retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
        log_event(db, video.id, "captions", "error", "Caption build failed")
        return
    video.state = "VISUALS_READY"
    db.commit()
    log_event(db, video.id, "captions", "info", f"Captions built: {caption_path}")


def _stage_visuals(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "RENDERED"
        db.commit()
        log_event(db, video.id, "visuals", "info", "Dry-run: skipping visuals")
        return
    ok = fetch_visuals(db, settings, video)
    if not ok:
        video.state = "RETRY_PENDING"
        video.attempts += 1
        video.next_retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
        log_event(db, video.id, "visuals", "error", "Visual fetch failed")
        return
    video.state = "RENDERED"
    db.commit()
    log_event(db, video.id, "visuals", "info", "Visuals fetched")


def _stage_render(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "VALIDATED"
        db.commit()
        log_event(db, video.id, "render", "info", "Dry-run: skipping render")
        return
    out_path = render_video(db, settings, video)
    if not out_path:
        video.state = "RETRY_PENDING"
        video.attempts += 1
        video.next_retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10)
        log_event(db, video.id, "render", "error", "Render failed")
        return
    video.file_path = out_path
    video.state = "VALIDATED"
    db.commit()
    log_event(db, video.id, "render", "info", f"Rendered: {out_path}")


def _stage_validate(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "AWAITING_REVIEW" if settings.REVIEW_MODE else "UPLOADING"
        db.commit()
        if settings.REVIEW_MODE:
            log_event(db, video.id, "validate", "info", "Dry-run: validated, awaiting review")
            send_message(f"🎬 Review needed: {video.title or 'Untitled'} (id={video.id})")
        else:
            log_event(db, video.id, "validate", "info", "Dry-run: validated, queued for upload")
        return
    ok = validate_video(db, settings, video)
    if not ok:
        video.state = "FAILED"
        video.last_error = "Validation failed"
        log_event(db, video.id, "validate", "error", "Validation failed")
        return
    if settings.REVIEW_MODE:
        video.state = "AWAITING_REVIEW"
        log_event(db, video.id, "validate", "info", "Validated, awaiting review")
        send_message(f"🎬 Review needed: {video.title or 'Untitled'} (id={video.id})")
    else:
        video.state = "UPLOADING"
        log_event(db, video.id, "validate", "info", "Validated, queued for upload")


def _stage_publish(db, video: Video, dry_run: bool):
    if dry_run:
        video.state = "PUBLISHED"
        db.commit()
        log_event(db, video.id, "publish", "info", "Dry-run: marked published")
        return
    if video.youtube_video_id:
        video.state = "PUBLISHED"
        db.commit()
        return
    publish_at = None
    if video.publish_at:
        publish_at = video.publish_at
    else:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(settings.TIMEZONE)
        now = dt.datetime.now(tz)
        publish_time = dt.datetime.strptime(settings.PUBLISH_TIME, "%H:%M").time()
        candidate = dt.datetime.combine(now.date(), publish_time, tzinfo=tz)
        if candidate <= now:
            candidate += dt.timedelta(days=1)
        publish_at = candidate
    video.publish_at = publish_at
    video.state = "UPLOADING"
    db.commit()
    try:
        yt_id = upload_video(db, settings, video, publish_at_utc=publish_at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        video.youtube_video_id = yt_id
        video.state = "PUBLISHED"
        db.commit()
        log_event(db, video.id, "publish", "info", f"Published: https://youtu.be/{yt_id}")
        send_message(f"✅ Published: {video.title or 'Untitled'} https://youtu.be/{yt_id}")
    except Exception as exc:  # noqa: BLE001
        video.state = "RETRY_PENDING"
        video.attempts += 1
        video.next_retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)
        video.last_error = str(exc)[:500]
        db.commit()
        log_event(db, video.id, "publish", "error", f"Upload failed: {exc}")


def tick(db, settings, dry_run: bool = False):
    """Run one scheduler tick (idempotent, restart-safe)."""
    lock_fd = _acquire_lock()
    try:
        now = dt.datetime.now(dt.timezone.utc)

        import zoneinfo
        tz = zoneinfo.ZoneInfo(settings.TIMEZONE)
        now_local = now.astimezone(tz)
        create_time = dt.datetime.strptime(settings.CREATE_TIME, "%H:%M").time()
        key = today_key(settings.TIMEZONE)

        existing = db.execute(select(Video).where(Video.idempotency_key == key)).scalar_one_or_none()
        if now_local.time() >= create_time and not existing:
            v = Video(idempotency_key=key, state="TOPIC_SELECTED", created_at=now)
            db.add(v)
            db.commit()
            log_event(db, v.id, "tick", "info", f"Created job {key}")
            existing = v

        rows = db.execute(
            select(Video).where(
                Video.state.notin_(("PUBLISHED", "SCHEDULED", "FAILED", "FAILED_AUTH", "CANCELLED", "REJECTED")),
                (Video.next_retry_at.is_(None)) | (Video.next_retry_at <= now),
            )
        ).scalars().all()

        for v in rows:
            _advance(db, settings, v, dry_run=dry_run)

        db.commit()
    finally:
        _flock_unlock(lock_fd)
        lock_fd.close()


def run_daily(db, settings, dry_run: bool = False, until: str = "publish"):
    """Run the daily pipeline for today's job up to a given stage."""
    key = today_key(settings.TIMEZONE)
    video = db.execute(
        select(Video).where(Video.idempotency_key == key)
    ).scalar_one_or_none()
    if not video:
        v = Video(idempotency_key=key, state="TOPIC_SELECTED")
        db.add(v)
        db.commit()
        log_event(db, v.id, "tick", "info", f"Created job {key}")
        video = v

    stage_index = STAGES.index(until) if until in STAGES else len(STAGES) - 1
    for i in range(stage_index + 1):
        if video.state in ("PUBLISHED", "FAILED", "REJECTED"):
            break
        _advance(db, settings, video, dry_run=dry_run)
        db.refresh(video)

    db.commit()
    return video