import pytest
from artstudio import config


@pytest.fixture
def studio(tmp_path, monkeypatch):
    """A studio whose jobs, cache, logs and packages live in a temporary folder."""
    for name in ("WORKSPACE", "OUTPUT", "LOGS"):
        monkeypatch.setattr(config, name, tmp_path / name.capitalize())
    return tmp_path
