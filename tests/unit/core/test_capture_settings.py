"""Capture settings: the auto-enable switch."""

import pytest

from noesis.core import load_environment

pytestmark = pytest.mark.unit


def test_auto_enable_defaults_to_on() -> None:
    assert load_environment().capture.auto_enable is True


def test_auto_enable_can_be_turned_off_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NOESIS_CAPTURE_AUTO_ENABLE", "false")

    assert load_environment().capture.auto_enable is False
