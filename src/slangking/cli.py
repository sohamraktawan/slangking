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
from slangking.graph import Context, build_graph
from slangking.llm import get_chat_model
from slangking.safety import load_blocklist
from slangking.scout import run_scout
from slangking.sources.mock import PLANTED_TERMS, MockSource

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
        input_tokens=(reply.usage_metadata or {}).get("input_tokens", 0),
        output_tokens=(reply.usage_metadata or {}).get("output_tokens", 0),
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


@app.command()
def daily(day: DayOpt = None) -> None:
    """The daily pipeline: collect -> scout -> safety (a LangGraph graph)."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    x, bluesky = _sources(settings, conn)
    context = Context(
        conn=conn,
        settings=settings,
        scout_llm=get_chat_model(settings, effort="low"),
        safety_llm=get_chat_model(settings.for_safety(), effort="low"),
        x=x,
        bluesky=bluesky,
        communities=load_communities(settings.communities_path),
        blocklist=load_blocklist(settings.blocklist_path),
    )
    before = db.last_llm_call_id(conn)
    state = build_graph().invoke({"day": d}, context=context)

    typer.echo(f"Daily run {d}:")
    typer.echo(f"  posts read     {sum(r.posts_read for r in state['collected'])}")
    typer.echo(f"  candidates     {len(state['candidates'])}")
    typer.echo(f"  kept           {len(state['kept'])}: {', '.join(state['kept'])}")
    typer.echo(f"  blocked        {len(state['blocked'])}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def candidates(day: DayOpt = None) -> None:
    """Candidate terms seen on a day, with distinct authors and one example post."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.candidates_seen_on(conn, d)
    conn.close()

    typer.echo(f"Candidates on {d}:")
    for r in rows:
        new = " (new)" if r["first_seen"] == d.isoformat() else ""
        typer.echo(f"  {r['term']:<24} authors {r['authors']:>3}{new}")
        typer.echo(f"      e.g. {r['example'][:90]}")
    if not rows:
        typer.echo("  none")


@app.command("scout-eval")
def scout_eval(
    day: DayOpt = None,
    batch_size: Annotated[int, typer.Option(help="Posts per Scout call.")] = 150,
) -> None:
    """Mock mode only: how many planted terms does the Scout find? (Real LLM calls.)"""
    settings = get_settings()
    if not settings.use_mock_sources:
        raise typer.BadParameter("scout-eval needs USE_MOCK_SOURCES=true (it uses the answer key).")
    d = _day(day)
    conn = db.connect(settings.database)
    x, bluesky = _sources(settings, conn)
    run_collector(conn, d, load_communities(settings.communities_path), x, bluesky)

    texts = " ".join(p["text"].lower() for p in db.posts_on(conn, d))
    present = {t.term for t in PLANTED_TERMS if t.term in texts}  # the answer key for d

    before = db.last_llm_call_id(conn)
    found = run_scout(
        conn,
        get_chat_model(settings, effort="low"),
        model=(settings.llm_provider, settings.model_name),
        day=d,
        batch_size=batch_size,
        max_candidates=1000,  # no cap: we want everything it finds
        purpose="scout-eval",
    )
    terms = {c.term for c in found}

    typer.echo(f"Scout eval {d}, batch size {batch_size}:")
    typer.echo(f"  planted terms found  {len(present & terms)}/{len(present)}")
    typer.echo(f"  missed               {', '.join(sorted(present - terms)) or '-'}")
    typer.echo(f"  other terms          {', '.join(sorted(terms - present)) or '-'}")
    _print_llm_usage(conn, before)
    conn.close()


def _print_llm_usage(conn, after_id: int) -> None:
    for r in db.llm_usage_since(conn, after_id):
        typer.echo(
            f"  LLM {r['purpose']:<11} calls {r['calls']:>2}   tokens in {r['input_tokens']:>6}"
            f"   out {r['output_tokens']:>5}"
        )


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
