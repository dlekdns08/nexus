"""Coder Agent: generates source code based on the architect's design."""

from __future__ import annotations

import asyncio
from typing import Any

from nexus.agents.base import BaseNexusAgent
from nexus.models import AgentResult, ArchitectureDesign, BuildSession, CodeFile

SYSTEM = """You are an expert software engineer. Given a file specification and project context,
write production-quality code.

Rules:
- Write clean, well-structured code with proper error handling
- Follow language idioms and best practices
- Include type hints (Python) or equivalent
- Add brief docstrings for public functions/classes
- Respond ONLY with the raw source code, no markdown fences or explanations
- If it's a Python __init__.py, include proper exports"""


class CoderAgent(BaseNexusAgent):
    name = "coder"
    description = "Generates production-quality source code"
    emoji = "⚡"

    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        architect_result = prior_results.get("architect")
        if not architect_result or not architect_result.artifacts.get("design"):
            return "No architecture design available. Generate basic code structure."

        design = ArchitectureDesign(**architect_result.artifacts["design"])
        file_list = "\n".join(f"- {f.path}: {f.description}" for f in design.files)
        return (
            f"Generate code for {len(design.files)} files.\n"
            f"Project: {session.project.name}\n"
            f"Overview: {design.overview}\n\n"
            f"Files:\n{file_list}\n\n"
            f"Interfaces:\n{design.interfaces}\n\n"
            f"Data Models:\n{design.data_models}"
        )

    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        architect_result = prior_results.get("architect")
        if not architect_result or not architect_result.artifacts.get("design"):
            return "No architecture to implement.", {}

        design = ArchitectureDesign(**architect_result.artifacts["design"])
        files = design.files
        total = len(files)
        code_files: list[CodeFile] = []

        # Generate files in batches of 3 for controlled parallelism
        batch_size = 3
        for batch_start in range(0, total, batch_size):
            batch = files[batch_start : batch_start + batch_size]
            progress = batch_start / total

            await self._emit_progress(
                f"Generating {batch_start + 1}-{min(batch_start + len(batch), total)}/{total}...",
                progress,
            )

            tasks = [
                self._generate_file(f, design, session)
                for f in batch
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for file_spec, result in zip(batch, results):
                if isinstance(result, Exception):
                    code_files.append(
                        CodeFile(
                            path=file_spec.path,
                            content=f"# ERROR: Failed to generate: {result}",
                            description=file_spec.description,
                        )
                    )
                else:
                    code_files.append(result)

        session.code_files = code_files
        artifacts = {"code_files": [f.model_dump() for f in code_files]}

        summary = f"## Generated {len(code_files)} files\n\n"
        for cf in code_files:
            lines = cf.content.count("\n") + 1
            summary += f"- `{cf.path}` ({lines} lines)\n"

        await self._emit_progress("Code generation complete!", 1.0)
        return summary, artifacts

    async def _generate_file(
        self, file_spec: Any, design: ArchitectureDesign, session: BuildSession
    ) -> CodeFile:
        """Generate a single file."""
        # Build context from other file specs
        deps_info = ""
        for dep_path in file_spec.dependencies:
            dep = next((f for f in design.files if f.path == dep_path), None)
            if dep:
                deps_info += f"\n- {dep.path}: {dep.description}\n  Exports: {dep.interfaces}\n"

        prompt = (
            f"Project: {session.project.name} - {session.project.description}\n"
            f"Language: {session.project.language}\n\n"
            f"File: {file_spec.path}\n"
            f"Purpose: {file_spec.description}\n"
            f"Exports: {file_spec.interfaces}\n\n"
            f"Dependencies:\n{deps_info or 'None'}\n\n"
            f"Full project context:\n"
            f"Data Models: {design.data_models}\n"
            f"Interfaces: {design.interfaces}\n\n"
            f"Write the complete source code for this file."
        )

        code = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            system=SYSTEM,
        )

        # Clean markdown fences if present
        code = code.strip()
        if code.startswith("```"):
            code = code.split("\n", 1)[1] if "\n" in code else code[3:]
        if code.endswith("```"):
            code = code[: code.rfind("```")].rstrip()

        return CodeFile(
            path=file_spec.path,
            content=code,
            language=session.project.language,
            description=file_spec.description,
        )
