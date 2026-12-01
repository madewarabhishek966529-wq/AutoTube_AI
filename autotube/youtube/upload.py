"""YouTube upload — resumable insert (doc 07)."""

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .auth import load_creds, AuthError
from ..models import Video


def upload_video(db, settings, video: Video, publish_at_utc: str | None = None) -> str:
    """Upload a video to YouTube. Returns the video ID."""
    creds = load_creds()
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    body = {
        "snippet": {
            "title": (video.title or "AutoTube Short")[:100],
            "description": video.description or "",
            "tags": (video.tags or "").split(",") if video.tags else [],
            "categoryId": settings.YT_CATEGORY_ID,
            "defaultLanguage": settings.LANGUAGE,
        },
        "status": {
            "privacyStatus": "private" if publish_at_utc else "public",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": settings.YT_CONTAINS_SYNTHETIC_MEDIA,
        },
    }
    if publish_at_utc:
        body["status"]["publishAt"] = publish_at_utc

    media = MediaFileUpload(video.file_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]