"""Script generation — grounded LLM + verifier + quality gate (doc 05)."""

import json
from typing import Optional

from sqlalchemy import select

from ..config import settings
from ..db import session_scope
from ..llm import chat_json
from ..models import Script, Topic


SCRIPT_SYSTEM = """You write 25–45 second YouTube Shorts scripts.
Use ONLY facts in SOURCE_TEXT. If a fact isn't there, don't write it.
Return JSON:
{
  "title": "<=70 chars, no clickbait lies>",
  "hook": "first sentence, <=14 words, creates curiosity honestly",
  "beats": [{"narration": "...", "visual_query": "2-4 words for stock video", "on_screen_text": ""}],
  "outro": "one line, no 'subscribe' spam",
  "description": "2-3 sentences + 'Source: <name>'",
  "tags": ["..."],
  "sources": ["<url>"]
}
Total narration 70–110 words. Plain language. Vary sentence length."""


VERIFIER_SYSTEM = """Given SOURCE_TEXT and SCRIPT, list every claim in SCRIPT not directly supported by SOURCE_TEXT.
Return JSON: {"unsupported": ["..."], "verdict": "pass|fail"}"""


def _word_count(text: str) -> int:
    return len(text.split())


def _narration_words(script_data: dict) -> int:
    total = _word_count(script_data.get("hook", ""))
    total += _word_count(script_data.get("outro", ""))
    for b in script_data.get("beats", []):
        total += _word_count(b.get("narration", ""))
    return total


def generate_script(db, settings, topic: Topic, dry_run: bool = False, fake_llm: bool = False) -> Optional[Script]:
    """Generate a verified script for a topic. Returns Script row or None."""
    source_text = topic.source_text
    source_url = topic.source_url

    angle_prompts = [
        "surprising number or statistic",
        "myth vs fact",
        "scale comparison",
        "what if scenario",
        "timeline of events",
    ]
    import random
    angle = random.choice(angle_prompts)

    if fake_llm:
        script_data = {
            "title": topic.title[:70],
            "hook": "Did you know this surprising fact?",
            "beats": [
                {"narration": "Here is the story in brief.", "visual_query": topic.title[:20], "on_screen_text": ""},
            ],
            "outro": "That is all for today.",
            "description": f"Source: {source_url}",
            "tags": ["shorts", "science"],
            "sources": [source_url],
        }
    else:
        user = f"""SOURCE_TEXT: {source_text}
SOURCE_URL: {source_url}
ANGLE: {angle}

Write the script now."""
        for attempt in range(3):
            try:
                script_data = chat_json(SCRIPT_SYSTEM, user, temperature=0.7)
            except Exception:  # noqa: BLE001
                continue

            # Verifier pass
            try:
                verifier = chat_json(VERIFIER_SYSTEM, f"SOURCE_TEXT: {source_text}\nSCRIPT: {json.dumps(script_data)}", temperature=0.3)
            except Exception:  # noqa: BLE001
                verifier = {"unsupported": [], "verdict": "fail"}

            if verifier.get("verdict") == "pass" and not verifier.get("unsupported"):
                break
        else:
            return None

    # Quality gate
    total_words = _narration_words(script_data)
    if not (70 <= total_words <= 110):
        # pad or trim: simple reject if out of range
        return None
    if len(script_data.get("title", "")) > 70:
        return None
    if len(script_data.get("hook", "").split()) > 14:
        return None
    for b in script_data.get("beats", []):
        if not b.get("visual_query"):
            return None

    script_json = json.dumps(script_data, ensure_ascii=False)
    script = Script(
        topic_id=topic.id,
        script_json=script_json,
        word_count=total_words,
        similarity_max=0,
        verifier_report=json.dumps({"verdict": "pass"}),
        version=1,
    )
    db.add(script)
    db.commit()
    db.refresh(script)
    return script