"""Command-line interface: `uv run slangking --help`."""

import time
from datetime import UTC, date, datetime
from typing import Annotated

import typer

from slangking import db
from slangking.budget import BudgetGuard
from slangking.collector import collect as run_collector
from slangking.communities import load_communities
from slangking.config import Provider, Settings, get_settings
from slangking.llm import get_chat_model
from slangking.sources.mock import MockSource

app = typer.Typer(help="SlangKing: flags rising slang before it goes mainstream.")


@app.command("init-db")
def init_db() -> None:
    """Create the SQLite database and its tables."""
    path = get_settings().database
    db.connect(path).close()
    typer.echo(f"Database ready at {path}")


@app.command()
def ping(
    provider: Annotated[Provider | None, typer.Option(help="Override LLM_PROVIDER.")] = None,
    model: Annotated[str | None, typer.Option(help="Override LLM_MODEL.")] = None,
) -> None:
    """Send one short message to the configured LLM to check it works."""
    settings = get_settings()
    overrides = {"llm_provider": provider, "llm_model": model}
    settings = settings.model_copy(update={k: v for k, v in overrides.items() if v})

    llm = get_chat_model(settings)
    start = time.perf_counter()
    reply = llm.invoke("Reply with the word OK.")
    latency_ms = round((time.perf_counter() - start) * 1000)

    typer.echo(f"{settings.llm_provider} / {settings.model_name} ({latency_ms} ms)")
    typer.echo(reply.text)

    conn = db.connect(settings.database)
    db.log_llm_call(
        conn,
        provider=settings.llm_provider,
        model=settings.model_name,
        purpose="ping",
        latency_ms=latency_ms,
        created_at=datetime.now(UTC).isoformat(),
    )
    conn.close()


DayOpt = Annotated[
    datetime | None, typer.Option("--date", formats=["%Y-%m-%d"], help="Default: today (UTC).")
]


def _day(value: datetime | None) -> date:
    return value.date() if value else datetime.now(UTC).date()


@app.command()
def collect(day: DayOpt = None) -> None:
    """Read today's posts for every community in config/communities.yaml."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    x, bluesky = _sources(settings, conn)
    results = run_collector(conn, d, load_communities(settings.communities_path), x, bluesky)
    conn.close()

    mode = "mock" if settings.use_mock_sources else "live"
    typer.echo(f"Collected {d} ({mode}):")
    for r in results:
        typer.echo(f"  {r.community:<20} read {r.posts_read:>4}   new {r.new_posts:>4}")


@app.command()
def usage(day: DayOpt = None) -> None:
    """Posts read and estimated cost per platform and community."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.usage_summary(conn, d)
    conn.close()

    typer.echo(f"Usage on {d}:")
    for r in rows:
        typer.echo(
            f"  {r['platform']:<8} {r['community']:<20} calls {r['calls']:>3}"
            f"   posts {r['posts']:>4}   ${r['cost']:.4f}"
        )
    if not rows:
        typer.echo("  nothing read")


def _sources(settings: Settings, conn) -> tuple[BudgetGuard, BudgetGuard]:
    """X and Bluesky sources, each wrapped in its budget guard."""
    if not settings.use_mock_sources:
        raise typer.BadParameter(
            "Real X/Bluesky clients aren't built yet. Set USE_MOCK_SOURCES=true."
        )
    x = BudgetGuard(MockSource("x"), conn, settings.x_daily_post_cap, settings.x_cost_per_post)
    bluesky = BudgetGuard(MockSource("bluesky"), conn, settings.bluesky_daily_post_cap, 0.0)
    return x, bluesky


if __name__ == "__main__":
    app()
