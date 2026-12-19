from unittest.mock import MagicMock
from datetime import datetime

from sqlalchemy.exc import OperationalError

from SourceCode.database import get_db
from SourceCode.models import SupportTicket, User
from SourceCode.main import app, get_current_user, get_ticket_store
from SourceCode.crud import TicketStore


def sample_ticket():
    return SupportTicket(
        id=42,
        title="Mock ticket",
        description="A mocked support issue",
        category="General",
        priority="Low",
        status="Open",
        user_id=77,
        created_at=datetime(2026, 12, 18),
        updated_at=datetime(2026, 12, 18),
    )


def install_mocks(store):
    mock_user = User(id=77, name="Mock User", email="mock@example.com", password="not-returned", role="user", is_active=True)
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_ticket_store] = lambda: store


def test_mock_get_success(client):
    store = MagicMock(spec=TicketStore)
    store.list_for_user.return_value = [sample_ticket()]
    install_mocks(store)
    response = client.get("/tickets")
    assert response.status_code == 200
    assert response.json()[0]["id"] == 42
    store.list_for_user.assert_called_once_with(77)


def test_mock_get_not_found(client):
    store = MagicMock(spec=TicketStore)
    store.get_by_id.return_value = None
    install_mocks(store)
    response = client.get("/tickets/404")
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found"


def test_mock_post_ticket_creation(client):
    store = MagicMock(spec=TicketStore)
    store.create.return_value = sample_ticket()
    install_mocks(store)
    response = client.post("/tickets", json={
        "title": "Mock ticket",
        "description": "A mocked support issue",
        "category": "General",
        "priority": "Low",
    })
    assert response.status_code == 201
    assert response.json()["user_id"] == 77
    store.create.assert_called_once()


def test_e05_mocked_exception_returns_safe_server_error(client):
    store = MagicMock(spec=TicketStore)
    store.create.side_effect = RuntimeError("controlled test failure")
    install_mocks(store)
    response = client.post("/tickets", json={
        "title": "Mock ticket",
        "description": "A mocked support issue",
        "category": "General",
        "priority": "Low",
    })
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}
    assert "controlled test failure" not in response.text


def test_e01_database_failure_during_ticket_creation(client, caplog):
    store = MagicMock(spec=TicketStore)
    store.create.side_effect = OperationalError("insert", {}, RuntimeError("database unavailable"))
    install_mocks(store)
    response = client.post("/tickets", json={
        "title": "Database failure test",
        "description": "Controlled create failure",
        "category": "Technical",
        "priority": "Low",
    })
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}
    assert "Unexpected application exception" in caplog.text


def test_e02_database_failure_during_ticket_retrieval(client):
    store = MagicMock(spec=TicketStore)
    store.list_for_user.side_effect = OperationalError("select", {}, RuntimeError("database unavailable"))
    install_mocks(store)
    response = client.get("/tickets")
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}


def test_e03_unexpected_exception_during_ticket_update(client):
    store = MagicMock(spec=TicketStore)
    store.get_by_id.return_value = sample_ticket()
    store.update.side_effect = RuntimeError("controlled update failure")
    install_mocks(store)
    response = client.patch("/tickets/42", json={"priority": "High"})
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}


def test_e04_unexpected_exception_during_ticket_deletion(client):
    store = MagicMock(spec=TicketStore)
    store.get_by_id.return_value = sample_ticket()
    store.delete.side_effect = RuntimeError("controlled deletion failure")
    install_mocks(store)
    response = client.delete("/tickets/42")
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}


def test_e06_database_dependency_failure_is_handled(client):
    mock_user = User(id=77, name="Mock User", email="mock@example.com", password="not-returned", role="user", is_active=True)
    app.dependency_overrides[get_current_user] = lambda: mock_user

    def failing_database_dependency():
        raise RuntimeError("controlled database dependency failure")

    app.dependency_overrides[get_db] = failing_database_dependency
    response = client.get("/dashboard")
    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred"}
    assert "controlled database dependency failure" not in response.text