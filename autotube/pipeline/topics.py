"""Topic discovery — RSS / Wikipedia / HN, dedupe, LLM ranking (doc 05)."""

import hashlib
import json
import random
from typing import List, Optional

import feedparser
import httpx
from rapidfuzz import fuzz
from sqlalchemy import text

from ..config import settings
from ..db import session_scope
from ..models import Topic
from ..llm import chat_json


BANNED = [
    "medical advice", "investment", "financial advice", "election",
    "war casualties", "politics", "health diagnosis", "legal advice",
]

DEFAULT_SOURCES = [
    {"name": "NASA RSS", "url": "https://www.nasa.gov/rss/dyn/breaking_news.rss"},
    {"name": "ScienceDaily", "url": "https://www.sciencedaily.com/rss/all.xml"},
]


def _normalize(title: str) -> str:
    return "".join(c for c in title.lower() if c.isalnum() or c.isspace()).strip()


def _title_hash(title: str) -> str:
    return hashlib.sha1(_normalize(title).encode()).hexdigest()


def _is_banned(title: str) -> bool:
    t = title.lower()
    return any(b in t for b in BANNED)


def _collect_rss_candidates() -> List[dict]:
    candidates = []
    for source in DEFAULT_SOURCES:
        try:
            with httpx.Client(timeout=20) as client:
                resp = client.get(source["url"], headers={"User-Agent": "AutoTube/1.0"})
            feed = feedparser.parse(resp.text)
            for entry in feed.entries[:20]:
                title = getattr(entry, "title", "").strip()
                link = getattr(entry, "link", "")
                summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
                if title and not _is_banned(title):
                    candidates.append({
                        "title": title,
                        "source_name": source["name"],
                        "source_url": link,
                        "source_text": summary[:2000],
                    })
        except Exception:  # noqa: BLE001
            continue
    return candidates


def _collect_wikipedia_candidates() -> List[dict]:
    candidates = []
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://en.wikipedia.org/api/rest_v1/page/summary/Space",
                headers={"User-Agent": "AutoTube/1.0"},
            )
            data = resp.json()
            title = data.get("title", "Space")
            extract = data.get("extract", "")
            if title and extract:
                candidates.append({
                    "title": f"Space fact: {title}",
                    "source_name": "Wikipedia",
                    "source_url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                    "source_text": extract[:2000],
                })
    except Exception:  # noqa: BLE001
        pass
    return candidates


def _dedupe(existing_hashes: set, new_title: str) -> bool:
    h = _title_hash(new_title)
    if h in existing_hashes:
        return False
    existing_hashes.add(h)
    return True


def _similar_to_recent(title: str, db, limit: int = 100, threshold: int = 85) -> bool:
    rows = db.execute(
        text("SELECT title FROM topics ORDER BY created_at DESC LIMIT :limit"),
        {"limit": limit},
    ).scalars().all()
    for existing in rows:
        if fuzz.token_set_ratio(title, existing) >= threshold:
            return True
    return False


def _llm_rank(candidates: List[dict]) -> List[int]:
    if not candidates:
        return []
    system = (
        "You score YouTube Shorts topic candidates 1-10 for "
        '"surprising + explainable in 40s + visual". '
        "Return JSON: {\"scores\": [{\"index\": 0, \"score\": 7}, ...]}. "
        "Only use indices from 0 to N-1."
    )
    user = json.dumps([{"i": i, "title": c["title"], "source": c["source_name"]} for i, c in enumerate(candidates)], indent=2)
    try:
        result = chat_json(system, user, temperature=0.5)
        scores = [0] * len(candidates)
        for item in result.get("scores", []):
            idx = item.get("index", -1)
            if 0 <= idx < len(candidates):
                scores[idx] = item.get("score", 5)
        return scores
    except Exception:  # noqa: BLE001
        return [random.randint(1, 10) for _ in candidates]


def select_topic(db, settings) -> Optional[Topic]:
    """Select the next topic, marking it 'used'. Returns the Topic row or None."""
    candidates = _collect_rss_candidates() + _collect_wikipedia_candidates()
    if not candidates:
        return None

    existing_hashes = set()
    for row in db.execute(text("SELECT title_hash FROM topics")).scalars().all():
        existing_hashes.add(row)

    filtered = []
    for c in candidates:
        if not _dedupe(existing_hashes, c["title"]):
            continue
        if _similar_to_recent(c["title"], db):
            continue
        filtered.append(c)

    if not filtered:
        return None

    scores = _llm_rank(filtered)
    ranked = sorted(zip(filtered, scores), key=lambda x: x[1], reverse=True)

    for cand, score in ranked[:5]:
        source_text = cand["source_text"] or ""
        source_url = cand["source_url"] or ""
        source_name = cand["source_name"]

        if source_name == "Wikipedia" and not source_text:
            try:
                title_slug = cand["title"].replace(" ", "_")
                with httpx.Client(timeout=20) as client:
                    resp = client.get(
                        f"https://en.wikipedia.org/api/rest_v1/page/summary/{title_slug}",
                        headers={"User-Agent": "AutoTube/1.0"},
                    )
                    data = resp.json()
                    source_text = data.get("extract", "")
                    source_url = data.get("content_urls", {}).get("desktop", {}).get("page", source_url)
            except Exception:  # noqa: BLE001
                pass

        if not source_text:
            continue

        topic = Topic(
            title=cand["title"][:200],
            title_hash=_title_hash(cand["title"]),
            source_name=source_name,
            source_url=source_url[:500],
            source_text=source_text[:4000],
            status="candidate",
        )
        db.add(topic)
        db.commit()
        db.refresh(topic)
        topic.status = "used"
        db.commit()
        return topic

    return None