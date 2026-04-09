"""Tests for the DAG scheduler."""

import pytest

from nexus.pipeline.scheduler import DAGScheduler


@pytest.fixture
def scheduler():
    return DAGScheduler()


def test_simple_linear(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b", depends_on=["a"])
    scheduler.add_task("c", depends_on=["b"])

    waves = scheduler.get_waves()
    assert waves == [["a"], ["b"], ["c"]]


def test_parallel_tasks(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b", depends_on=["a"])
    scheduler.add_task("c", depends_on=["a"])

    waves = scheduler.get_waves()
    assert waves[0] == ["a"]
    assert sorted(waves[1]) == ["b", "c"]


def test_nexus_pipeline(scheduler):
    """Test the actual Nexus pipeline structure."""
    scheduler.add_task("architect")
    scheduler.add_task("coder", depends_on=["architect"])
    scheduler.add_task("docs", depends_on=["architect"])
    scheduler.add_task("tester", depends_on=["coder"])
    scheduler.add_task("reviewer", depends_on=["coder", "tester"])

    waves = scheduler.get_waves()
    assert waves[0] == ["architect"]
    assert sorted(waves[1]) == ["coder", "docs"]
    assert waves[2] == ["tester"]
    assert waves[3] == ["reviewer"]


def test_cycle_detection(scheduler):
    scheduler.add_task("a", depends_on=["b"])
    scheduler.add_task("b", depends_on=["a"])

    assert scheduler.validate() is False
    with pytest.raises(ValueError, match="cycles"):
        scheduler.get_waves()


def test_no_dependencies(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b")
    scheduler.add_task("c")

    waves = scheduler.get_waves()
    assert len(waves) == 1
    assert sorted(waves[0]) == ["a", "b", "c"]


def test_mermaid_export(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b", depends_on=["a"])

    mermaid = scheduler.to_mermaid()
    assert "graph TD" in mermaid
    assert "a --> b" in mermaid


def test_get_dependencies(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b", depends_on=["a"])
    scheduler.add_task("c", depends_on=["a", "b"])

    assert scheduler.get_dependencies("c") == ["a", "b"] or set(scheduler.get_dependencies("c")) == {"a", "b"}
    assert scheduler.get_dependencies("a") == []


def test_get_dependents(scheduler):
    scheduler.add_task("a")
    scheduler.add_task("b", depends_on=["a"])
    scheduler.add_task("c", depends_on=["a"])

    deps = scheduler.get_dependents("a")
    assert set(deps) == {"b", "c"}
