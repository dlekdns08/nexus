"""Tests for the event bus."""

import pytest

from nexus.event_bus import EventBus


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.mark.asyncio
async def test_basic_pub_sub(event_bus):
    received = []

    async def handler(event):
        received.append(event.event_type)

    event_bus.on("test.event", handler)
    await event_bus.emit("test.event", source="test")
    assert received == ["test.event"]


@pytest.mark.asyncio
async def test_wildcard_handler(event_bus):
    received = []

    async def handler(event):
        received.append(event.event_type)

    event_bus.on("*", handler)
    await event_bus.emit("agent.started", source="test")
    await event_bus.emit("build.done", source="test")
    assert len(received) == 2


@pytest.mark.asyncio
async def test_prefix_wildcard(event_bus):
    received = []

    async def handler(event):
        received.append(event.event_type)

    event_bus.on("agent.*", handler)
    await event_bus.emit("agent.started", source="a")
    await event_bus.emit("agent.done", source="a")
    await event_bus.emit("build.started", source="b")
    assert received == ["agent.started", "agent.done"]


@pytest.mark.asyncio
async def test_unsubscribe(event_bus):
    received = []

    async def handler(event):
        received.append(1)

    event_bus.on("e", handler)
    event_bus.off("e", handler)
    await event_bus.emit("e", source="test")
    assert received == []


@pytest.mark.asyncio
async def test_history(event_bus):
    await event_bus.emit("a", source="s1")
    await event_bus.emit("b", source="s2")
    assert len(event_bus.history) == 2
    assert event_bus.history[0].event_type == "a"


@pytest.mark.asyncio
async def test_recent_filter(event_bus):
    await event_bus.emit("a", source="s1")
    await event_bus.emit("b", source="s2")
    await event_bus.emit("c", source="s1")

    recent = event_bus.recent(n=10, source="s1")
    assert len(recent) == 2
    assert all(e.source == "s1" for e in recent)
