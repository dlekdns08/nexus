"""Architect Agent: designs system architecture, file structure, and interfaces."""

from __future__ import annotations

import json
from typing import Any

from nexus.agents.base import BaseNexusAgent
from nexus.models import AgentResult, ArchitectureDesign, BuildSession, FileSpec

SYSTEM = """You are a senior software architect. Given a project specification, design a complete architecture.

You MUST respond with valid JSON matching this exact schema:
{
  "overview": "High-level description of the system",
  "tech_stack": ["list", "of", "technologies"],
  "directory_structure": "text representation of directory tree",
  "files": [
    {
      "path": "relative/path/to/file.py",
      "description": "What this file does",
      "dependencies": ["paths of files this depends on"],
      "interfaces": "Key classes/functions this file exports"
    }
  ],
  "interfaces": "Key interfaces and contracts between components",
  "data_models": "Core data models and their relationships",
  "notes": "Important design decisions and trade-offs"
}

Design for clarity and maintainability. Include __init__.py files, config, models, and tests.
Keep it practical - 5-15 files for a focused project. Every file must have a clear purpose."""


class ArchitectAgent(BaseNexusAgent):
    name = "architect"
    description = "Designs system architecture, file structure, and interfaces"
    emoji = "🏗️"

    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        spec = session.project
        return (
            f"Design architecture for: {spec.name}\n"
            f"Description: {spec.description}\n"
            f"Language: {spec.language}\n"
            f"Features: {', '.join(spec.features) or 'none specified'}\n"
            f"Constraints: {', '.join(spec.constraints) or 'none specified'}"
        )

    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        await self._emit_progress("Analyzing project requirements...", 0.1)

        result = await self.chat_json(
            messages=[{"role": "user", "content": plan}],
            system=SYSTEM,
        )

        await self._emit_progress("Finalizing architecture design...", 0.8)

        design = ArchitectureDesign(**result)
        session.design = design

        artifacts = {"design": design.model_dump()}

        summary = (
            f"## Architecture Design: {session.project.name}\n\n"
            f"{design.overview}\n\n"
            f"### Tech Stack\n{', '.join(design.tech_stack)}\n\n"
            f"### Files ({len(design.files)})\n"
        )
        for f in design.files:
            summary += f"- `{f.path}`: {f.description}\n"

        if design.notes:
            summary += f"\n### Notes\n{design.notes}\n"

        await self._emit_progress("Architecture complete!", 1.0)
        return summary, artifacts
