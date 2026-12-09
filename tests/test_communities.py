from pathlib import Path

import pytest
from pydantic import ValidationError

from slangking.communities import load_communities


def test_real_config_loads() -> None:
    communities = load_communities(Path("config/communities.yaml"))
    names = {c.name for c in communities}
    assert {"ai_twitter", "general_confusion"} <= names
    assert all(c.daily_post_budget > 0 for c in communities)


def test_bad_config_fails_early(tmp_path: Path) -> None:
    bad = tmp_path / "communities.yaml"
    bad.write_text("communities:\n  broken:\n    x_queries: [foo]\n")  # no budget
    with pytest.raises(ValidationError):
        load_communities(bad)
