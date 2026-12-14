"""Window colours for the theme: Windows' app mode and the title bar (ADR 0028)."""

import winreg

import pytest

from app.domain.settings import Theme
from app.infrastructure import window_theme


@pytest.mark.parametrize("system_dark", [False, True])
def test_a_chosen_theme_ignores_the_system(
    monkeypatch: pytest.MonkeyPatch, system_dark: bool
) -> None:
    monkeypatch.setattr(window_theme, "system_is_dark", lambda: system_dark)
    assert window_theme.is_dark(Theme.LIGHT) is False
    assert window_theme.is_dark(Theme.DARK) is True
    assert window_theme.is_dark(Theme.SYSTEM) is system_dark


def test_without_the_app_mode_value_it_is_light(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "OpenKey", missing)
    assert window_theme.system_is_dark() is False


def test_a_title_bar_that_cannot_be_set_is_only_logged(caplog: pytest.LogCaptureFixture) -> None:
    window_theme.set_title_bar(0, True)  # no such window
    assert "could not set the title bar" in caplog.text
