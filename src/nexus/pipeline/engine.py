"""Pipeline engine: executes agent waves with real-time event streaming."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

from nexus.event_bus import bus
from nexus.models import AgentResult, BuildSession, BuildStatus, Phase
from nexus.pipeline.scheduler import DAGScheduler

if TYPE_CHECKING:
    from nexus.agents.base import BaseNexusAgent


class PipelineEngine:
    """Executes the agent pipeline following DAG schedule with real-time events."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseNexusAgent] = {}
        self._scheduler = DAGScheduler()
        self._results: dict[str, AgentResult] = {}

    def register(
        self, agent: BaseNexusAgent, depends_on: list[str] | None = None
    ) -> None:
        self._agents[agent.name] = agent
        self._scheduler.add_task(agent.name, depends_on=depends_on)

    @property
    def dag_mermaid(self) -> str:
        return self._scheduler.to_mermaid()

    async def execute(self, session: BuildSession) -> BuildSession:
        """Run the full pipeline for a build session."""
        session.status = BuildStatus.RUNNING
        session.started_at = datetime.now()
        await bus.emit("build.started", source="engine", session_id=session.id)

        try:
            waves = self._scheduler.get_waves()
            total_waves = len(waves)

            await bus.emit(
                "build.planned",
                source="engine",
                waves=[[t for t in w] for w in waves],
                total_waves=total_waves,
                dag=self._scheduler.to_mermaid(),
            )

            for wave_idx, wave in enumerate(waves):
                await bus.emit(
                    "wave.started",
                    source="engine",
                    wave=wave_idx + 1,
                    total=total_waves,
                    agents=wave,
                )

                # Run all agents in this wave concurrently
                tasks = [
                    self._run_agent(self._agents[name], session)
                    for name in wave
                    if name in self._agents
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                # Process results
                for name, result in zip(wave, results):
                    if isinstance(result, Exception):
                        agent_result = AgentResult(
                            agent_name=name,
                            phase=Phase.ERROR,
                            error=str(result),
                        )
                    else:
                        agent_result = result

                    self._results[name] = agent_result
                    session.agent_results[name] = agent_result
                    session.total_tokens += agent_result.tokens_used

                await bus.emit(
                    "wave.completed",
                    source="engine",
                    wave=wave_idx + 1,
                    total=total_waves,
                )

                # Check for failures
                failed = [
                    n for n in wave
                    if n in self._results and not self._results[n].success
                ]
                if failed:
                    await bus.emit(
                        "build.warning",
                        source="engine",
                        message=f"Agents failed in wave {wave_idx + 1}: {failed}",
                    )

            session.status = BuildStatus.SUCCESS
            session.completed_at = datetime.now()
            await bus.emit(
                "build.completed",
                source="engine",
                session_id=session.id,
                duration_ms=session.duration_ms,
                total_tokens=session.total_tokens,
            )

        except Exception as e:
            session.status = BuildStatus.FAILED
            session.completed_at = datetime.now()
            await bus.emit(
                "build.failed", source="engine", session_id=session.id, error=str(e)
            )

        return session

    async def _run_agent(
        self, agent: BaseNexusAgent, session: BuildSession
    ) -> AgentResult:
        """Run a single agent with event broadcasting."""
        start = time.perf_counter()

        await bus.emit(
            "agent.started", source=agent.name, agent=agent.name
        )

        try:
            result = await agent.run(session, self._results)

            result.duration_ms = (time.perf_counter() - start) * 1000

            await bus.emit(
                "agent.completed",
                source=agent.name,
                agent=agent.name,
                duration_ms=result.duration_ms,
                tokens=result.tokens_used,
            )
            return result

        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            await bus.emit(
                "agent.failed",
                source=agent.name,
                agent=agent.name,
                error=str(e),
            )
            return AgentResult(
                agent_name=agent.name,
                phase=Phase.ERROR,
                error=str(e),
                duration_ms=duration,
            )

    def get_result(self, agent_name: str) -> AgentResult | None:
        return self._results.get(agent_name)
