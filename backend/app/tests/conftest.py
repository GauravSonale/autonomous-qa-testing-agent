"""Pytest fixtures and test environment configuration."""

import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Configure isolated test DB and permit local test HTTP server in pytest
_TEST_DIR = Path(tempfile.mkdtemp(prefix="aqa_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["ARTIFACTS_DIR"] = str(_TEST_DIR / "artifacts")
os.environ["ALLOW_LOCALHOST_TESTING"] = "true"
os.environ["AI_MODE"] = "safe_dev"
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "1000"

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
