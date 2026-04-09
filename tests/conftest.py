"""Shared test fixtures."""

import pytest

from nexus.event_bus import bus


@pytest.fixture(autouse=True)
def _reset_bus():
    bus.clear()
    yield
    bus.clear()
