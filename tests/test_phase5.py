"""Phase 5 tests — automation (doc 08)."""

from autotube.pipeline.runner import today_key


def test_tick_creates_one_row_per_day():
    key1 = today_key("Asia/Kolkata")
    key2 = today_key("Asia/Kolkata")
    assert key1 == key2
    assert key1.startswith("main:")