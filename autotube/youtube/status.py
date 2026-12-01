"""YouTube status check — poll processingDetails (doc 07)."""

import time

from googleapiclient.discovery import build

from .auth import load_creds


def check_status(video_id: str, max_wait_seconds: int = 600) -> dict:
    """Poll YouTube until processing finishes. Returns status dict."""
    creds = load_creds()
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    waited = 0
    while waited < max_wait_seconds:
        resp = yt.videos().list(part="status,processingDetails", id=video_id).execute()
        items = resp.get("items", [])
        if not items:
            return {"error": "not found"}
        item = items[0]
        status = item.get("status", {})
        proc = item.get("processingDetails", {})
        upload_status = status.get("uploadStatus")
        if upload_status == "processed":
            return {
                "uploadStatus": upload_status,
                "privacyStatus": status.get("privacyStatus"),
                "failureReason": status.get("failureReason"),
                "rejectionReason": status.get("rejectionReason"),
            }
        time.sleep(30)
        waited += 30
    return {"uploadStatus": "timeout"}