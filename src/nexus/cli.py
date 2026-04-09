"""CLI entry points for Nexus."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from nexus.agents import ArchitectAgent, CoderAgent, DocsAgent, ReviewerAgent, TesterAgent
from nexus.config import settings
from nexus.event_bus import bus
from nexus.models import BuildSession, ProjectSpec
from nexus.pipeline.engine import PipelineEngine
from nexus.tui.dashboard import NexusDashboard
from nexus.workspace import WorkspaceManager

console = Console()

BANNER = """
[bold magenta]
 ███╗   ██╗███████╗██╗  ██╗██╗   ██╗███████╗
 ████╗  ██║██╔════╝╚██╗██╔╝██║   ██║██╔════╝
 ██╔██╗ ██║█████╗   ╚███╔╝ ██║   ██║███████╗
 ██║╚██╗██║██╔══╝   ██╔██╗ ██║   ██║╚════██║
 ██║ ╚████║███████╗██╔╝ ╚██╗╚██████╔╝███████║
 ╚═╝  ╚═══╝╚══════╝╚═╝   ╚═╝ ╚═════╝ ╚══════╝
[/]
[dim]Autonomous Software Factory v0.1.0[/]
"""


def _create_pipeline() -> PipelineEngine:
    engine = PipelineEngine()
    engine.register(ArchitectAgent(), depends_on=[])
    engine.register(CoderAgent(), depends_on=["architect"])
    engine.register(DocsAgent(), depends_on=["architect"])
    engine.register(TesterAgent(), depends_on=["coder"])
    engine.register(ReviewerAgent(), depends_on=["coder", "tester"])
    return engine


@click.group()
@click.version_option(version="0.1.0")
def cli() -> None:
    """Nexus - Autonomous Software Factory."""


@cli.command()
@click.argument("description")
@click.option("--name", "-n", default=None, help="Project name")
@click.option("--language", "-l", default="python", help="Programming language")
@click.option("--feature", "-f", multiple=True, help="Project features")
@click.option("--output", "-o", default=None, help="Output directory")
@click.option("--no-tui", is_flag=True, help="Disable TUI dashboard")
def build(
    description: str,
    name: str | None,
    language: str,
    feature: tuple[str, ...],
    output: str | None,
    no_tui: bool,
) -> None:
    """Build a complete project from a description."""
    console.print(BANNER)

    project_name = name or description.split()[0].lower().replace(" ", "-")

    spec = ProjectSpec(
        name=project_name,
        description=description,
        language=language,
        features=list(feature),
    )
    session = BuildSession(project=spec)

    if output:
        settings.output_dir = Path(output)

    engine = _create_pipeline()
    workspace = WorkspaceManager()
    dashboard = NexusDashboard(console)

    async def _build() -> None:
        await dashboard.start(session)

        if no_tui:
            # Simple mode: just print events
            async def log_event(event):
                agent = event.data.get("agent", event.source)
                phase = event.data.get("phase", "")
                msg = event.data.get("message", "")
                console.print(f"  [{agent}] {phase} {msg}")

            bus.on("agent.phase", log_event)
            bus.on("agent.progress", log_event)

            console.print(Panel(
                f"Building: [bold]{spec.name}[/]\n"
                f"Description: {spec.description}\n"
                f"Language: {spec.language}",
                title="[bold cyan]Nexus Build[/]",
                border_style="cyan",
            ))

            result = await engine.execute(session)
            if result.status.value == "success":
                await workspace.write_all(result)
                console.print(f"\n[bold green]Build complete![/]")
                _print_summary(result)
        else:
            # TUI dashboard mode
            with Live(dashboard.render(), console=console, refresh_per_second=4) as live:
                async def refresh_loop():
                    while session.status.value in ("pending", "running"):
                        live.update(dashboard.render())
                        await asyncio.sleep(0.25)
                    live.update(dashboard.render())

                refresh_task = asyncio.create_task(refresh_loop())

                try:
                    result = await engine.execute(session)
                    if result.status.value == "success":
                        await workspace.write_all(result)
                finally:
                    await asyncio.sleep(0.5)  # Final render
                    refresh_task.cancel()
                    try:
                        await refresh_task
                    except asyncio.CancelledError:
                        pass

            console.print()
            _print_summary(session)

        dashboard.stop()

    asyncio.run(_build())


@cli.command()
def interactive() -> None:
    """Interactive build mode - answer questions to configure your project."""
    console.print(BANNER)

    name = Prompt.ask("[bold cyan]Project name[/]")
    description = Prompt.ask("[bold cyan]Description[/]")
    language = Prompt.ask("[bold cyan]Language[/]", default="python")

    features = []
    console.print("[dim]Enter features (empty to finish):[/]")
    while True:
        feat = Prompt.ask("  Feature", default="")
        if not feat:
            break
        features.append(feat)

    spec = ProjectSpec(
        name=name,
        description=description,
        language=language,
        features=features,
    )

    console.print(Panel(
        f"[bold]{spec.name}[/]: {spec.description}\n"
        f"Language: {spec.language}\n"
        f"Features: {', '.join(spec.features) or 'none'}",
        title="[bold cyan]Project Configuration[/]",
    ))

    if not Prompt.ask("Start build?", choices=["y", "n"], default="y") == "y":
        console.print("[dim]Cancelled.[/]")
        return

    # Delegate to build command
    ctx = click.Context(build)
    ctx.invoke(
        build,
        description=description,
        name=name,
        language=language,
        feature=tuple(features),
        output=None,
        no_tui=False,
    )


@cli.command()
def pipeline() -> None:
    """Show the agent pipeline DAG."""
    engine = _create_pipeline()
    console.print(Panel(
        engine.dag_mermaid,
        title="[bold cyan]Pipeline DAG (Mermaid)[/]",
        border_style="cyan",
    ))

    console.print("\n[bold]Execution waves:[/]")
    waves = engine._scheduler.get_waves()
    for i, wave in enumerate(waves):
        console.print(f"  Wave {i + 1}: {', '.join(wave)}")


@cli.command()
def agents() -> None:
    """List all Nexus agents."""
    table = Table(title="Nexus Agents")
    table.add_column("Agent", style="bold cyan")
    table.add_column("Emoji")
    table.add_column("Description")
    table.add_column("Dependencies")

    agent_deps = {
        "architect": [],
        "coder": ["architect"],
        "docs": ["architect"],
        "tester": ["coder"],
        "reviewer": ["coder", "tester"],
    }

    agent_classes = [ArchitectAgent, CoderAgent, TesterAgent, ReviewerAgent, DocsAgent]
    for cls in agent_classes:
        a = cls()
        deps = agent_deps.get(a.name, [])
        table.add_row(a.name, a.emoji, a.description, ", ".join(deps) or "-")

    console.print(table)


@cli.command()
def serve() -> None:
    """Start the Nexus API server."""
    import uvicorn

    console.print(BANNER)
    console.print(
        f"[bold cyan]Starting API server on {settings.host}:{settings.port}[/]"
    )
    uvicorn.run(
        "nexus.server.app:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )


def _print_summary(session: BuildSession) -> None:
    """Print build summary."""
    table = Table(title="Build Summary")
    table.add_column("Metric", style="bold")
    table.add_column("Value")

    table.add_row("Status", f"[bold green]{session.status.value}[/]" if session.status.value == "success" else session.status.value)
    table.add_row("Code Files", str(len(session.code_files)))
    table.add_row("Test Files", str(len(session.test_files)))
    table.add_row("Doc Files", str(len(session.doc_files)))
    table.add_row("Review Comments", str(len(session.review_comments)))
    table.add_row("Total Tokens", f"{session.total_tokens:,}")
    table.add_row("Duration", f"{session.duration_ms / 1000:.1f}s")

    console.print(table)

    if session.agent_results:
        agent_table = Table(title="Agent Performance")
        agent_table.add_column("Agent", style="bold cyan")
        agent_table.add_column("Status")
        agent_table.add_column("Tokens")
        agent_table.add_column("Duration")

        for name, result in session.agent_results.items():
            status_style = "green" if result.success else "red"
            agent_table.add_row(
                name,
                f"[{status_style}]{result.phase.value}[/]",
                f"{result.tokens_used:,}",
                f"{result.duration_ms / 1000:.1f}s",
            )
        console.print(agent_table)

    console.print(f"\n[bold]Output: {settings.output_dir / session.project.name}[/]")


if __name__ == "__main__":
    cli()
