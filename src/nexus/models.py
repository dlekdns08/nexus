"""Core data models for the Nexus pipeline."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────────

class Phase(str, Enum):
    IDLE = "idle"
    PLANNING = "planning"
    EXECUTING = "executing"
    REFLECTING = "reflecting"
    DONE = "done"
    ERROR = "error"


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class BuildStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ── Messages & Events ─────────────────────────────────────────────────────

class Event(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    event_type: str
    source: str
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)


# ── Project Spec ───────────────────────────────────────────────────────────

class ProjectSpec(BaseModel):
    """User's description of the project to build."""
    name: str
    description: str
    language: str = "python"
    features: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Architecture Design ───────────────────────────────────────────────────

class FileSpec(BaseModel):
    """Specification for a single file to be generated."""
    path: str
    description: str
    dependencies: list[str] = Field(default_factory=list)
    interfaces: str = ""


class ArchitectureDesign(BaseModel):
    """Output of the Architect agent."""
    overview: str
    tech_stack: list[str] = Field(default_factory=list)
    directory_structure: str = ""
    files: list[FileSpec] = Field(default_factory=list)
    interfaces: str = ""
    data_models: str = ""
    notes: str = ""


# ── Code Artifacts ─────────────────────────────────────────────────────────

class CodeFile(BaseModel):
    """A generated source code file."""
    path: str
    content: str
    language: str = "python"
    description: str = ""


class TestFile(BaseModel):
    """A generated test file."""
    path: str
    content: str
    tests_for: str  # path of the file being tested
    test_count: int = 0


class ReviewComment(BaseModel):
    """A code review comment."""
    file_path: str
    line: int | None = None
    severity: Severity
    category: str
    message: str
    suggestion: str = ""


class DocFile(BaseModel):
    """A generated documentation file."""
    path: str
    content: str
    doc_type: str = "markdown"


# ── Agent Results ──────────────────────────────────────────────────────────

class AgentResult(BaseModel):
    """Result from any agent's execution."""
    agent_name: str
    phase: Phase
    output: str = ""
    artifacts: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    tokens_used: int = 0
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.phase == Phase.DONE and self.error is None


# ── Build Session ──────────────────────────────────────────────────────────

class BuildSession(BaseModel):
    """A complete build session tracking all agent work."""
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    project: ProjectSpec
    status: BuildStatus = BuildStatus.PENDING
    design: ArchitectureDesign | None = None
    code_files: list[CodeFile] = Field(default_factory=list)
    test_files: list[TestFile] = Field(default_factory=list)
    review_comments: list[ReviewComment] = Field(default_factory=list)
    doc_files: list[DocFile] = Field(default_factory=list)
    agent_results: dict[str, AgentResult] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    total_tokens: int = 0

    @property
    def duration_ms(self) -> float:
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds() * 1000
        return 0.0
