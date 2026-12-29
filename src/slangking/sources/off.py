"""A source that is switched off: it returns nothing. Used for X while we run on real
Bluesky only, so agents simply see "no X data" instead of fake posts."""

from datetime import date, timedelta

from slangking.sources.base import Account, Platform, Post


class OffSource:
    count_cap = None

    def __init__(self, platform: Platform):
        self.platform = platform

    def search(self, query: str, limit: int, day: date) -> list[Post]:
        return []

    def user_posts(self, handle: str, limit: int, day: date) -> list[Post]:
        return []

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        return []

    def count_term(self, term: str, since: date, until: date, questions: bool = False) -> dict:
        days = (until - since).days + 1
        return {(since + timedelta(days=i)).isoformat(): 0 for i in range(days)}

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        return []

    def user_profile(self, handle: str) -> Account:
        raise LookupError(f"{self.platform} is switched off")
