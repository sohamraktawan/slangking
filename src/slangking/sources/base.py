"""What every post source (mock, X, Bluesky) looks like to the rest of the code."""

from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel

Platform = Literal["x", "bluesky"]


# A post asks what a term means if it contains one of these phrases. One definition for the
# Scout, both agents and every source.
QUESTION_PHRASES = (
    "what does",
    "what's a",
    "what is a",
    "meaning of",
    "why is everyone saying",
    "who started saying",
)


def is_question(text: str) -> bool:
    """'what does "context goblin" mean?' -> True; 'I'm a context goblin' -> False."""
    text = text.lower()
    return any(phrase in text for phrase in QUESTION_PHRASES)


def post_key(platform: str, post_id: str) -> str:
    """The short id agents see and copy, e.g. 'x:abc123'. Bluesky ids are long at:// URIs
    (at://did:plc:.../app.bsky.feed.post/3lxyz...): the last part is unique enough for us."""
    if post_id.startswith("at://"):
        post_id = post_id.rsplit("/", 1)[-1]
    return f"{platform}:{post_id}"


class SearchRefused(RuntimeError):
    """The platform refused a call without a login (e.g. Bluesky search answering 403)."""


class Post(BaseModel):
    platform: Platform
    id: str
    author_id: str
    author_handle: str
    author_created_at: datetime  # account age helps spot bots
    text: str
    created_at: datetime


class Account(BaseModel):
    """An author's public profile. Used by agents for context; never shown on the website."""

    platform: Platform
    handle: str
    bio: str
    followers: int
    created_at: datetime


class Source(Protocol):
    """Any class with these methods can be a source. Mock and real clients both fit."""

    platform: Platform
    # Highest per-day count this source can report (None = exact). Bluesky counts by reading
    # search pages, so busy days are capped and mean "at least this many".
    count_cap: int | None

    def search(self, query: str, limit: int, day: date) -> list[Post]:
        """Up to `limit` posts matching `query`, posted on `day`."""
        ...

    def user_posts(self, handle: str, limit: int, day: date) -> list[Post]:
        """Up to `limit` posts by `handle`, posted on `day`."""
        ...

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        """Posts containing `term` on `day`. questions=True: posts asking what it means."""
        ...

    def count_term(self, term: str, since: date, until: date, questions: bool = False) -> dict:
        """Posts per day containing `term`, {"YYYY-MM-DD": n}, one call for the whole range.
        (X has a counts endpoint for this; it returns numbers, not posts.)"""
        ...

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        """Replies to one post. (`post_text` is only used by the mock; real clients use the id.)"""
        ...

    def user_profile(self, handle: str) -> Account:
        """The author's profile: bio, followers, account age."""
        ...
