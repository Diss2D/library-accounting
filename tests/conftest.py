import os
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


@pytest.fixture(scope="session")
def application():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.exit("Укажите TEST_DATABASE_URL для отдельной тестовой базы")

    parsed = make_url(url)
    if parsed.drivername != "postgresql+psycopg" or parsed.database != "library_accounting_test":
        pytest.exit("Для тестов разрешена только PostgreSQL library_accounting_test")

    # Настройки должны быть заданы до импорта приложения.
    os.environ["DATABASE_URL"] = url
    os.environ["JWT_SECRET"] = "local-test-secret-not-for-production-2026"
    os.environ["FRONTEND_ORIGIN"] = "http://localhost:5173"

    from backend.database import engine
    from backend.main import app
    from backend.models import Copy, Loan, Publication, Reader, User

    if engine.url != parsed:
        pytest.exit("Приложение подключено не к тестовой базе")
    with engine.connect() as connection:
        if connection.scalar(text("SELECT current_database()")) != "library_accounting_test":
            pytest.exit("Подключение к неверной базе")
        if connection.scalar(text("SELECT version_num FROM alembic_version")) != "0001_initial":
            pytest.exit("Сначала примените миграции к тестовой базе")
        for model in (Copy, Loan, Publication, Reader, User):
            if connection.scalar(select(func.count()).select_from(model)):
                pytest.exit("Тестовая база должна быть пустой (кроме alembic_version)")
    yield app, engine
    engine.dispose()


@pytest.fixture(scope="session")
def password_hash(application):
    from backend.auth import hash_password

    return hash_password("demo1234")


@pytest.fixture
def connection(application):
    _, engine = application
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            yield conn
        finally:
            transaction.rollback()


@pytest.fixture
def data(connection, password_hash):
    from backend.models import Copy, Loan, Publication, Reader, User

    today = date.today()
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        first = Publication(
            title="Альфа",
            author="Автор А",
            publication_year=1900,
            genre="Роман",
            isbn="9780000000001",
        )
        second = Publication(title="Бета", author="Автор Б", publication_year=1950, genre="Повесть")
        third = Publication(title="Гамма", author="Автор В", publication_year=2000, genre="Роман")
        reader = Reader(full_name="Иванов Иван Иванович", card_number="ЧБ-001")
        other = Reader(full_name="Петров Петр Петрович", card_number="ЧБ-002")
        db.add_all([first, second, third, reader, other])
        db.flush()
        librarian = User(
            email="librarian@example.test", role="librarian", password_hash=password_hash
        )
        user = User(
            email="ivanov@example.test",
            role="reader",
            reader_id=reader.id,
            password_hash=password_hash,
        )
        other_user = User(
            email="petrov@example.test",
            role="reader",
            reader_id=other.id,
            password_hash=password_hash,
        )
        free = Copy(publication_id=first.id, inventory_number="ИНВ-001")
        overdue = Copy(publication_id=first.id, inventory_number="ИНВ-002")
        active = Copy(publication_id=second.id, inventory_number="ИНВ-003")
        returned = Copy(publication_id=second.id, inventory_number="ИНВ-004")
        db.add_all([librarian, user, other_user, free, overdue, active, returned])
        db.flush()
        loans = [
            Loan(
                copy_id=overdue.id,
                reader_id=reader.id,
                loan_date=today - timedelta(days=10),
                due_date=today - timedelta(days=2),
            ),
            Loan(
                copy_id=active.id,
                reader_id=other.id,
                loan_date=today - timedelta(days=1),
                due_date=today + timedelta(days=5),
            ),
            Loan(
                copy_id=returned.id,
                reader_id=reader.id,
                loan_date=today - timedelta(days=8),
                due_date=today - timedelta(days=1),
                return_date=today - timedelta(days=3),
            ),
        ]
        db.add_all(loans)
        db.flush()
        ids = dict(
            first=first.id,
            second=second.id,
            third=third.id,
            reader=reader.id,
            other=other.id,
            librarian=librarian.id,
            user=user.id,
            free=free.id,
            overdue_copy=overdue.id,
            active_copy=active.id,
            returned_copy=returned.id,
            overdue=loans[0].id,
            active=loans[1].id,
            returned=loans[2].id,
        )
        db.commit()
    return ids


@pytest.fixture
def client(application, connection, data):
    from fastapi.testclient import TestClient
    from backend.database import get_db

    app, _ = application

    def test_db():
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app, base_url="http://testserver") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def auth_headers(user_id):
    from backend.auth import create_token

    # Сам вход проверяется отдельно.
    return {"Authorization": f"Bearer {create_token(user_id)}"}


@pytest.fixture
def admin(client, data):
    return auth_headers(data["librarian"])


@pytest.fixture
def reader(client, data):
    return auth_headers(data["user"])


def assert_problem(response, status):
    assert response.status_code == status, response.text
    assert response.headers["content-type"].split(";")[0] == "application/problem+json"
    body = response.json()
    assert body["status"] == status
    assert body["type"] and body["title"] and body["detail"]
    return body
