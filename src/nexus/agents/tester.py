"""Tester Agent: generates comprehensive tests for the generated code."""

from __future__ import annotations

import asyncio
from typing import Any

from nexus.agents.base import BaseNexusAgent
from nexus.models import AgentResult, BuildSession, CodeFile, TestFile

SYSTEM = """You are an expert test engineer. Write comprehensive tests for the given source code.

Rules:
- Use pytest for Python projects
- Cover happy paths, edge cases, and error conditions
- Use descriptive test function names
- Add brief comments explaining what each test verifies
- Include necessary imports and fixtures
- Respond ONLY with the raw test code, no markdown fences
- Tests should be runnable without external dependencies when possible"""


class TesterAgent(BaseNexusAgent):
    name = "tester"
    description = "Generates comprehensive test suites"
    emoji = "🧪"

    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        coder_result = prior_results.get("coder")
        if not coder_result or not coder_result.artifacts.get("code_files"):
            return "No code available to test."

        code_files = [CodeFile(**f) for f in coder_result.artifacts["code_files"]]
        testable = [f for f in code_files if self._is_testable(f)]

        return (
            f"Generate tests for {len(testable)} source files.\n"
            + "\n".join(f"- {f.path}: {f.description}" for f in testable)
        )

    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        coder_result = prior_results.get("coder")
        if not coder_result or not coder_result.artifacts.get("code_files"):
            return "No code to test.", {}

        code_files = [CodeFile(**f) for f in coder_result.artifacts["code_files"]]
        testable = [f for f in code_files if self._is_testable(f)]
        total = len(testable)
        test_files: list[TestFile] = []

        for i, code_file in enumerate(testable):
            await self._emit_progress(
                f"Writing tests for {code_file.path} ({i + 1}/{total})",
                i / max(total, 1),
            )

            test_file = await self._generate_tests(code_file, session)
            test_files.append(test_file)

        session.test_files = test_files
        artifacts = {"test_files": [f.model_dump() for f in test_files]}

        total_tests = sum(f.test_count for f in test_files)
        summary = f"## Generated {len(test_files)} test files ({total_tests} tests)\n\n"
        for tf in test_files:
            summary += f"- `{tf.path}` ({tf.test_count} tests) for `{tf.tests_for}`\n"

        await self._emit_progress("Test generation complete!", 1.0)
        return summary, artifacts

    async def _generate_tests(self, code_file: CodeFile, session: BuildSession) -> TestFile:
        prompt = (
            f"Project: {session.project.name}\n"
            f"File to test: {code_file.path}\n"
            f"Description: {code_file.description}\n\n"
            f"Source code:\n```\n{code_file.content}\n```\n\n"
            "Write comprehensive pytest tests for this code."
        )

        test_code = await self.chat(
            messages=[{"role": "user", "content": prompt}],
            system=SYSTEM,
        )

        test_code = test_code.strip()
        if test_code.startswith("```"):
            test_code = test_code.split("\n", 1)[1] if "\n" in test_code else test_code[3:]
        if test_code.endswith("```"):
            test_code = test_code[: test_code.rfind("```")].rstrip()

        # Derive test path
        path = code_file.path
        if "/" in path:
            parts = path.rsplit("/", 1)
            test_path = f"{parts[0]}/test_{parts[1]}"
        else:
            test_path = f"test_{path}"
        test_path = test_path.replace("tests/test_test_", "tests/test_")

        test_count = test_code.count("def test_")

        return TestFile(
            path=test_path,
            content=test_code,
            tests_for=code_file.path,
            test_count=test_count,
        )

    @staticmethod
    def _is_testable(f: CodeFile) -> bool:
        if f.path.endswith("__init__.py"):
            return False
        if "test_" in f.path:
            return False
        if f.content.strip().startswith("# ERROR"):
            return False
        return True
