"""Telegram notifications (doc 03, 05)."""

import httpx

from .config import settings


def send_message(text: str) -> bool:
    """Send a Telegram message. Returns True on success."""
    token = settings.TELEGRAM_BOT_TOKEN
    chat_id = settings.TELEGRAM_CHAT_ID
    if not token or not chat_id:
        return False
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            )
            return resp.status_code == 200
    except Exception:  # noqa: BLE001
        return False