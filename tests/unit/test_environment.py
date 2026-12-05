import pytest

from config import configuration


def test_media_isolation(tmp_path):
    cfg = configuration("test", {"DATABASE": tmp_path / "test.db"})
    assert cfg["MEDIA_ROOT"] == tmp_path / "media" / "test"
    assert cfg["BODY_LIMIT"] == 128 * 1024
    with pytest.raises(ValueError):
        configuration("test", {"DATABASE": tmp_path / "test.db", "MEDIA_ROOT": tmp_path / "media/demo"})
