import os
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

_test_db = TemporaryDirectory(prefix="quantx-tests-")
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_test_db.name) / "tests.db").as_posix()

os.environ["LIVE_FEEDS_ENABLED"] = "false"

from app.main import app
from app.database.session import init_db, engine


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    init_db()
    yield
    engine.dispose()
    _test_db.cleanup()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
