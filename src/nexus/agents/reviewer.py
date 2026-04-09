"""Reviewer Agent: performs code review and quality assessment."""

from __future__ import annotations

from typing import Any

from nexus.agents.base import BaseNexusAgent
from nexus.models import (
    AgentResult,
    BuildSession,
    CodeFile,
    ReviewComment,
    Severity,
    TestFile,
)

SYSTEM = """You are a senior code reviewer. Review the provided code for:
1. Bugs and logical errors
2. Security vulnerabilities
3. Performance issues
4. Code quality and maintainability
5. Missing error handling
6. Test coverage gaps

Respond with valid JSON - an array of review comments:
[
  {
    "file_path": "path/to/file.py",
    "line": null,
    "severity": "info|warning|error|critical",
    "category": "bug|security|performance|quality|testing",
    "message": "Description of the issue",
    "suggestion": "How to fix it"
  }
]

Be constructive. Only flag real issues, not style preferences. Return [] if code is clean."""


class ReviewerAgent(BaseNexusAgent):
    name = "reviewer"
    description = "Reviews code quality, security, and correctness"
    emoji = "🔍"

    async def plan(
        self, session: BuildSession, prior_results: dict[str, AgentResult]
    ) -> str:
        files_to_review = []
        coder = prior_results.get("coder")
        tester = prior_results.get("tester")

        if coder and coder.artifacts.get("code_files"):
            files_to_review.extend(
                f["path"] for f in coder.artifacts["code_files"]
            )
        if tester and tester.artifacts.get("test_files"):
            files_to_review.extend(
                f["path"] for f in tester.artifacts["test_files"]
            )

        return f"Review {len(files_to_review)} files:\n" + "\n".join(
            f"- {p}" for p in files_to_review
        )

    async def execute(
        self,
        session: BuildSession,
        prior_results: dict[str, AgentResult],
        plan: str,
    ) -> tuple[str, dict[str, Any]]:
        coder = prior_results.get("coder")
        tester = prior_results.get("tester")

        all_code = ""
        file_count = 0

        if coder and coder.artifacts.get("code_files"):
            code_files = [CodeFile(**f) for f in coder.artifacts["code_files"]]
            for cf in code_files:
                if not cf.content.startswith("# ERROR"):
                    all_code += f"\n\n### {cf.path}\n```\n{cf.content}\n```"
                    file_count += 1

        if tester and tester.artifacts.get("test_files"):
            test_files = [TestFile(**f) for f in tester.artifacts["test_files"]]
            for tf in test_files:
                all_code += f"\n\n### {tf.path} (test)\n```\n{tf.content}\n```"
                file_count += 1

        if not all_code:
            return "No code to review.", {}

        await self._emit_progress(f"Reviewing {file_count} files...", 0.3)

        prompt = (
            f"Project: {session.project.name} - {session.project.description}\n\n"
            f"Review the following {file_count} files:\n{all_code}"
        )

        try:
            comments_raw = await self.chat_json(
                messages=[{"role": "user", "content": prompt}],
                system=SYSTEM,
            )
            # Handle both list and dict with "comments" key
            if isinstance(comments_raw, dict):
                comments_raw = comments_raw.get("comments", [])

            comments = [ReviewComment(**c) for c in comments_raw]
        except Exception:
            comments = []

        session.review_comments = comments
        artifacts = {"comments": [c.model_dump() for c in comments]}

        await self._emit_progress("Review complete!", 1.0)

        summary = f"## Code Review: {len(comments)} findings\n\n"
        by_severity: dict[str, int] = {}
        for c in comments:
            by_severity[c.severity.value] = by_severity.get(c.severity.value, 0) + 1
            icon = {"critical": "🔴", "error": "🟠", "warning": "🟡", "info": "🔵"}.get(
                c.severity.value, "⚪"
            )
            summary += (
                f"{icon} **[{c.severity.value.upper()}]** `{c.file_path}` - "
                f"{c.category}: {c.message}\n"
            )
            if c.suggestion:
                summary += f"  → {c.suggestion}\n"

        if by_severity:
            summary += "\n### Summary\n"
            for sev, count in sorted(by_severity.items()):
                summary += f"- {sev}: {count}\n"
        else:
            summary += "\n✅ No issues found. Code looks clean!"

        return summary, artifacts
