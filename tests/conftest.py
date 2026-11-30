from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, database_path=tmp_path / "test.sqlite3", api_key="test-key")
    with TestClient(create_app(settings)) as test_client:
        test_client.headers["X-API-Key"] = "test-key"
        yield test_client


def upload_sample(client, name="claim_01.pdf"):
    return client.post("/documents", files={"file": (name, (ROOT / "samples" / name).read_bytes())})
