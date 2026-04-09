"""Base agent with Plan -> Execute -> Reflect lifecycle and Claude integration."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

import anthropic

from nexus.config import settings
from nexus.event_bus import bus
from nexus.models import AgentResult, BuildSession, Phase


class BaseNexusAgent(ABC):
    """Abstract base agent for the Nexus software factory."""

    name: str
    description: str
    emoji: str = "🤖"

    def __init__(self) -> None:
        self._client: anthropic.AsyncAnthropic | None = None
        self._total_tokens = 0

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(
                api_key=settings.anthropic_api_key or None
            )
        return self._client

    async def run(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> AgentResult:
        """Execute the full lifecycle: plan -> execute -> reflect."""
        self._total_tokens = 0

        try:
            # Plan
            await self._emit_phase(Phase.PLANNING)
            plan = await self.plan(session, prior_results)

            # Execute
            await self._emit_phase(Phase.EXECUTING)
            output, artifacts = await self.execute(session, prior_results, plan)

            # Reflect
            await self._emit_phase(Phase.REFLECTING)
            output = await self.reflect(session, output, artifacts)

            await self._emit_phase(Phase.DONE)
            return AgentResult(
                agent_name=self.name,
                phase=Phase.DONE,
                output=output,
                artifacts=artifacts,
                tokens_used=self._total_tokens,
            )

        except Exception as e:
            await self._emit_phase(Phase.ERROR, error=str(e))
            return AgentResult(
                agent_name=self.name,
                phase=Phase.ERROR,
                error=str(e),
                tokens_used=self._total_tokens,
            )

    @abstractmethod
    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        """Create execution strategy."""
        ...

    @abstractmethod
    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        """Perform the work. Returns (output_text, artifacts_dict)."""
        ...

    async def reflect(
        self, session: BuildSession, output: str, artifacts: dict[str, Any]
    ) -> str:
        """Review and improve output. Override for custom reflection."""
        return output

    async def chat(
        self, messages: list[dict[str, str]], system: str = ""
    ) -> str:
        """Send messages to Claude and return the response text."""
        response = await self.client.messages.create(
            model=settings.model,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
            system=system,
            messages=messages,
        )
        self._total_tokens += response.usage.input_tokens + response.usage.output_tokens
        return response.content[0].text

    async def chat_json(
        self, messages: list[dict[str, str]], system: str = ""
    ) -> dict[str, Any]:
        """Chat expecting JSON response."""
        system_with_json = system + "\n\nRespond ONLY with valid JSON. No markdown fences."
        text = await self.chat(messages, system=system_with_json)
        # Strip any markdown fences if present
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[: text.rfind("```")]
        return json.loads(text.strip())

    async def _emit_phase(self, phase: Phase, **extra: Any) -> None:
        await bus.emit(
            f"agent.phase",
            source=self.name,
            agent=self.name,
            phase=phase.value,
            emoji=self.emoji,
            **extra,
        )

    async def _emit_progress(self, message: str, progress: float = 0.0) -> None:
        await bus.emit(
            "agent.progress",
            source=self.name,
            agent=self.name,
            message=message,
            progress=progress,
            emoji=self.emoji,
        )
