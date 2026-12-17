import os

from tests.constants import TEST_ENV

os.environ.update(TEST_ENV)

import pytest

from app.services.llm.provider import get_llm


@pytest.fixture(autouse=True)
def fresh_llm():
    """Each test builds its own provider from the settings it sets."""
    get_llm.cache_clear()
    yield
    get_llm.cache_clear()
