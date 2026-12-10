def test_register_and_me(client, register):
    headers = register("a@example.com", "password123", "Ada")
    r = client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "a@example.com"
    assert r.json()["full_name"] == "Ada"


def test_duplicate_email_rejected(client, register):
    register("a@example.com")
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 409


def test_duplicate_email_is_case_insensitive(client, register):
    register("Ada@Example.com")
    r = client.post("/api/auth/register", json={"email": "ada@example.com", "password": "password123"})
    assert r.status_code == 409


def test_login_is_case_insensitive(client, register):
    register("Ada@Example.com", "password123")
    r = client.post("/api/auth/login", json={"email": "ADA@example.COM", "password": "password123"})
    assert r.status_code == 200


def test_login_wrong_password(client, register):
    register("a@example.com", "password123")
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_login_unknown_user_same_error_as_wrong_password(client, register):
    register("a@example.com", "password123")
    wrong_pw = client.post("/api/auth/login", json={"email": "a@example.com", "password": "nope-nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


def test_short_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "short"})
    assert r.status_code == 422


def test_protected_routes_require_token(client):
    for path in ("/api/auth/me", "/api/wardrobe/", "/api/outfits/", "/api/libraries/"):
        assert client.get(path).status_code == 401, path


def test_garbage_token_rejected(client):
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
