"""Load the communities to read from config/communities.yaml."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class Community(BaseModel):
    name: str
    x_accounts: list[str] = []
    x_queries: list[str] = []
    bluesky_accounts: list[str] = []
    daily_post_budget: int = Field(gt=0)


def load_communities(path: Path) -> list[Community]:
    """Read and validate the YAML file. A bad entry raises a pydantic ValidationError."""
    data = yaml.safe_load(path.read_text())
    return [Community(name=name, **entry) for name, entry in data["communities"].items()]
