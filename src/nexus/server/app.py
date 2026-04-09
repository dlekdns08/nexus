"""FastAPI server for monitoring and triggering Nexus builds."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from nexus.agents import ArchitectAgent, CoderAgent, DocsAgent, ReviewerAgent, TesterAgent
from nexus.event_bus import Event, bus
from nexus.models import BuildSession, BuildStatus, ProjectSpec
from nexus.pipeline.engine import PipelineEngine
from nexus.workspace import WorkspaceManager

# ── State ──

active_sessions: dict[str, BuildSession] = {}
ws_clients: set[WebSocket] = set()


def _create_pipeline() -> PipelineEngine:
    engine = PipelineEngine()
    engine.register(ArchitectAgent(), depends_on=[])
    engine.register(CoderAgent(), depends_on=["architect"])
    engine.register(DocsAgent(), depends_on=["architect"])
    engine.register(TesterAgent(), depends_on=["coder"])
    engine.register(ReviewerAgent(), depends_on=["coder", "tester"])
    return engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Broadcast all events to WebSocket clients
    bus.on("*", _ws_broadcast)
    yield
    for ws in ws_clients.copy():
        await ws.close()


app = FastAPI(
    title="Nexus API",
    version="0.1.0",
    description="Autonomous Software Factory - API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request Models ──

class BuildRequest(BaseModel):
    name: str
    description: str
    language: str = "python"
    features: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


# ── Routes ──

@app.get("/health")
async def health():
    return {"status": "ok", "active_builds": len(active_sessions)}


@app.post("/builds")
async def create_build(req: BuildRequest):
    """Start a new build."""
    spec = ProjectSpec(
        name=req.name,
        description=req.description,
        language=req.language,
        features=req.features,
        constraints=req.constraints,
    )
    session = BuildSession(project=spec)
    active_sessions[session.id] = session

    # Run build in background
    asyncio.create_task(_run_build(session))

    return {
        "session_id": session.id,
        "status": session.status.value,
        "project": spec.model_dump(),
    }


@app.get("/builds")
async def list_builds():
    return {
        sid: {
            "project": s.project.name,
            "status": s.status.value,
            "total_tokens": s.total_tokens,
        }
        for sid, s in active_sessions.items()
    }


@app.get("/builds/{session_id}")
async def get_build(session_id: str):
    session = active_sessions.get(session_id)
    if not session:
        return {"error": "Session not found"}
    return {
        "session_id": session.id,
        "project": session.project.model_dump(),
        "status": session.status.value,
        "code_files": len(session.code_files),
        "test_files": len(session.test_files),
        "review_comments": len(session.review_comments),
        "doc_files": len(session.doc_files),
        "agent_results": {
            name: {"phase": r.phase.value, "tokens": r.tokens_used}
            for name, r in session.agent_results.items()
        },
        "total_tokens": session.total_tokens,
        "duration_ms": session.duration_ms,
    }


@app.get("/builds/{session_id}/files")
async def get_build_files(session_id: str):
    session = active_sessions.get(session_id)
    if not session:
        return {"error": "Session not found"}
    return {
        "code": [{"path": f.path, "lines": f.content.count("\n") + 1} for f in session.code_files],
        "tests": [{"path": f.path, "tests_for": f.tests_for, "test_count": f.test_count} for f in session.test_files],
        "docs": [{"path": f.path, "type": f.doc_type} for f in session.doc_files],
    }


@app.get("/builds/{session_id}/pipeline")
async def get_pipeline(session_id: str):
    engine = _create_pipeline()
    return {"dag": engine.dag_mermaid}


# ── WebSocket ──

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    ws_clients.add(ws)
    try:
        while True:
            data = await ws.receive_text()
            # Clients can request build status
            try:
                msg = json.loads(data)
                if msg.get("type") == "status":
                    sid = msg.get("session_id")
                    if sid in active_sessions:
                        s = active_sessions[sid]
                        await ws.send_json({
                            "type": "status",
                            "session_id": sid,
                            "status": s.status.value,
                        })
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        ws_clients.discard(ws)


# ── Helpers ──

async def _run_build(session: BuildSession) -> None:
    engine = _create_pipeline()
    workspace = WorkspaceManager()

    try:
        session = await engine.execute(session)
        if session.status == BuildStatus.SUCCESS:
            await workspace.write_all(session)
    except Exception as e:
        session.status = BuildStatus.FAILED
        await bus.emit("build.failed", source="server", error=str(e))


async def _ws_broadcast(event: Event) -> None:
    if not ws_clients:
        return
    message = json.dumps({
        "type": "event",
        "event_type": event.event_type,
        "source": event.source,
        "data": {k: str(v) for k, v in event.data.items()},
        "timestamp": event.timestamp.isoformat(),
    })
    dead: set[WebSocket] = set()
    for ws in ws_clients:
        try:
            await ws.send_text(message)
        except Exception:
            dead.add(ws)
    ws_clients -= dead
