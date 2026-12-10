import io
import os
import tempfile
import zipfile

_tmp = tempfile.mkdtemp(prefix="outfit-ai-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"

os.environ["JWT_SECRET"] = "test-secret-not-for-production"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.db.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_jpeg(color=(30, 60, 120), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.fixture
def register(client):
    def _register(email="user@example.com", password="password123", name="Test User"):
        r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _register


@pytest.fixture
def auth(register):
    return register()

