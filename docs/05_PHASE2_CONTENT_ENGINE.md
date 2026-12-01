# Phase 2 — Content Engine (Day 3–5)

**Goal:** `python -m autotube run-daily --until script` yields a *grounded, verified, non-duplicate* script JSON.

## 2.1 Topic discovery (`topics.py`)
Sources (all keyless): curated RSS list per niche in `assets/sources.yaml`, Wikipedia "featured/on this day" + category pages, Hacker News top (for tech niche).
- Collect 20–40 candidates → store in `topics` (`source_url`, short `source_text`).
- For the chosen candidate, fetch the Wikipedia extract (`/api/rest_v1/page/summary/<title>` or the action API `extracts`) as `source_text`. This is the *only* material the LLM may use.
- **Dedupe:** `title_hash = sha1(normalize(title))`; skip if seen; skip if `rapidfuzz.fuzz.token_set_ratio` ≥ 85 against last 100 titles.
- **Rank:** ask the LLM to score candidates 1–10 for "surprising + explainable in 40 s + visual", return JSON ids. Fallback: random among unused.
- Reject banned categories (config `BANNED=["medical advice","investment","election","war casualties", …]`).

## 2.2 Script generation (`script.py`)
Prompt contract — system message:
```
You write 25–45 second YouTube Shorts scripts.
Use ONLY facts in SOURCE_TEXT. If a fact isn't there, don't write it.
Return JSON: {
 "title": "<=70 chars, no clickbait lies",
 "hook": "first sentence, <=14 words, creates curiosity honestly",
 "beats": [{"narration":"...", "visual_query":"2-4 words for stock video", "on_screen_text":""}],
 "outro": "one line, no 'subscribe' spam",
 "description": "2-3 sentences + 'Source: <name>'",
 "tags": ["..."], "sources": ["<url>"]
}
Total narration 70–110 words. Plain language. Vary sentence length.
```
Add an "angle" parameter (rotate: surprising number, myth vs fact, scale comparison, "what if", timeline) so videos don't all look identical — this is your anti-"mass-produced" lever.

## 2.3 Verifier pass
Second LLM call (different provider if available):
```
Given SOURCE_TEXT and SCRIPT, list every claim in SCRIPT not directly supported by SOURCE_TEXT.
Return {"unsupported": ["..."], "verdict": "pass|fail"}
```
`fail` or any unsupported → regenerate (max 3) → else mark topic `rejected`, try next topic (max 3 topics).

## 2.4 Quality gate (`quality.py`) — pure Python, unit-testable
- word count 70–110; hook ≤14 words; title ≤70 chars
- `similarity_max` vs last 60 scripts (`token_set_ratio`) < 70
- no banned words; no all-caps shouting; no URLs in narration
- every beat has `visual_query`
Store `similarity_max` and `verifier_report` on the `scripts` row.

## Tests
- fake LLM returning fixed JSON → gate passes/fails as expected
- duplicate title is skipped
- unsupported claim in verifier output → script rejected
- provider chain falls through when first provider raises

## Definition of done
5 consecutive dry runs give 5 different topics, each with sources stored and verifier `pass`. Read all 5 yourself — if you'd be embarrassed to publish one, tune the prompt.

## Prompt to paste
> Implement Phase 2 from docs/05_PHASE2_CONTENT_ENGINE.md. Use autotube/llm.py from doc 03 (provider chain). Add a `--fake-llm` flag for tests. Everything must work with only free keyless sources plus the LLM chain.
