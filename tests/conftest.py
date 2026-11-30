import pytest

from slangking.config import Settings
from slangking.store import Store


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, x_use_mock=True)


@pytest.fixture
def store() -> Store:
    return Store(":memory:")
