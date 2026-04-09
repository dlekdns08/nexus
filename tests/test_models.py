"""Tests for core data models."""

from nexus.models import (
    AgentResult,
    ArchitectureDesign,
    BuildSession,
    BuildStatus,
    CodeFile,
    DocFile,
    FileSpec,
    Phase,
    ProjectSpec,
    ReviewComment,
    Severity,
    TestFile,
)


def test_project_spec():
    spec = ProjectSpec(name="test", description="A test project")
    assert spec.name == "test"
    assert spec.language == "python"
    assert spec.features == []


def test_file_spec():
    fs = FileSpec(path="main.py", description="Entry point")
    assert fs.path == "main.py"
    assert fs.dependencies == []


def test_architecture_design():
    design = ArchitectureDesign(
        overview="Simple app",
        tech_stack=["python", "fastapi"],
        files=[FileSpec(path="app.py", description="Server")],
    )
    assert len(design.files) == 1
    assert "python" in design.tech_stack


def test_code_file():
    cf = CodeFile(path="app.py", content="print('hello')")
    assert cf.language == "python"


def test_test_file():
    tf = TestFile(path="test_app.py", content="def test_it(): pass", tests_for="app.py", test_count=1)
    assert tf.test_count == 1


def test_review_comment():
    rc = ReviewComment(
        file_path="app.py", severity=Severity.WARNING, category="quality", message="Needs docs"
    )
    assert rc.severity == Severity.WARNING


def test_doc_file():
    df = DocFile(path="README.md", content="# Hello")
    assert df.doc_type == "markdown"


def test_agent_result_success():
    r = AgentResult(agent_name="test", phase=Phase.DONE)
    assert r.success is True


def test_agent_result_error():
    r = AgentResult(agent_name="test", phase=Phase.ERROR, error="boom")
    assert r.success is False


def test_build_session():
    spec = ProjectSpec(name="proj", description="desc")
    session = BuildSession(project=spec)
    assert session.status == BuildStatus.PENDING
    assert session.id
    assert session.duration_ms == 0.0
