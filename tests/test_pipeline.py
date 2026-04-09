"""Tests for the pipeline engine."""

import pytest

from nexus.agents.base import BaseNexusAgent
from nexus.models import AgentResult, BuildSession, Phase, ProjectSpec
from nexus.pipeline.engine import PipelineEngine


class MockAgent(BaseNexusAgent):
    """Simple mock agent for testing."""

    def __init__(self, name: str, should_fail: bool = False):
        self.name = name
        self.description = f"Mock {name}"
        self.emoji = "🧪"
        self._should_fail = should_fail
        super().__init__()

    async def plan(self, session, prior_results):
        return "mock plan"

    async def execute(self, session, prior_results, plan):
        if self._should_fail:
            raise RuntimeError(f"{self.name} failed!")
        return f"{self.name} output", {"key": f"{self.name}_value"}


@pytest.fixture
def session():
    return BuildSession(project=ProjectSpec(name="test", description="test"))


@pytest.mark.asyncio
async def test_single_agent(session):
    engine = PipelineEngine()
    engine.register(MockAgent("solo"))

    result = await engine.execute(session)
    assert result.status.value == "success"
    assert "solo" in result.agent_results
    assert result.agent_results["solo"].success


@pytest.mark.asyncio
async def test_pipeline_order(session):
    engine = PipelineEngine()
    engine.register(MockAgent("a"))
    engine.register(MockAgent("b"), depends_on=["a"])

    result = await engine.execute(session)
    assert result.status.value == "success"
    assert "a" in result.agent_results
    assert "b" in result.agent_results


@pytest.mark.asyncio
async def test_parallel_execution(session):
    engine = PipelineEngine()
    engine.register(MockAgent("root"))
    engine.register(MockAgent("left"), depends_on=["root"])
    engine.register(MockAgent("right"), depends_on=["root"])

    result = await engine.execute(session)
    assert result.status.value == "success"
    assert len(result.agent_results) == 3


@pytest.mark.asyncio
async def test_agent_failure_handled(session):
    engine = PipelineEngine()
    engine.register(MockAgent("fail", should_fail=True))

    result = await engine.execute(session)
    assert "fail" in result.agent_results
    assert result.agent_results["fail"].phase == Phase.ERROR
