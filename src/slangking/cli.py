"""Command-line interface: `uv run slangking --help`."""

import json
import sqlite3
import threading
import time
from datetime import UTC, date, datetime
from typing import Annotated

import typer

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.checklists import Checklist, load_checklist
from slangking.collector import collect as run_collector
from slangking.communities import load_communities
from slangking.config import Provider, Settings, get_settings
from slangking.decoder import decode as run_decoder
from slangking.graph import Context, build_graph
from slangking.investigator import investigate as run_investigator
from slangking.investigator_tools import SIGNAL_SOURCES as INVESTIGATOR_SIGNALS
from slangking.lifecycle import check as lifecycle_check
from slangking.lifecycle import daemon as run_daemon
from slangking.lifecycle import run_due
from slangking.lifecycle_tools import WATCH_SIGNALS
from slangking.llm import get_chat_model
from slangking.lookups import Lookups, load_domains, make_lookups
from slangking.privacy import purge_raw as purge_raw_data
from slangking.privacy import raw_data_counts
from slangking.safety import load_blocklist
from slangking.schemas import LifecycleVerdict, RisingVerdict, ScoutTermHead, ScoutVerdict
from slangking.scout import run_scout, same_term
from slangking.scout_signals import SIGNAL_SOURCES as SCOUT_SIGNALS
from slangking.sources.bluesky import BlueskySource
from slangking.sources.mock import FIXED_TERMS, PLANTED_BY_TERM, PLANTED_TERMS, MockSource
from slangking.sources.off import OffSource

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


lifecycle_app = typer.Typer(help="Lifecycle Manager: re-checks watched (rising) terms.")
app.add_typer(lifecycle_app, name="lifecycle")


@lifecycle_app.command("run")
def lifecycle_run(day: DayOpt = None) -> None:
    """One pass: check every watched term that is due today, printing every step."""
    _lifecycle_pass(get_settings(), _day(day), verbose=True)


@lifecycle_app.command("daemon")
def lifecycle_daemon() -> None:
    """Run forever: once a day (from LIFECYCLE_HOUR) check the watched terms that are due.
    Stop with Ctrl-C."""
    settings = get_settings()
    _lifecycle_checklist(settings)  # a bad checklist stops it now, not at the first pass
    typer.echo(f"Lifecycle daemon started: one pass a day from {settings.lifecycle_hour}:00.")
    try:
        run_daemon(lambda d: _lifecycle_pass(settings, d, verbose=False), settings.lifecycle_hour)
    except KeyboardInterrupt:
        typer.echo("Lifecycle daemon stopped.")


@app.command("watchlist")
def show_watchlist() -> None:
    """The Lifecycle Manager's watchlist: every term watched, and how it is doing."""
    conn = db.connect(get_settings().database)
    rows = db.watchlist(conn)
    conn.close()
    if not rows:
        typer.echo("The watchlist is empty (terms join when they are marked rising).")
    for r in rows:
        if r["status"] == "watching":
            state = f"watching, next check {r['next_check_on']}"
        else:
            state = f"left {r['left_on']}: {r['outcome']}"
        typer.echo(f"  {r['term']:<24} since {r['added_on']}  last: {r['last_verdict'] or '-':<13}"
                   f" {state}")  # fmt: skip


@app.command("feedback")
def show_feedback(
    term: Annotated[str | None, typer.Option(help="Only this term.")] = None,
    full: Annotated[bool, typer.Option("--full", help="Print each report as JSON.")] = False,
) -> None:
    """What the Improver will read: everything that happened to the watchlist."""
    conn = db.connect(get_settings().database)
    rows = db.feedback(conn, term.lower() if term else None)
    conn.close()
    if not rows:
        typer.echo("No feedback yet.")
    for r in rows:
        line = f"  {r['day']}  {r['kind']:<8} {r['term']:<24} {r['verdict']}"
        if r["kind"] == "left":
            rep = r["report"]
            line += f"  (watched {rep['watched']['days']} days"
            line += f", lead time {rep['lead_time_days']} days)" if "lead_time_days" in rep else ")"
        typer.echo(line)
        if full:
            typer.echo(json.dumps(r["report"], indent=2))


def _lifecycle_pass(settings: Settings, d: date, verbose: bool) -> dict[str, str]:
    """Check the watched terms due on `d`, and print what happened."""
    conn = db.connect(settings.database)
    lock = threading.Lock()
    x, bluesky = _sources(settings, conn)
    lookups, models = _lookups(settings, conn, lock), _models(settings)
    checklist, blocklist = _lifecycle_checklist(settings), load_blocklist(settings.blocklist_path)
    before = db.last_llm_call_id(conn)

    def check_one(term: str):
        if verbose:
            typer.echo(f"\n=== {term}")
        step = _print_step if verbose else None
        return lifecycle_check(conn, term, d, models, x, bluesky, lookups, lock, settings,
                               blocklist, checklist, on_step=step)  # fmt: skip

    out = run_due(conn, d, check_one, settings.max_lifecycle_checks_per_day)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    typer.echo(f"[{stamp}] Lifecycle pass for {d}: {len(out)} checked")
    for term, verdict in out.items():
        typer.echo(f"    {term:<24} {verdict}")
    _print_llm_usage(conn, before)
    conn.close()
    return out


def _lifecycle_checklist(settings: Settings) -> Checklist:
    reserved = {"other", *LifecycleVerdict.model_fields}
    return load_checklist(settings.lifecycle_checklist, settings.knobs_path, "lifecycle",
                          {**INVESTIGATOR_SIGNALS, **WATCH_SIGNALS}, reserved)  # fmt: skip


@app.command()
def purge_raw(
    yes: Annotated[
        bool, typer.Option("--yes", help="Really delete (else: only show counts).")
    ] = False,
) -> None:
    """Delete the raw personal data (posts, handles, agent transcripts) once testing is done.
    Keeps terms, verdicts, published snapshots and numbers. See privacy.py."""
    settings = get_settings()
    conn = db.connect(settings.database)
    counts = raw_data_counts(conn)
    typer.echo(f"Raw personal data in {settings.database}:")
    for table, n in counts.items():
        typer.echo(f"  {table:<22} {n}")
    if yes:
        purge_raw_data(conn)
        typer.echo("Deleted, and the file was rewritten (VACUUM).")
    else:
        typer.echo("Nothing deleted. Run again with --yes to delete.")
    conn.close()


@app.command()
def usage(day: DayOpt = None) -> None:
    """Posts read and estimated cost per platform and community."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.usage_summary(conn, d)

    typer.echo(f"Usage on {d}:")
    for r in rows:
        typer.echo(
            f"  {r['platform']:<8} {r['community']:<20} calls {r['calls']:>3}"
            f"   posts {r['posts']:>4}   ${r['cost']:.4f}"
        )
    if not rows:
        typer.echo("  nothing read")
    refused = db.refused_web_searches(conn, d)
    conn.close()
    if refused:
        typer.echo(f"Web searches refused (over the per-term cap), for review: {len(refused)}")
        for r in refused:
            typer.echo(f"  {r['term']:<22} {r['agent']:<12} {r['query']}")


@app.command()
def daily(day: DayOpt = None) -> None:
    """The daily pipeline (a LangGraph graph):
    collect -> scout -> safety -> investigate -> decode -> publish."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    lock = threading.Lock()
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
        decoder=_models(settings),
        lookups=_lookups(settings, conn, lock),
        lock=lock,
        scout_checklist=_scout_checklist(settings),
        investigator_checklist=_investigator_checklist(settings),
    )
    before = db.last_llm_call_id(conn)
    state = build_graph().invoke({"day": d}, context=context)

    typer.echo(f"Daily run {d}:")
    typer.echo(f"  posts read     {sum(r.posts_read for r in state['collected'])}")
    typer.echo(f"  candidates     {len(state['candidates'])}")
    typer.echo(f"  kept           {len(state['kept'])}: {', '.join(state['kept'])}")
    typer.echo(f"  blocked        {len(state['blocked'])}")
    for title, key in (("investigated", "investigated"), ("decoded", "decoded"),
                       ("published", "published")):  # fmt: skip
        typer.echo(f"  {title:<14} {len(state[key])}")
        for term, outcome in state[key].items():
            typer.echo(f"    {term:<22} {outcome}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def candidates(day: DayOpt = None) -> None:
    """Candidate terms seen on a day, with their status and the Scout's reason."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.candidates_seen_on(conn, d)
    conn.close()

    typer.echo(f"Candidates on {d}:")
    for r in rows:
        new = " (new)" if r["first_seen"] == d.isoformat() else ""
        typer.echo(f"  {r['term']:<24} {r['status']}{new}")
        typer.echo(f"      {r['scout_reason'][:110]}")
    if not rows:
        typer.echo("  none")


@app.command()
def investigate(term: str, day: DayOpt = None) -> None:
    """Run the Investigator on one term (is it rising?) and print every step it takes."""
    settings = get_settings()
    d = _day(day)
    term = term.lower()
    conn = db.connect(settings.database)
    _require_known(conn, term)
    lock = threading.Lock()
    x, bluesky = _sources(settings, conn)
    before = db.last_llm_call_id(conn)
    verdict = run_investigator(
        conn, term, d, _models(settings), x, bluesky, _lookups(settings, conn, lock), lock,
        settings, load_blocklist(settings.blocklist_path), _investigator_checklist(settings),
        on_step=_print_step,
    )  # fmt: skip
    typer.echo("")
    if verdict is None:
        typer.echo("No verdict.")
    else:
        typer.echo(f"Verdict:    {verdict.verdict} ({verdict.kind}), confidence "
                   f"{verdict.confidence:.2f}")  # fmt: skip
        typer.echo(f"Reason:     {verdict.reason}")
        if verdict.verdict == "too_early":
            typer.echo(f"Look again: in {max(1, verdict.recheck_in_days)} days")
    if settings.use_mock_sources:
        typer.echo(f"Answer key: {_answer_key(term)}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def decode(term: str, day: DayOpt = None) -> None:
    """Run the Decoder on one term (what does it mean?) and print every step it takes."""
    settings = get_settings()
    d = _day(day)
    term = term.lower()
    conn = db.connect(settings.database)
    _require_known(conn, term)
    lock = threading.Lock()
    x, bluesky = _sources(settings, conn)
    before = db.last_llm_call_id(conn)
    result = run_decoder(
        conn, term, d, _models(settings), x, bluesky, _lookups(settings, conn, lock), lock,
        settings, on_step=_print_step,
    )  # fmt: skip
    typer.echo("")
    if result is None:
        typer.echo("No meaning found.")
    elif result.safety != "safe":
        typer.echo(f"Blocked as unsafe ({result.safety}): {result.safety_reason}")
    else:
        typer.echo(f"Meaning:      {result.meaning}")
        typer.echo(f"Usage:        {result.usage}")
        typer.echo(f"Who uses it:  {result.who_uses_it}")
        for sense in result.other_senses:
            typer.echo(f"Other sense:  {sense}")
        for ex in result.examples:
            typer.echo(f"Example:      {ex.text}   (based on {ex.based_on})")
        typer.echo(f"Confidence:   {result.confidence:.2f}   ({result.evidence_note})")
        for url in result.sources:
            typer.echo(f"Source:       {url}")
    if settings.use_mock_sources:
        typer.echo(f"Answer key: {_answer_key(term)}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command()
def investigations(day: DayOpt = None) -> None:
    """The Investigator's verdicts on a day (with the answer key in mock mode)."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.investigations_on(conn, d)
    conn.close()

    typer.echo(f"Investigations on {d}:")
    for r in rows:
        typer.echo(f"\n  {r['term']}: {r['verdict']} ({r['kind']}), confidence "
                   f"{r['confidence']:.2f}" + (f", look again {r['recheck_on']}"
                                              if r["recheck_on"] else ""))  # fmt: skip
        typer.echo(f"    {r['reason']}")
        if settings.use_mock_sources:
            typer.echo(f"    answer key: {_answer_key(r['term'])}")
    if not rows:
        typer.echo("  none")


@app.command()
def published(day: DayOpt = None) -> None:
    """The word list published on a day."""
    settings = get_settings()
    d = _day(day)
    conn = db.connect(settings.database)
    rows = db.published_on(conn, d)
    conn.close()

    typer.echo(f"Published on {d}:")
    for t in rows:
        typer.echo(f"\n  {t['term']}  (confidence {t['confidence']:.2f})")
        typer.echo(f"    meaning: {t['meaning']}")
        for sense in t["other_senses"]:
            typer.echo(f"    also:    {sense}")
        typer.echo(f"    who:     {t['who_uses_it']}")
        for ex in t["examples"][:2]:
            typer.echo(f"    e.g.     {ex[:90]}")
        if settings.use_mock_sources:
            typer.echo(f"    answer key: {_answer_key(t['term'])}")
    if not rows:
        typer.echo("  none")


@app.command()
def lookup(
    kind: Annotated[str, typer.Argument(help="web | entity | arxiv")],
    term: str,
    live: Annotated[bool, typer.Option(help="Use the real services (web search is paid).")] = False,
    day: DayOpt = None,
) -> None:
    """Run one lookup directly, for checking the services. Not cached."""
    settings = get_settings()
    if live:
        settings = settings.model_copy(update={"lookups": "live"})
    conn = db.connect(settings.database)
    lookups = _lookups(
        settings.model_copy(update={"lookup_cache_days": -1}), conn, threading.Lock()
    )
    d, term = _day(day), term.lower()
    if kind == "web":
        r = lookups.web(term, d)
        typer.echo(f"{len(r.pages)} pages ({r.note}); searches: {r.usage.searches}")
        for p in r.pages:
            typer.echo(f"  {p.date}  {p.url}\n      says: {p.says[:100]}")
    elif kind == "entity":
        found, _ = lookups.entity(term, d)
        for e in found:
            typer.echo(f"  {e['label']}: {e['description'][:80]}  {e['url']}")
    elif kind == "arxiv":
        result, _ = lookups.arxiv(term, d)
        typer.echo(f"{result['total']} papers")
        for p in result["papers"]:
            typer.echo(f"  arXiv:{p['id']} {p['title'][:90]}")
    else:
        raise typer.BadParameter("kind must be web, entity or arxiv")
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
        raise typer.BadParameter("scout-eval needs mock sources (it uses the answer key).")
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
        checklist=_scout_checklist(settings),
        purpose="scout-eval",
    )
    terms = {c.term for c in found}

    typer.echo(f"Scout eval {d}, batch size {batch_size}:")
    typer.echo(f"  planted terms found  {len(present & terms)}/{len(present)}")
    typer.echo(f"  missed               {', '.join(sorted(present - terms)) or '-'}")
    typer.echo(f"  other terms          {', '.join(sorted(terms - present)) or '-'}")
    _print_llm_usage(conn, before)
    conn.close()


@app.command("checklist-report")
def checklist_report(
    baseline: Annotated[str, typer.Option(help="DB of the run to compare with.")],
    out: Annotated[str, typer.Option(help="Folder for report.md and the .jsonl exports.")],
    compare: Annotated[
        str | None, typer.Option(help="DB of an earlier checklist run, for publish days.")
    ] = None,
) -> None:
    """Mock mode only: a markdown report on the checklist answers, vs a baseline run."""
    from pathlib import Path

    from slangking.checklist_report import build_report, jsonl, trace_jsonl

    settings = get_settings()
    if not settings.use_mock_sources:
        raise typer.BadParameter("checklist-report uses the mock answer key.")
    conn = db.connect(settings.database)
    base = sqlite3.connect(f"file:{baseline}?mode=ro", uri=True)  # read-only: never changed
    base.row_factory = sqlite3.Row
    other = None
    if compare:
        other = sqlite3.connect(f"file:{compare}?mode=ro", uri=True)
        other.row_factory = sqlite3.Row
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(build_report(conn, base, other))
    (folder / "checklist_runs.jsonl").write_text(jsonl(conn))
    (folder / "agent_trace.jsonl").write_text(trace_jsonl(conn))
    typer.echo(f"Wrote report.md, checklist_runs.jsonl and agent_trace.jsonl in {folder}")


@app.command()
def trace(
    term: Annotated[str, typer.Option(help="The term, as stored (lowercase).")],
    out: Annotated[str | None, typer.Option(help="Markdown file; default: print it.")] = None,
) -> None:
    """One term's full story: what the Scout, Investigator and Decoder saw, thought and did."""
    from pathlib import Path

    from slangking.trace_report import term_story

    story = term_story(db.connect(get_settings().database), term.lower())
    if out:
        Path(out).write_text(story)
        typer.echo(f"Wrote {out}")
    else:
        typer.echo(story)


def _scout_checklist(settings: Settings) -> Checklist:
    reserved = {"other", *ScoutTermHead.model_fields, *ScoutVerdict.model_fields}
    return load_checklist(settings.scout_checklist, settings.knobs_path, "scout", SCOUT_SIGNALS,
                          reserved)  # fmt: skip


def _investigator_checklist(settings: Settings) -> Checklist:
    reserved = {"other", *RisingVerdict.model_fields}
    return load_checklist(settings.investigator_checklist, settings.knobs_path, "investigator",
                          INVESTIGATOR_SIGNALS, reserved)  # fmt: skip


def _models(settings: Settings) -> Models:
    """Models for an agent: the loop at default effort (real decisions), the forced final
    answer at low effort."""
    return Models(
        agent=get_chat_model(settings),
        conclude=get_chat_model(settings, effort="low"),
        provider=settings.llm_provider,
        name=settings.model_name,
    )


def _lookups(settings: Settings, conn, lock: threading.Lock) -> Lookups:
    live = settings.lookups == "live"
    if live and settings.llm_provider != "anthropic":
        raise typer.BadParameter("Live web lookups use Anthropic web search (LLM_PROVIDER).")
    return make_lookups(
        conn,
        settings.lookups,
        get_chat_model(settings, effort="low") if live else None,  # mock: no LLM at all
        load_domains(settings.web_domains_path),
        settings.web_max_searches,
        settings.lookup_cache_days,
        lock,
        settings.web_searches_per_term,
    )


def _require_known(conn, term: str) -> None:
    if term not in db.known_terms(conn):
        raise typer.BadParameter(f"'{term}' is not a candidate yet. Run `slangking daily` first.")


def _print_step(node: str, update: dict) -> None:
    """Live trace of an agent: what it decided and what the tools returned."""
    if node == "agent":
        msg = update["messages"][-1]
        for call in msg.tool_calls:
            args = ", ".join(f"{k}={v!r}" for k, v in call["args"].items())
            typer.echo(f"→ agent calls {call['name']}({args[:300]})")
        if not msg.tool_calls:
            typer.echo(f"→ agent stops without answering: {msg.text[:200]}")
    elif node == "tools":
        for msg in update["messages"]:
            lines = msg.text.splitlines()
            if len(lines) > 8:  # long result: show the first lines and the last one
                lines = lines[:6] + ["..."] + lines[-1:]
            for line in lines:
                typer.echo(f"    {line[:120]}")
    elif node == "force":
        typer.echo("→ force: one structured call for the final answer")


def _answer_key(term: str) -> str:
    """Mock mode: what a good Investigator should conclude. Matches name variants."""
    for key, planted in PLANTED_BY_TERM.items():
        if same_term(term, key):
            return planted.expected
    for key, fixed in FIXED_TERMS.items():
        if same_term(term, key):
            return fixed.expected
    return "not planted (the Scout found it on its own)"


def _print_llm_usage(conn, after_id: int) -> None:
    for r in db.llm_usage_since(conn, after_id):
        typer.echo(
            f"  LLM {r['purpose']:<11} calls {r['calls']:>2}   tokens in {r['input_tokens']:>6}"
            f"   out {r['output_tokens']:>5}"
        )


def _sources(settings: Settings, conn) -> tuple[BudgetGuard, BudgetGuard]:
    """X and Bluesky sources, each wrapped in its budget guard."""
    if settings.use_mock_sources:
        x_src, bluesky_src = MockSource("x"), MockSource("bluesky")
    else:
        password = settings.bluesky_app_password
        x_src = OffSource("x")
        bluesky_src = BlueskySource(
            settings.bluesky_handle,
            password.get_secret_value() if password else None,
            settings.bluesky_count_pages_per_day,
        )
    x = BudgetGuard(x_src, conn, settings.x_daily_post_cap, settings.x_cost_per_post)
    bluesky = BudgetGuard(bluesky_src, conn, settings.bluesky_daily_post_cap, 0.0)
    return x, bluesky


if __name__ == "__main__":
    app()
