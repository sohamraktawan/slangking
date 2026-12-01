"""Web API (FastAPI): read-only JSON about candidate terms, plus the one-page frontend.

How FastAPI works here:
- Routes: a decorated function per URL (@app.get("/api/terms")). FastAPI turns the
  function's arguments into URL/query parameters and its return value into JSON.
- response_model: a Pydantic model describing the JSON. FastAPI validates the output
  against it, drops any field not in the model, and documents it at /docs.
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
from slangking.schemas import Check

INDEX_HTML = Path(__file__).parent / "web" / "index.html"


class TermSummary(BaseModel):
    term: str
    first_seen: str
    last_seen: str
    days_seen: int
    accounts: int  # how many different accounts used it (never who)
    meaning: str | None  # None = not investigated yet
    confidence: float | None
    example: str | None
    status: str  # candidate | accepted | watchlist | discarded
    status_reason: str


class DayCount(BaseModel):
    day: str
    posts: int


class TermDetail(BaseModel):
    term: str
    first_seen: str
    last_seen: str
    days_seen: int
    accounts: int
    meaning: str | None
    usage: str | None
    confidence: float | None
    evidence_note: str | None
    examples: list[str]
    posts_per_day: list[DayCount]
    status: str
    status_reason: str
    checks: list[Check]  # the Verifier's grounded checks (no author handles)
    verifier_mode: str | None


class Health(BaseModel):
    ok: bool
    terms: int
    mock: bool


def open_readonly(db_path: Path) -> sqlite3.Connection:
    """mode=ro: the web layer can never change data, even if it has a bug."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def create_app(db_path: Path, mock: bool = False) -> FastAPI:
    app = FastAPI(title="SlangKing", description="Candidate slang terms found by SlangKing.")

    def get_conn() -> Iterator[sqlite3.Connection]:
        conn = open_readonly(db_path)
        try:
            yield conn  # FastAPI runs the request here, then continues below
        finally:
            conn.close()

    Conn = Annotated[sqlite3.Connection, Depends(get_conn)]

    @app.get("/api/health", response_model=Health)
    def health(conn: Conn) -> dict:
        count = conn.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
        return {"ok": True, "terms": count, "mock": mock}

    @app.get("/api/terms", response_model=list[TermSummary])
    def list_terms(conn: Conn) -> list[dict]:
        return db.term_summaries(conn)

    @app.get("/api/terms/{term}", response_model=TermDetail)
    def get_term(term: str, conn: Conn) -> dict:
        detail = db.term_detail(conn, term.lower())
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Unknown term: {term}")
        return detail

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(INDEX_HTML)

    return app
