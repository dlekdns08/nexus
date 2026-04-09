"""DAG-based scheduler: topological sort -> parallel waves of agent execution."""

from __future__ import annotations

from typing import Any

import networkx as nx


class DAGScheduler:
    """Schedules agent tasks based on dependency DAG.

    Produces execution 'waves' - groups of tasks that can run in parallel.
    """

    def __init__(self) -> None:
        self._graph = nx.DiGraph()

    def add_task(self, name: str, depends_on: list[str] | None = None, **meta: Any) -> None:
        self._graph.add_node(name, **meta)
        for dep in depends_on or []:
            if dep not in self._graph:
                self._graph.add_node(dep)
            self._graph.add_edge(dep, name)

    def validate(self) -> bool:
        """Check for cycles."""
        return nx.is_directed_acyclic_graph(self._graph)

    def get_waves(self) -> list[list[str]]:
        """Return tasks grouped into parallel execution waves."""
        if not self.validate():
            raise ValueError("Dependency graph has cycles")

        waves: list[list[str]] = []
        remaining = set(self._graph.nodes)
        completed: set[str] = set()

        while remaining:
            # Find all tasks whose dependencies are satisfied
            ready = [
                n for n in remaining
                if all(pred in completed for pred in self._graph.predecessors(n))
            ]
            if not ready:
                raise ValueError(f"Deadlock: cannot schedule {remaining}")
            waves.append(sorted(ready))
            completed.update(ready)
            remaining -= set(ready)

        return waves

    def get_dependencies(self, task: str) -> list[str]:
        return list(self._graph.predecessors(task))

    def get_dependents(self, task: str) -> list[str]:
        return list(self._graph.successors(task))

    @property
    def tasks(self) -> list[str]:
        return list(self._graph.nodes)

    def to_mermaid(self) -> str:
        """Export as Mermaid diagram for visualization."""
        lines = ["graph TD"]
        for src, dst in self._graph.edges:
            lines.append(f"    {src} --> {dst}")
        return "\n".join(lines)
