"""Workspace manager: writes generated code/tests/docs to the output directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import aiofiles

from nexus.config import settings
from nexus.event_bus import bus
from nexus.models import BuildSession, CodeFile, DocFile, TestFile


class WorkspaceManager:
    """Manages the output workspace directory for a build session."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or settings.output_dir

    def project_dir(self, session: BuildSession) -> Path:
        return self.base_dir / session.project.name

    async def initialize(self, session: BuildSession) -> Path:
        """Create the project directory structure."""
        project_dir = self.project_dir(session)
        project_dir.mkdir(parents=True, exist_ok=True)
        await bus.emit(
            "workspace.initialized",
            source="workspace",
            path=str(project_dir),
        )
        return project_dir

    async def write_code(self, session: BuildSession, files: list[CodeFile]) -> list[str]:
        """Write generated code files to disk."""
        written = []
        project_dir = self.project_dir(session)
        for f in files:
            path = project_dir / f.path
            path.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(path, "w") as fh:
                await fh.write(f.content)
            written.append(str(path))
            await bus.emit(
                "workspace.file_written",
                source="workspace",
                file_path=f.path,
                file_type="code",
                size=len(f.content),
            )
        return written

    async def write_tests(self, session: BuildSession, files: list[TestFile]) -> list[str]:
        written = []
        project_dir = self.project_dir(session)
        for f in files:
            path = project_dir / f.path
            path.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(path, "w") as fh:
                await fh.write(f.content)
            written.append(str(path))
            await bus.emit(
                "workspace.file_written",
                source="workspace",
                file_path=f.path,
                file_type="test",
                size=len(f.content),
            )
        return written

    async def write_docs(self, session: BuildSession, files: list[DocFile]) -> list[str]:
        written = []
        project_dir = self.project_dir(session)
        for f in files:
            path = project_dir / f.path
            path.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(path, "w") as fh:
                await fh.write(f.content)
            written.append(str(path))
            await bus.emit(
                "workspace.file_written",
                source="workspace",
                file_path=f.path,
                file_type="doc",
                size=len(f.content),
            )
        return written

    async def write_all(self, session: BuildSession) -> dict[str, list[str]]:
        """Write all artifacts from a completed build session."""
        await self.initialize(session)
        result: dict[str, list[str]] = {}
        if session.code_files:
            result["code"] = await self.write_code(session, session.code_files)
        if session.test_files:
            result["tests"] = await self.write_tests(session, session.test_files)
        if session.doc_files:
            result["docs"] = await self.write_docs(session, session.doc_files)

        total = sum(len(v) for v in result.values())
        await bus.emit(
            "workspace.completed",
            source="workspace",
            total_files=total,
            breakdown=result,
        )
        return result

    def get_tree(self, session: BuildSession) -> str:
        """Return a text tree representation of the project directory."""
        project_dir = self.project_dir(session)
        if not project_dir.exists():
            return "(empty)"
        return _tree(project_dir, prefix="")


def _tree(path: Path, prefix: str = "", is_last: bool = True) -> str:
    """Generate a text tree of a directory."""
    lines: list[str] = []
    connector = "└── " if is_last else "├── "
    lines.append(f"{prefix}{connector}{path.name}")

    if path.is_dir():
        children = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name))
        children = [c for c in children if not c.name.startswith(".")]
        new_prefix = prefix + ("    " if is_last else "│   ")
        for i, child in enumerate(children):
            lines.append(_tree(child, new_prefix, i == len(children) - 1))

    return "\n".join(lines)
