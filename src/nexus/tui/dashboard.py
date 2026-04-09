"""Rich-based real-time TUI dashboard showing agent collaboration."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from rich.align import Align
from rich.columns import Columns
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from nexus.event_bus import Event, bus
from nexus.models import BuildSession, BuildStatus


class NexusDashboard:
    """Real-time terminal dashboard for monitoring Nexus builds."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()
        self._agent_states: dict[str, dict[str, Any]] = {}
        self._event_log: list[str] = []
        self._files_written: list[str] = []
        self._progress_bars: dict[str, float] = {}
        self._session: BuildSession | None = None
        self._waves: list[list[str]] = []
        self._current_wave = 0
        self._live: Live | None = None
        self._build_start: datetime | None = None

    async def start(self, session: BuildSession) -> None:
        """Register event handlers for the dashboard."""
        self._session = session
        self._build_start = datetime.now()
        self._agent_states.clear()
        self._event_log.clear()
        self._files_written.clear()

        bus.on("agent.phase", self._on_agent_phase)
        bus.on("agent.progress", self._on_agent_progress)
        bus.on("build.planned", self._on_build_planned)
        bus.on("wave.started", self._on_wave_started)
        bus.on("wave.completed", self._on_wave_completed)
        bus.on("workspace.file_written", self._on_file_written)
        bus.on("build.completed", self._on_build_completed)
        bus.on("build.failed", self._on_build_failed)

    def stop(self) -> None:
        bus.off("agent.phase", self._on_agent_phase)
        bus.off("agent.progress", self._on_agent_progress)
        bus.off("build.planned", self._on_build_planned)
        bus.off("wave.started", self._on_wave_started)
        bus.off("wave.completed", self._on_wave_completed)
        bus.off("workspace.file_written", self._on_file_written)
        bus.off("build.completed", self._on_build_completed)
        bus.off("build.failed", self._on_build_failed)

    def render(self) -> Layout:
        """Render the full dashboard layout."""
        layout = Layout()
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="body"),
            Layout(name="footer", size=3),
        )

        # Header
        layout["header"].update(self._render_header())

        # Body: 3 columns
        layout["body"].split_row(
            Layout(name="left", ratio=1),
            Layout(name="center", ratio=2),
            Layout(name="right", ratio=1),
        )

        layout["left"].split_column(
            Layout(name="agents", ratio=2),
            Layout(name="pipeline", ratio=1),
        )
        layout["agents"].update(self._render_agents())
        layout["pipeline"].update(self._render_pipeline())
        layout["center"].update(self._render_event_log())
        layout["right"].split_column(
            Layout(name="files", ratio=1),
            Layout(name="stats", ratio=1),
        )
        layout["right"]["files"].update(self._render_files())
        layout["right"]["stats"].update(self._render_stats())

        # Footer
        layout["footer"].update(self._render_footer())

        return layout

    def _render_header(self) -> Panel:
        title = Text()
        title.append("⚡ NEXUS ", style="bold magenta")
        title.append("Autonomous Software Factory ", style="bold white")
        if self._session:
            title.append(f"│ {self._session.project.name} ", style="cyan")
            status_style = {
                "pending": "dim",
                "running": "bold yellow",
                "success": "bold green",
                "failed": "bold red",
            }.get(self._session.status.value, "white")
            title.append(f"[{self._session.status.value.upper()}]", style=status_style)
        return Panel(Align.center(title), style="blue")

    def _render_agents(self) -> Panel:
        table = Table(show_header=True, header_style="bold cyan", expand=True)
        table.add_column("Agent", style="bold")
        table.add_column("Phase")
        table.add_column("Progress")

        agent_order = ["architect", "coder", "tester", "reviewer", "docs"]
        for name in agent_order:
            state = self._agent_states.get(name, {})
            emoji = state.get("emoji", "⬜")
            phase = state.get("phase", "idle")
            progress = self._progress_bars.get(name, 0.0)

            phase_style = {
                "idle": "dim",
                "planning": "yellow",
                "executing": "bold cyan",
                "reflecting": "magenta",
                "done": "bold green",
                "error": "bold red",
            }.get(phase, "white")

            # Progress bar
            bar_width = 10
            filled = int(progress * bar_width)
            bar = "█" * filled + "░" * (bar_width - filled)
            pct = f"{progress * 100:.0f}%"

            table.add_row(
                f"{emoji} {name}",
                Text(phase, style=phase_style),
                f"{bar} {pct}",
            )

        return Panel(table, title="[bold cyan]Agents[/]", border_style="cyan")

    def _render_pipeline(self) -> Panel:
        if not self._waves:
            return Panel("Waiting for plan...", title="[bold yellow]Pipeline[/]", border_style="yellow")

        lines = []
        for i, wave in enumerate(self._waves):
            if i < self._current_wave:
                icon = "✅"
                style = "green"
            elif i == self._current_wave:
                icon = "🔄"
                style = "bold yellow"
            else:
                icon = "⏳"
                style = "dim"
            agents_str = ", ".join(wave)
            lines.append(f"[{style}]{icon} Wave {i + 1}: {agents_str}[/]")

        return Panel("\n".join(lines), title="[bold yellow]Pipeline[/]", border_style="yellow")

    def _render_event_log(self) -> Panel:
        if not self._event_log:
            log_text = "[dim]Waiting for events...[/]"
        else:
            # Show last 20 events
            recent = self._event_log[-20:]
            log_text = "\n".join(recent)

        return Panel(
            log_text,
            title="[bold green]Event Log[/]",
            border_style="green",
        )

    def _render_files(self) -> Panel:
        if not self._files_written:
            return Panel("[dim]No files yet...[/]", title="[bold magenta]Files[/]", border_style="magenta")

        tree = Tree("📁 output/")
        dirs: dict[str, Any] = {}
        for f in self._files_written:
            parts = f.split("/")
            current = dirs
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = None

        def build_tree(node: dict, parent_tree: Tree) -> None:
            for name, children in sorted(node.items()):
                if children is None:
                    icon = "📄" if name.endswith(".py") else "📝"
                    parent_tree.add(f"{icon} {name}")
                else:
                    branch = parent_tree.add(f"📂 {name}")
                    build_tree(children, branch)

        build_tree(dirs, tree)
        return Panel(tree, title="[bold magenta]Files[/]", border_style="magenta")

    def _render_stats(self) -> Panel:
        lines = []
        if self._session:
            lines.append(f"[bold]Session:[/] {self._session.id}")
            lines.append(f"[bold]Files:[/] {len(self._files_written)}")
            lines.append(f"[bold]Tokens:[/] {self._session.total_tokens:,}")

            if self._build_start:
                elapsed = (datetime.now() - self._build_start).total_seconds()
                lines.append(f"[bold]Elapsed:[/] {elapsed:.1f}s")

            completed = sum(
                1 for s in self._agent_states.values() if s.get("phase") == "done"
            )
            lines.append(f"[bold]Agents:[/] {completed}/5 done")

        return Panel(
            "\n".join(lines) or "[dim]...[/]",
            title="[bold blue]Stats[/]",
            border_style="blue",
        )

    def _render_footer(self) -> Panel:
        return Panel(
            Align.center(
                Text.from_markup(
                    "[dim]Nexus v0.1.0 │ Ctrl+C to cancel │ "
                    "Agents: architect → coder + docs → tester → reviewer[/]"
                )
            ),
            style="dim",
        )

    # ── Event Handlers ─────────────────────────────────────────────────────

    async def _on_agent_phase(self, event: Event) -> None:
        agent = event.data.get("agent", "")
        phase = event.data.get("phase", "")
        emoji = event.data.get("emoji", "🤖")
        self._agent_states[agent] = {"phase": phase, "emoji": emoji}
        self._log(f"{emoji} [bold]{agent}[/] → {phase}")

    async def _on_agent_progress(self, event: Event) -> None:
        agent = event.data.get("agent", "")
        message = event.data.get("message", "")
        progress = event.data.get("progress", 0.0)
        self._progress_bars[agent] = progress
        self._log(f"  [{agent}] {message}")

    async def _on_build_planned(self, event: Event) -> None:
        self._waves = event.data.get("waves", [])
        self._log("[bold cyan]Build plan created[/]")
        for i, wave in enumerate(self._waves):
            self._log(f"  Wave {i + 1}: {', '.join(wave)}")

    async def _on_wave_started(self, event: Event) -> None:
        wave = event.data.get("wave", 0)
        agents = event.data.get("agents", [])
        self._current_wave = wave - 1
        self._log(f"[bold yellow]━━━ Wave {wave} started: {', '.join(agents)} ━━━[/]")

    async def _on_wave_completed(self, event: Event) -> None:
        wave = event.data.get("wave", 0)
        self._current_wave = wave
        self._log(f"[bold green]✓ Wave {wave} completed[/]")

    async def _on_file_written(self, event: Event) -> None:
        path = event.data.get("file_path", "")
        ftype = event.data.get("file_type", "")
        self._files_written.append(path)
        self._log(f"  📄 {path} ({ftype})")

    async def _on_build_completed(self, event: Event) -> None:
        duration = event.data.get("duration_ms", 0)
        tokens = event.data.get("total_tokens", 0)
        self._log(
            f"[bold green]✅ Build completed in {duration / 1000:.1f}s "
            f"({tokens:,} tokens)[/]"
        )

    async def _on_build_failed(self, event: Event) -> None:
        error = event.data.get("error", "Unknown")
        self._log(f"[bold red]❌ Build failed: {error}[/]")

    def _log(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._event_log.append(f"[dim]{ts}[/] {message}")
