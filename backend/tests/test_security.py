import pytest

from tests.conftest import make_jpeg


def test_login_is_rate_limited_per_account_and_ip(client, register, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "login_max_failures", 3)
    register("a@example.com", "password123")
    bad = {"email": "a@example.com", "password": "wrong-password"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=bad).status_code == 401
    blocked = client.post("/api/auth/login", json=bad)
    assert blocked.status_code == 429 and "retry-after" in blocked.headers
    # even the right password is refused while locked out
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"}).status_code == 429
    # a different account isn't affected
    register("b@example.com", "password123")
    assert client.post("/api/auth/login", json={"email": "b@example.com", "password": "password123"}).status_code == 200


def test_successful_login_resets_failure_count(client, register, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "login_max_failures", 3)
    register("a@example.com", "password123")
    for _ in range(2):
        client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"}).status_code == 200
    for _ in range(2):
        assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"}).status_code == 401


def test_registration_is_rate_limited(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "register_max_per_hour", 2)
    for i in range(2):
        assert client.post("/api/auth/register", json={"email": f"u{i}@example.com", "password": "password123"}).status_code == 201
    assert client.post("/api/auth/register", json={"email": "u9@example.com", "password": "password123"}).status_code == 429


def test_overlong_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "x" * 80})
    assert r.status_code == 422


def test_change_password(client, register):
    headers = register("a@example.com", "password123")
    url = "/api/auth/change-password"
    assert client.post(url, headers=headers, json={"current_password": "wrong", "new_password": "newpassword1"}).status_code == 400
    assert client.post(url, headers=headers, json={"current_password": "password123", "new_password": "short"}).status_code == 422
    assert client.post(url, headers=headers, json={"current_password": "password123", "new_password": "newpassword1"}).status_code == 204
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "newpassword1"}).status_code == 200


def test_delete_account_removes_everything(client, register):
    headers = register("a@example.com", "password123")
    item = client.post("/api/wardrobe/upload", headers=headers, files={"file": ("x.jpg", make_jpeg(), "image/jpeg")}).json()["created"][0]
    client.post("/api/outfits/", headers=headers, json={"item_ids": [item["id"]]})
    client.post("/api/libraries/", headers=headers, json={"name": "L"})

    assert client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "nope"}).status_code == 400
    assert client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "password123"}).status_code == 204

    assert client.get("/api/auth/me", headers=headers).status_code == 401
    from app.db.session import SessionLocal
    from app.models import Library, Outfit, OutfitItem, User, WardrobeItem

    with SessionLocal() as db:
        for model in (User, WardrobeItem, Outfit, OutfitItem, Library):
            assert db.query(model).count() == 0, model.__name__
    # the email is free to register again
    assert client.post("/api/auth/register", json={"email": "a@example.com", "password": "password123"}).status_code == 201


def test_demo_account_cannot_be_deleted_or_have_password_changed(client, register):
    from app.core.config import get_settings

    headers = register(get_settings().demo_email, "password123")
    assert client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "password123"}).status_code == 403
    body = {"current_password": "password123", "new_password": "hijacked123"}
    assert client.post("/api/auth/change-password", headers=headers, json=body).status_code == 403


def test_health_checks_database(client, monkeypatch):
    assert client.get("/api/health").json() == {"status": "ok", "database": "up"}

    import app.main as main

    class Broken:
        def __enter__(self):
            raise RuntimeError("db down")

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(main, "SessionLocal", lambda: Broken())
    r = client.get("/api/health")
    assert r.status_code == 503 and r.json()["database"] == "down"


def test_security_headers_present(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"


def test_production_refuses_default_or_weak_jwt_secret():
    from pydantic import ValidationError

    from app.core.config import DEFAULT_JWT_SECRET, Settings

    for secret in (DEFAULT_JWT_SECRET, "short"):
        with pytest.raises(ValidationError):
            Settings(environment="production", jwt_secret=secret)
    assert Settings(environment="production", jwt_secret="x" * 40).environment == "production"
    assert Settings(environment="development", jwt_secret=DEFAULT_JWT_SECRET).environment == "development"  # dev stays easy


def test_cors_does_not_allow_arbitrary_origin(client):
    r = client.options(
        "/api/auth/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in r.headers


def test_legacy_postgres_url_scheme_is_normalized():
    from app.core.config import Settings

    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql://u:p@h/db"
    assert Settings(database_url="postgresql://u:p@h/db").database_url == "postgresql://u:p@h/db"


def test_demo_account_is_read_only(client, register):
    from app.core.config import get_settings

    demo = register(get_settings().demo_email, "password123")
    files = {"file": ("x.jpg", make_jpeg(), "image/jpeg")}
    assert client.post("/api/wardrobe/upload", headers=demo, files=files).status_code == 403
    assert client.post("/api/libraries/", headers=demo, json={"name": "x"}).status_code == 403
    assert client.delete("/api/outfits/1", headers=demo).status_code == 403
    assert client.patch("/api/wardrobe/1", headers=demo, json={"category": "top"}).status_code == 403
    # browsing and trying suggestions still work
    assert client.get("/api/wardrobe/", headers=demo).status_code == 200


def test_lockout_is_stored_in_the_database(client, register, monkeypatch):
    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.models import RateEvent

    monkeypatch.setattr(get_settings(), "login_max_failures", 2)
    register("a@example.com", "password123")
    client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    with SessionLocal() as db:
        assert db.query(RateEvent).filter(RateEvent.key.like("login:%")).count() == 1
