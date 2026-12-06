"""Regression tests for backward-compatible native song metadata."""
import pytest


@pytest.mark.parametrize("filename, content", [
    (None, None),
    ("metadata.ini", "[SONG]\ntitle=Legacy sample\n"),
    ("metadata.txt", "gain=0.8\n"),
])
def test_missing_bpm_uses_catalog_default(audio_module, tmp_path, filename, content):
    if filename:
        (tmp_path / filename).write_text(content)
    result = audio_module._load_song_playback_metadata(tmp_path)
    assert result["bpm"] == 120.0
    assert 60.0 / result["bpm"] == 0.5


@pytest.mark.parametrize("filename, content", [
    ("metadata.ini", "[SONG]\nbpm=87.5\n"),
    ("metadata.txt", "bpm=87.5\n"),
])
def test_explicit_positive_bpm_is_preserved(audio_module, tmp_path, filename, content):
    (tmp_path / filename).write_text(content)
    assert audio_module._load_song_playback_metadata(tmp_path)["bpm"] == 87.5


@pytest.mark.parametrize("filename, prefix", [
    ("metadata.ini", "[SONG]\n"),
    ("metadata.txt", ""),
])
@pytest.mark.parametrize("bpm", ["0", "-1", "nan", "inf", "-inf", "invalid"])
def test_invalid_explicit_bpm_rejected(audio_module, tmp_path, filename, prefix, bpm):
    (tmp_path / filename).write_text(prefix + f"bpm={bpm}\n")
    with pytest.raises(ValueError):
        audio_module._load_song_playback_metadata(tmp_path)
