from sqlalchemy import select

from conftest import assert_problem


def test_login(client, data):
    response = client.post(
        "/api/v1/sessions", json={"email": "librarian@example.test", "password": "demo1234"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "librarian"
    assert body["token_type"] == "bearer"
    response = client.get(
        f"/api/v1/users/{data['librarian']}",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert response.status_code == 200
    assert response.json()["email"] == "librarian@example.test"
    assert "password_hash" not in response.json()


def test_wrong_password(client):
    response = client.post(
        "/api/v1/sessions", json={"email": "librarian@example.test", "password": "wrong"}
    )
    assert_problem(response, 401)
    assert response.headers["www-authenticate"] == "Bearer"


def test_registration(client, connection):
    from backend.models import Reader, User
    from backend.auth import verify_password

    response = client.post(
        "/api/v1/users",
        json={"email": "new@example.test", "password": "demo1234", "full_name": "Новый Читатель"},
    )
    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"/api/v1/users/{body['id']}"
    assert body["role"] == "reader"
    assert "password_hash" not in body
    hashed = connection.scalar(select(User.password_hash).where(User.id == body["id"]))
    assert hashed.startswith("$argon2id$") and verify_password("demo1234", hashed)
    assert (
        connection.scalar(select(Reader.full_name).where(Reader.id == body["reader_id"]))
        == "Новый Читатель"
    )


def test_duplicate_email(client):
    response = client.post(
        "/api/v1/users",
        json={
            "email": "ivanov@example.test",
            "password": "demo1234",
            "full_name": "Другой Читатель",
        },
    )
    assert_problem(response, 409)


def test_invalid_registration(client):
    body = assert_problem(client.post("/api/v1/users", json={}), 422)
    assert {error["field"] for error in body["errors"]} == {"email", "password", "full_name"}


def test_missing_token(client):
    response = client.get("/api/v1/publications")
    assert_problem(response, 401)
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_token(client):
    assert_problem(
        client.get("/api/v1/publications", headers={"Authorization": "Bearer invalid"}), 401
    )


def test_reader_permissions(client, reader, data):
    assert client.get("/api/v1/publications", headers=reader).status_code == 200
    assert_problem(client.get("/api/v1/readers", headers=reader), 403)
    assert_problem(client.get("/api/v1/statistics", headers=reader), 403)
    assert_problem(client.get(f"/api/v1/users/{data['librarian']}", headers=reader), 403)
