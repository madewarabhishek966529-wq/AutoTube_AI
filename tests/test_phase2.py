"""Phase 2 tests — content engine (doc 05)."""

from rapidfuzz import fuzz
from autotube.pipeline.script import _word_count, _narration_words
from autotube.pipeline.quality import check_script, similarity_vs_recent


def test_word_count():
    assert _word_count("hello world") == 2


def test_narration_words():
    data = {
        "hook": "Did you know this?",
        "beats": [{"narration": "Here is the full story about space facts.", "visual_query": "space", "on_screen_text": ""}],
        "outro": "That is all.",
    }
    assert _narration_words(data) == 4 + 8 + 3  # hook + beats + outro


def test_quality_gate_pass():
    # Build a script with 70-110 words
    narration = " ".join(["word"] * 80)
    data = {
        "title": "Amazing Space Fact",
        "hook": "Did you know this surprising fact about space?",
        "beats": [{"narration": narration, "visual_query": "space nebula", "on_screen_text": ""}],
        "outro": "That is all for today.",
    }
    ok, reason = check_script(data)
    assert ok, reason


def test_quality_gate_fail_word_count():
    data = {
        "title": "Short",
        "hook": "Hi.",
        "beats": [{"narration": "Too short.", "visual_query": "x", "on_screen_text": ""}],
        "outro": "Bye.",
    }
    ok, reason = check_script(data)
    assert not ok


def test_similarity_below_threshold():
    title = "Completely Unique Topic About Quantum Physics"
    sim = fuzz.token_set_ratio(title, "Something else entirely different")
    assert sim < 70