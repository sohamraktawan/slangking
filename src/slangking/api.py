"""Web API (FastAPI): read-only JSON about published terms, plus the one-page frontend.

The website shows the published word lists (`publications`): each term's snapshot, made
by publish.py after the word-list check. Plus, behind a toggle, the terms the Investigator
judged not rising or too early, with its reason.

How FastAPI works here:
- Routes: a decorated function per URL (@app.get("/api/terms")). FastAPI turns the
  function's arguments into URL/query parameters and its return value into JSON.
- response_model: a Pydantic model describing the JSON. FastAPI validates the output
  against it, drops any field not in the model, and documents it at /docs. So even if a
  snapshot held something extra, only these fields can leave the server.
- Dependencies: `conn: Conn` asks FastAPI to call get_conn() for each request and pass
  the result in. get_conn opens a connection and closes it after the response is sent.
"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from slangking import db
from slangking.schemas import WebPage

INDEX_HTML = Path(__file__).parent / "web" / "index.html"


class DayPosts(BaseModel):
    day: str
    x: int
    bluesky: int


class DayCount(BaseModel):
    day: str
    count: int


class AccountDay(BaseModel):
    day: str
    sampled: int
    accounts: int
    new: int


class Accounts(BaseModel):
    """Spread numbers (counts and shares only, never who)."""

    days: list[AccountDay]
    posts: int
    accounts: int
    top_account_share: float
    top3_share: float
    new_account_share: float
    distinct_text_share: float


class ReferenceEntry(BaseModel):
    label: str
    description: str
    url: str


class Reference(BaseModel):
    entries: list[ReferenceEntry]
    papers: int


class Signals(BaseModel):
    """The numbers the Investigator's tools measured."""

    posts_per_day: list[DayPosts] = []
    questions_per_day: list[DayCount] = []
    accounts: Accounts | None = None
    web_pages: list[WebPage] = []
    reference: Reference | None = None


class Verdict(BaseModel):
    day: str
    verdict: str
    kind: str
    reason: str
    confidence: float


class TermSummary(BaseModel):
    term: str
    published_on: str
    first_seen: str
    meaning: str
    confidence: float
    other_senses: list[str]
    example: str | None


class TermDetail(BaseModel):
    term: str
    published_on: str
    first_seen: str
    scout_reason: str
    meaning: str
    usage: str
    who_uses_it: str
    other_senses: list[str]
    confidence: float
    evidence_note: str
    examples: list[str]
    sources: list[str]
    investigation: Verdict
    signals: Signals


class JudgedTerm(BaseModel):
    term: str
    status: str  # not_rising | too_early
    first_seen: str
    recheck_on: str | None
    day: str  # when it was judged
    kind: str
    reason: str
    confidence: float


class Health(BaseModel):
    ok: bool
    published: int
    mock: bool


def open_readonly(db_path: Path) -> sqlite3.Connection:
    """mode=ro: the web layer can never change data, even if it has a bug.

    check_same_thread=False: FastAPI may open the connection in one worker thread and close
    it (after the response) in another. Safe here: each request has its own connection and
    uses it from one thread at a time.
    """
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def create_app(db_path: Path, mock: bool = False) -> FastAPI:
    app = FastAPI(title="SlangKing", description="Rising slang terms found by SlangKing.")

    def get_conn() -> Iterator[sqlite3.Connection]:
        conn = open_readonly(db_path)
        try:
            yield conn  # FastAPI runs the request here, then continues below
        finally:
            conn.close()

    Conn = Annotated[sqlite3.Connection, Depends(get_conn)]

    @app.get("/api/health", response_model=Health)
    def health(conn: Conn) -> dict:
        return {"ok": True, "published": len(db.published(conn)), "mock": mock}

    @app.get("/api/terms", response_model=list[TermSummary])
    def list_terms(conn: Conn) -> list[dict]:
        """Published terms, latest list first."""
        return [{**t, "example": (t["examples"] or [None])[0]} for t in db.published(conn)]

    @app.get("/api/terms/{term}", response_model=TermDetail)
    def get_term(term: str, conn: Conn) -> dict:
        for t in db.published(conn):
            if t["term"] == term.lower():
                return t
        raise HTTPException(status_code=404, detail=f"Not published: {term}")

    @app.get("/api/judged", response_model=list[JudgedTerm])
    def judged(conn: Conn) -> list[dict]:
        """Terms judged not rising or too early, with the Investigator's reason."""
        return db.judged_terms(conn)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(INDEX_HTML)

    return app
