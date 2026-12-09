from collections.abc import Callable

import pytest

from slangking.config import Settings


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    """Build validated Settings that ignore the developer's real .env file."""
    return lambda **overrides: Settings(_env_file=None, **overrides)
