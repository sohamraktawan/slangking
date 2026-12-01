"""Command-line interface: `uv run slangking --help`."""

import time
from datetime import UTC, date, datetime
from typing import Annotated

import typer

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.collector import collect as run_collector
from slangking.communities import load_communities
from slangking.config import Provider, Settings, get_settings
from slangking.graph import Context, build_graph
from slangking.investigator import investigate as run_investigator
from slangking.llm import get_chat_model
from slangking.mainstream import (
    MainstreamChecker,
    MockMainstream,
    WebMainstream,
    checked_lookup,
    load_domains,
)
from slangking.review import ReviewKit, run_review
from slangking.safety import load_blocklist
from slangking.scout import run_scout, same_term
from slangking.sources.mock import (
    DECOY_NOTES,
    KNOWN_WORDS,
    PLANTED_BY_TERM,
    PLANTED_TERMS,
    MockSource,
)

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
    """The daily pipeline: collect -> scout -> safety -> review (a LangGraph graph)."""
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
        investigator=_models(settings),
        skeptic=_models(settings),
        checker=_checker(settings, conn),
    )
    before = db.last_llm_call_id(conn)
    state = build_graph().invoke({"day": d}, context=context)

    typer.echo(f"Daily run {d}:")
    typer.echo(f"  posts read     {sum(r.posts_read for r in state['collected'])}")
    typer.echo(f"  candidates     {len(state['candidates'])}")
    typer.echo(f"  kept           {len(state['kept'])}: {', '.join(state['kept'])}")
    typer.echo(f"  blocked        {len(state['blocked'])}")
    typer.echo(f"  reviewed       {len(state['reviewed'])}")
    for term, outcome in state["reviewed"].items():
        typer.echo(f"    {term:<22} {outcome}")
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


@app.command()
def investigate(term: str, day: DayOpt = None) -> None:
    """Run the Investigator on one candidate term and print every step it takes."""
    settings = get_settings()
    d = _day(day)
    term = term.lower()
    conn = db.connect(settings.database)
    if term not in db.known_terms(conn):
        raise typer.BadParameter(f"'{term}' is not a candidate yet. Run `slangking daily` first.")
    _, bluesky = _sources(settings, conn)
    before = db.last_llm_call_id(conn)
    result = run_investigator(
        conn,
        term,
        d,
        _models(settings),
        bluesky,
        load_blocklist(settings.blocklist_path),
        posts_budget=settings.investigator_posts_per_term,
        max_rounds=settings.investigator_max_rounds,
        on_step=_print_step,
    )
    typer.echo("")
    if result is None:
        typer.echo("No conclusion (no evidence found).")
    else:
        inv = result.investigation
        typer.echo(f"Meaning:    {inv.meaning}")
        typer.echo(f"Usage:      {inv.usage}")
        typer.echo(f"Confidence: {inv.confidence:.2f}   ({inv.evidence_note})")
        if settings.use_mock_sources:
            typer.echo(f"Answer key: {_answer_key(term)}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def investigations(day: DayOpt = None) -> None:
    """What the Investigator concluded on a day: meaning, confidence, examples."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.investigations_on(conn, d)
    conn.close()

    typer.echo(f"Investigations on {d}:")
    conn = db.connect(settings.database)
    verdicts = db.latest_verdicts(conn)
    conn.close()
    for r in rows:
        typer.echo(
            f"\n  {r['term']}  (confidence {r['confidence']:.2f}, read {r['posts_read']} posts)"
        )
        typer.echo(f"    meaning: {r['meaning']}")
        typer.echo(f"    usage:   {r['usage']}")
        for ex in r["examples"][:2]:
            typer.echo(f"    e.g.     {ex[:90]}")
        verdict = verdicts.get(r["term"])
        if verdict:
            typer.echo(f"    verdict: {_verdict_text(verdict)}")
        if settings.use_mock_sources:
            typer.echo(f"    answer key: {_answer_key(r['term'])}")
    if not rows:
        typer.echo("  none")


@app.command()
def review(term: str, day: DayOpt = None) -> None:
    """Run the Investigator <-> Skeptic debate on one term, printing every step."""
    settings = get_settings()
    d = _day(day)
    term = term.lower()
    conn = db.connect(settings.database)
    if term not in db.known_terms(conn):
        raise typer.BadParameter(f"'{term}' is not a candidate yet. Run `slangking daily` first.")
    _, bluesky = _sources(settings, conn)
    kit = ReviewKit(
        conn,
        settings,
        _models(settings),
        _models(settings),
        bluesky,
        load_blocklist(settings.blocklist_path),
        _checker(settings, conn),
    )
    before = db.last_llm_call_id(conn)
    outcome = run_review(kit, term, d, on_step=_print_debate_step)

    typer.echo(f"\nOutcome: {outcome}")
    for r in db.debate_for(conn, term):
        if r["day"] == d.isoformat():
            typer.echo(f"  round {r['round']}: {_verdict_text(r)}")
    if settings.use_mock_sources:
        typer.echo(f"Answer key: {_answer_key(term)}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def mainstream(
    term: str,
    day: DayOpt = None,
    web: Annotated[
        bool, typer.Option(help="Use the paid web checker, whatever the setting.")
    ] = False,
    fresh: Annotated[bool, typer.Option(help="Ignore cached lookups.")] = False,
) -> None:
    """Is a term already mainstream? Uses MAINSTREAM_CHECKER (mock or web search)."""
    settings = get_settings()
    if web:
        settings = settings.model_copy(update={"mainstream_checker": "web"})
    d = _day(day)
    conn = db.connect(settings.database)
    before = db.last_llm_call_id(conn)
    checker = _checker(settings, conn)
    cache_days = -1 if fresh else settings.mainstream_cache_days
    r = checked_lookup(conn, checker, term.lower(), d, cache_days)
    typer.echo(
        f"{term}: mainstream = {'yes' if r.mainstream else 'no'}   (checker: {checker.name})"
    )
    typer.echo(f"  {r.summary}")
    if r.earliest_date:
        typer.echo(f"  earliest: {r.earliest_date}")
    for url in r.sources:
        typer.echo(f"  source: {url}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def serve(port: Annotated[int, typer.Option(help="Port to listen on.")] = 8000) -> None:
    """Start the web page and JSON API (read-only) at http://localhost:PORT."""
    import uvicorn

    from slangking.api import create_app

    settings = get_settings()
    db.connect(settings.database).close()  # make sure the database and tables exist
    typer.echo(f"SlangKing on http://localhost:{port}  (API docs: /docs)")
    uvicorn.run(create_app(settings.database, mock=settings.use_mock_sources), port=port)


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


def _models(settings: Settings) -> Models:
    """Models for an agent: the loop at default effort (real decisions), conclude at low."""
    return Models(
        agent=get_chat_model(settings),
        conclude=get_chat_model(settings, effort="low"),
        provider=settings.llm_provider,
        name=settings.model_name,
    )


def _checker(settings: Settings, conn) -> MainstreamChecker:
    if settings.mainstream_checker == "mock":
        return MockMainstream()
    if settings.llm_provider != "anthropic":
        raise typer.BadParameter("MAINSTREAM_CHECKER=web uses Anthropic web search.")
    return WebMainstream(
        conn,
        get_chat_model(settings, effort="low"),
        (settings.llm_provider, settings.model_name),
        load_domains(settings.mainstream_domains_path),
        settings.mainstream_max_searches,
    )


def _verdict_text(r) -> str:
    text = {"pass": "✓ passed", "reject": f"✗ rejected ({r['reason']})"}.get(
        r["decision"], "? challenged"
    )
    if r["outcome"] == "unresolved":
        text = "? unresolved"
    return f"{text}: {r['explanation']}"


def _print_debate_step(who: str, node: str, update: dict) -> None:
    typer.echo(f"[{who}]", nl=False)
    _print_step(node, update)


def _print_step(node: str, update: dict) -> None:
    """Live trace of the Investigator: what the agent decided and what the tools returned."""
    if node == "agent":
        msg = update["messages"][-1]
        for call in msg.tool_calls:
            args = ", ".join(f"{k}={v!r}" for k, v in call["args"].items())
            typer.echo(f"→ agent calls {call['name']}({args})")
        if not msg.tool_calls:
            typer.echo(f"→ agent is done: {msg.text[:200]}")
    elif node == "tools":
        for msg in update["messages"]:
            lines = msg.text.splitlines()
            if len(lines) > 5:  # long result: show the first lines and the budget line
                lines = lines[:4] + ["..."] + lines[-1:]
            for line in lines:
                typer.echo(f"    {line[:110]}")
    elif node == "conclude":
        typer.echo("→ conclude: writing the structured answer")


def _answer_key(term: str) -> str:
    """Mock mode: what the term really is. Matches name variants ("tensored")."""
    for key, planted in PLANTED_BY_TERM.items():
        if same_term(term, key):
            return planted.meaning
    for key, note in DECOY_NOTES.items():
        if same_term(term, key):
            return note
    if term in (w.lower() for w in KNOWN_WORDS):
        return "decoy: an established word that people ask about"
    return "not planted (the Scout found it on its own)"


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
