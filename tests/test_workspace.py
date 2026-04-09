"""Tests for the workspace manager."""

import tempfile
from pathlib import Path

import pytest

from nexus.models import BuildSession, CodeFile, DocFile, ProjectSpec, TestFile
from nexus.workspace.manager import WorkspaceManager


@pytest.fixture
def workspace():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield WorkspaceManager(base_dir=Path(tmpdir))


@pytest.fixture
def session():
    return BuildSession(project=ProjectSpec(name="testproject", description="A test"))


@pytest.mark.asyncio
async def test_initialize(workspace, session):
    path = await workspace.initialize(session)
    assert path.exists()
    assert path.name == "testproject"


@pytest.mark.asyncio
async def test_write_code(workspace, session):
    await workspace.initialize(session)
    files = [
        CodeFile(path="src/main.py", content="print('hello')"),
        CodeFile(path="src/utils.py", content="# utils"),
    ]
    written = await workspace.write_code(session, files)
    assert len(written) == 2
    for w in written:
        assert Path(w).exists()


@pytest.mark.asyncio
async def test_write_tests(workspace, session):
    await workspace.initialize(session)
    files = [TestFile(path="tests/test_main.py", content="def test_it(): pass", tests_for="src/main.py")]
    written = await workspace.write_tests(session, files)
    assert len(written) == 1


@pytest.mark.asyncio
async def test_write_docs(workspace, session):
    await workspace.initialize(session)
    files = [DocFile(path="README.md", content="# Hello")]
    written = await workspace.write_docs(session, files)
    assert len(written) == 1


@pytest.mark.asyncio
async def test_write_all(workspace, session):
    session.code_files = [CodeFile(path="app.py", content="# app")]
    session.test_files = [TestFile(path="test_app.py", content="# test", tests_for="app.py")]
    session.doc_files = [DocFile(path="README.md", content="# readme")]

    result = await workspace.write_all(session)
    assert "code" in result
    assert "tests" in result
    assert "docs" in result


def test_get_tree(workspace, session):
    project_dir = workspace.project_dir(session)
    project_dir.mkdir(parents=True)
    (project_dir / "main.py").write_text("# main")
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_main.py").write_text("# test")

    tree = workspace.get_tree(session)
    assert "main.py" in tree
    assert "tests" in tree
