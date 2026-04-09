"""Docs Agent: generates documentation including README, API docs, and guides."""

from __future__ import annotations

from typing import Any

from nexus.agents.base import BaseNexusAgent
from nexus.models import AgentResult, ArchitectureDesign, BuildSession, DocFile

SYSTEM_README = """You are a technical writer. Generate a comprehensive README.md for the project.

Include:
- Project title and description
- Features list
- Quick start / installation instructions
- Usage examples
- Architecture overview
- API reference (brief)
- Configuration options
- License placeholder

Use clean markdown formatting. Be concise but thorough.
Respond ONLY with the markdown content, no fences."""

SYSTEM_API = """You are a technical writer. Generate API documentation for the given source code.

Document all public classes, functions, and their parameters.
Use markdown with proper headings and code examples.
Respond ONLY with the markdown content, no fences."""


class DocsAgent(BaseNexusAgent):
    name = "docs"
    description = "Generates README, API docs, and usage guides"
    emoji = "📝"

    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        docs_to_generate = ["README.md"]
        architect = prior_results.get("architect")
        if architect and architect.artifacts.get("design"):
            docs_to_generate.append("docs/architecture.md")
            docs_to_generate.append("docs/api.md")

        return f"Generate {len(docs_to_generate)} documentation files:\n" + "\n".join(
            f"- {d}" for d in docs_to_generate
        )

    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        doc_files: list[DocFile] = []
        architect = prior_results.get("architect")
        design = None
        if architect and architect.artifacts.get("design"):
            design = ArchitectureDesign(**architect.artifacts["design"])

        # 1. README
        await self._emit_progress("Writing README.md...", 0.1)
        readme = await self._generate_readme(session, design)
        doc_files.append(DocFile(path="README.md", content=readme, doc_type="readme"))

        # 2. Architecture doc
        if design:
            await self._emit_progress("Writing architecture docs...", 0.4)
            arch_doc = self._generate_arch_doc(session, design)
            doc_files.append(
                DocFile(path="docs/architecture.md", content=arch_doc, doc_type="architecture")
            )

            # 3. API reference
            await self._emit_progress("Writing API reference...", 0.7)
            api_doc = await self._generate_api_doc(session, design, prior_results)
            doc_files.append(
                DocFile(path="docs/api.md", content=api_doc, doc_type="api")
            )

        session.doc_files = doc_files
        artifacts = {"doc_files": [f.model_dump() for f in doc_files]}

        summary = f"## Generated {len(doc_files)} docs\n\n"
        for df in doc_files:
            lines = df.content.count("\n") + 1
            summary += f"- `{df.path}` ({lines} lines)\n"

        await self._emit_progress("Documentation complete!", 1.0)
        return summary, artifacts

    async def _generate_readme(
        self, session: BuildSession, design: ArchitectureDesign | None
    ) -> str:
        context = (
            f"Project: {session.project.name}\n"
            f"Description: {session.project.description}\n"
            f"Language: {session.project.language}\n"
            f"Features: {', '.join(session.project.features)}\n"
        )
        if design:
            context += (
                f"\nArchitecture overview: {design.overview}\n"
                f"Tech stack: {', '.join(design.tech_stack)}\n"
                f"Directory structure:\n{design.directory_structure}\n"
            )

        return await self.chat(
            messages=[{"role": "user", "content": context}],
            system=SYSTEM_README,
        )

    def _generate_arch_doc(
        self, session: BuildSession, design: ArchitectureDesign
    ) -> str:
        """Generate architecture doc directly from the design (no LLM needed)."""
        doc = f"# {session.project.name} - Architecture\n\n"
        doc += f"## Overview\n\n{design.overview}\n\n"
        doc += f"## Tech Stack\n\n"
        for tech in design.tech_stack:
            doc += f"- {tech}\n"
        doc += f"\n## Directory Structure\n\n```\n{design.directory_structure}\n```\n\n"
        doc += f"## Components\n\n"
        for f in design.files:
            doc += f"### `{f.path}`\n\n{f.description}\n\n"
            if f.interfaces:
                doc += f"**Exports:** {f.interfaces}\n\n"
            if f.dependencies:
                doc += f"**Dependencies:** {', '.join(f.dependencies)}\n\n"
        if design.data_models:
            doc += f"## Data Models\n\n{design.data_models}\n\n"
        if design.interfaces:
            doc += f"## Interfaces\n\n{design.interfaces}\n\n"
        if design.notes:
            doc += f"## Design Notes\n\n{design.notes}\n"
        return doc

    async def _generate_api_doc(
        self,
        session: BuildSession,
        design: ArchitectureDesign,
        prior_results: dict[str, AgentResult],
    ) -> str:
        coder = prior_results.get("coder")
        code_summary = ""
        if coder and coder.artifacts.get("code_files"):
            for f in coder.artifacts["code_files"][:5]:  # Limit to avoid token overflow
                code_summary += f"\n### {f['path']}\n```\n{f['content'][:2000]}\n```\n"

        prompt = (
            f"Project: {session.project.name}\n"
            f"Generate API documentation for:\n{code_summary}"
        )

        return await self.chat(
            messages=[{"role": "user", "content": prompt}],
            system=SYSTEM_API,
        )
