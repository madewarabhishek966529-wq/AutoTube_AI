"""Phase 3 tests — video engine (doc 06)."""

from autotube.pipeline.validate import validate_video
from autotube.config import Settings


class FakeVideo:
    file_path = None
    duration = None


def test_validate_rejects_missing_file():
    v = FakeVideo()
    v.file_path = "/nonexistent/file.mp4"
    settings = Settings()
    assert validate_video(None, settings, v) is False