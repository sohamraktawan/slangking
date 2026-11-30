"""What every post source (mock, X, Bluesky) looks like to the rest of the code."""

from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel

Platform = Literal["x", "bluesky"]


class Post(BaseModel):
    platform: Platform
    id: str
    author_id: str
    author_handle: str
    author_created_at: datetime  # account age helps spot bots later
    text: str
    created_at: datetime


class Source(Protocol):
    """Any class with these two methods can be a source. Mock and real clients both fit."""

    platform: Platform

    def search(self, query: str, limit: int, day: date) -> list[Post]:
        """Up to `limit` posts matching `query`, posted on `day`."""
        ...

    def user_posts(self, handle: str, limit: int, day: date) -> list[Post]:
        """Up to `limit` posts by `handle`, posted on `day`."""
        ...

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        """Posts containing `term` on `day`. questions=True: posts asking what it means."""
        ...

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        """Replies to one post. (`post_text` is only used by the mock; real clients use the id.)"""
        ...
