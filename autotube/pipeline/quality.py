"""Quality gate — pure Python checks on scripts (doc 05)."""

import json

from rapidfuzz import fuzz

from ..db import session_scope
from ..models import Script


def check_script(script_data: dict, previous_word_counts: list = None) -> tuple[bool, str]:
    """Return (pass, reason)."""
    title = script_data.get("title", "")
    hook = script_data.get("hook", "")
    beats = script_data.get("beats", [])
    outro = script_data.get("outro", "")

    # word count 70–110
    total = len(hook.split()) + len(outro.split())
    for b in beats:
        total += len(b.get("narration", "").split())
    if not (70 <= total <= 110):
        return False, f"word count {total} not in 70-110"

    # hook <= 14 words
    if len(hook.split()) > 14:
        return False, f"hook too long: {len(hook.split())} words"

    # title <= 70 chars
    if len(title) > 70:
        return False, f"title too long: {len(title)} chars"

    # every beat has visual_query
    for i, b in enumerate(beats):
        if not b.get("visual_query", "").strip():
            return False, f"beat {i} missing visual_query"

    # no banned words
    banned = ["kill", "suicide", "bomb", "attack", "hate"]
    text = (title + " " + hook + " " + outro).lower()
    for b in beats:
        text += " " + b.get("narration", "").lower()
    for word in banned:
        if word in text:
            return False, f"banned word: {word}"

    # no all-caps shouting
    if title == title.upper() and len(title) > 5:
        return False, "title is all-caps"

    return True, "ok"


# Alias for runner import compatibility
quality_gate = check_script


def similarity_vs_recent(script_data: dict, db, limit: int = 60, threshold: int = 70) -> int:
    """Return max similarity vs recent scripts' titles."""
    title = script_data.get("title", "")
    rows = db.execute(
        "SELECT s.script_json FROM scripts s ORDER BY s.created_at DESC LIMIT :limit",
        {"limit": limit},
    ).scalars().all()
    max_sim = 0
    for row in rows:
        try:
            data = json.loads(row)
            other = data.get("title", "")
            sim = fuzz.token_set_ratio(title, other)
            if sim > max_sim:
                max_sim = sim
        except Exception:  # noqa: BLE001
            continue
    return max_sim