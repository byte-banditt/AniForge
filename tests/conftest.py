import pytest

from aniforge.app import store


@pytest.fixture(autouse=True)
def no_test_touches_the_real_films(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path / "real_home")
    yield
    assert not (tmp_path / "real_home").exists(), "This test saved into the folder with the user's films."
