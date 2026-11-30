"""Command-line interface. Run `slangking daily` once a day (cron / launchd)."""

from datetime import UTC, date, datetime
from typing import Annotated

import typer
from langchain_core.messages import HumanMessage
from rich.console import Console
from rich.table import Table

from slangking.config import Settings, get_settings
from slangking.schemas import TermStatus
from slangking.store import Store

app = typer.Typer(
    help="SlangKing: reads X daily and flags rising slang before it goes mainstream.",
    no_args_is_help=True,
)
console = Console()

MockOpt = Annotated[bool, typer.Option(help="Use bundled sample posts + simulated volumes.")]


def _settings(**overrides) -> Settings:
    return get_settings().model_copy(update={k: v for k, v in overrides.items() if v})


def _today() -> date:
    return datetime.now(UTC).date()


@app.command()
def daily(
    focus: Annotated[str | None, typer.Option(help="Steer discovery, e.g. 'gaming'.")] = None,
    discover: Annotated[
        bool, typer.Option(help="Run the discovery agent (uses the LLM + X search).")
    ] = True,
    run_date: Annotated[
        str | None, typer.Option("--date", help="YYYY-MM-DD (mock mode only).")
    ] = None,
    provider: Annotated[str | None, typer.Option(help="anthropic | openai")] = None,
    model: Annotated[str | None, typer.Option(help="Override the model name.")] = None,
    mock: MockOpt = False,
) -> None:
    """Discover new slang, measure the watchlist, and flag rising terms."""
    from slangking.graph import build_graph

    s = _settings(llm_provider=provider, llm_model=model, x_use_mock=mock)
    if run_date and not s.x_use_mock:
        raise typer.BadParameter("--date only works with --mock (X counts cover the last 7 days).")
    as_of = date.fromisoformat(run_date) if run_date else _today()

    store = Store(s.database)
    brain = f"{s.llm_provider}/{s.model_name}" if discover else "off"
    console.print(
        f"[dim]{as_of} · brain: {brain} · source: {'mock' if s.x_use_mock else 'X API'}[/dim]"
    )
    graph = build_graph(s, store=store)
    with console.status("SlangKing is reading X..."):
        result = graph.invoke(
            {
                "as_of": as_of,
                "discover": discover,
                "focus": focus,
                "messages": [HumanMessage("Run today's slang discovery.")],
            }
        )

    new = result.get("decoded") or []
    signals = result.get("signals") or []
    console.print(
        f"{len(result.get('posts') or [])} posts read · {len(new)} new terms · "
        f"{len(signals)} terms measured"
    )
    for sig in signals:
        if sig.newly_flagged:
            console.print(f"🚩 [bold green]RISING[/] {sig.term}  ({sig.growth:.1f}x)")
        if sig.newly_mainstream:
            console.print(f"📣 [bold]MAINSTREAM[/] {sig.term}")
    _print_rising(store)
    _print_stats(store)


@app.command()
def rising(mock: MockOpt = False) -> None:
    """Show terms currently flagged as rising."""
    _print_rising(Store(_settings(x_use_mock=mock).database))


@app.command()
def stats(mock: MockOpt = False) -> None:
    """How early does SlangKing catch slang? (lead time before mainstream)"""
    _print_stats(Store(_settings(x_use_mock=mock).database))


@app.command()
def term(word: str, mock: MockOpt = False) -> None:
    """Look up a tracked term."""
    rec = Store(_settings(x_use_mock=mock).database).get(word.strip().lower())
    if rec is None:
        console.print(f"[yellow]'{word}' is not tracked yet.[/yellow]")
        raise typer.Exit(1)
    console.print_json(rec.model_dump_json())


@app.command()
def search(query: str, mock: MockOpt = False) -> None:
    """Call the X search tool directly (handy for checking your X credentials)."""
    from slangking.tools import make_x_search_tool

    console.print_json(make_x_search_tool(_settings(x_use_mock=mock)).invoke({"query": query}))


def _print_rising(store: Store) -> None:
    rows = store.by_status(TermStatus.RISING)
    if not rows:
        console.print("[dim]No terms rising right now.[/dim]")
        return
    table = Table(title="🚩 Rising now", show_lines=True)
    for col in ("Term", "Meaning", "Vibe", "Growth", "Daily posts", "Flagged"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            f"[bold]{r.term}[/bold]",
            r.meaning or "",
            r.vibe or "",
            f"{r.last_growth or 0:.1f}x",
            f"{r.last_volume or 0:,.0f}",
            str(r.first_flagged),
        )
    console.print(table)


def _print_stats(store: Store) -> None:
    st = store.lead_time_stats()
    if st.avg_lead_days is None:
        console.print(
            f"[dim]Lead time: not enough history yet ({st.flagged} flagged, "
            f"0 gone mainstream).[/dim]"
        )
        return
    console.print(
        f"👑 SlangKing flags terms on average [bold]{st.avg_lead_days} days[/bold] before they "
        f"go mainstream (median {st.median_lead_days}; {st.went_mainstream}/{st.flagged} "
        f"flagged terms went mainstream, hit rate {st.hit_rate:.0%})."
    )


if __name__ == "__main__":
    app()
