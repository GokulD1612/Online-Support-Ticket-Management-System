import logging

from .conftest import register_and_login
from SourceCode.database import get_db
from SourceCode.main import app
from SourceCode.models import User
from SourceCode.auth import hash_password


def ticket_payload(**overrides):
    payload = {
        "title": "Cannot access email",
        "description": "The mail application returns an access error.",
        "category": "Technical",
        "priority": "Medium",
    }
    payload.update(overrides)
    return payload


def test_registration_login_and_password_is_not_returned(client):
    response = client.post("/register", json={"name": "Asha Rao", "email": "asha@example.com", "password": "Support@123"})
    assert response.status_code == 201
    assert response.json()["role"] == "user"
    assert "password" not in response.json()
    assert client.post("/login", json={"email": "asha@example.com", "password": "Support@123"}).status_code == 200


def test_registration_validation_duplicate_and_admin_role_rejected(client):
    invalid_email = client.post("/register", json={"name": "A", "email": "not-an-email", "password": "Support@123"})
    assert invalid_email.status_code == 422
    role_attempt = client.post("/register", json={"name": "A", "email": "a@example.com", "password": "Support@123", "role": "admin"})
    assert role_attempt.status_code == 422
    blank_name = client.post("/register", json={"name": "   ", "email": "blank@example.com", "password": "Support@123"})
    assert blank_name.status_code == 422
    data = {"name": "A", "email": "a@example.com", "password": "Support@123"}
    assert client.post("/register", json=data).status_code == 201
    assert client.post("/register", json=data).status_code == 409


def test_failed_login_and_unauthenticated_access(client):
    assert client.get("/dashboard").status_code == 401
    assert client.post("/login", json={"email": "nobody@example.com", "password": "WrongPass"}).status_code == 401


def test_ticket_crud_dashboard_cache_and_logout(client):
    user_id = register_and_login(client)
    created = client.post("/tickets", json=ticket_payload())
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    assert created.json()["user_id"] == user_id
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["total_tickets"] == 1
    assert dashboard.json()["welcome_message"] == f"Welcome Test User (User ID: {user_id})"
    assert len(client.get("/tickets").json()) == 1
    assert client.get(f"/tickets/{ticket_id}").status_code == 200
    replaced = client.put(f"/tickets/{ticket_id}", json=ticket_payload(priority="High"))
    assert replaced.status_code == 200
    patched = client.patch(f"/tickets/{ticket_id}", json={"title": "Updated title"})
    assert patched.status_code == 200
    assert patched.json()["priority"] == "High"
    assert patched.json()["description"] == ticket_payload()["description"]
    assert client.delete(f"/tickets/{ticket_id}").status_code == 200
    assert client.post("/logout").status_code == 200
    assert client.get("/tickets").status_code == 401


def test_ticket_validation_not_found_and_other_user_is_hidden(client):
    register_and_login(client)
    assert client.post("/tickets", json=ticket_payload(priority="Urgent")).status_code == 422
    assert client.post("/tickets", json=ticket_payload(description="")).status_code == 422
    assert client.post("/tickets", json=ticket_payload(description="   ")).status_code == 422
    assert client.get("/tickets/9876").status_code == 404
    created = client.post("/tickets", json=ticket_payload()).json()
    client.post("/logout")
    register_and_login(client, email="second@example.com")
    assert client.get(f"/tickets/{created['id']}").status_code == 404
    assert client.patch(f"/tickets/{created['id']}", json={"priority": "High"}).status_code == 404
    assert client.delete(f"/tickets/{created['id']}").status_code == 404


def test_patch_rejects_empty_or_null_updates(client):
    register_and_login(client)
    ticket_id = client.post("/tickets", json=ticket_payload()).json()["id"]
    assert client.patch(f"/tickets/{ticket_id}", json={}).status_code == 422
    assert client.patch(f"/tickets/{ticket_id}", json={"priority": None}).status_code == 422


def test_admin_authorization_dashboard_users_and_ticket_updates(client, caplog):
    caplog.set_level(logging.INFO, logger="support_tickets")
    register_and_login(client)
    client.post("/tickets", json=ticket_payload())
    client.post("/logout")
    db_dependency = app.dependency_overrides[get_db]
    db = next(db_dependency())
    try:
        db.add(User(name="Admin", email="admin@example.com", password=hash_password("AdminPass@123"), role="admin"))
        db.commit()
    finally:
        db.close()
    client.post("/login", json={"email": "admin@example.com", "password": "AdminPass@123"})
    assert client.get("/admin/dashboard").json()["total_tickets"] == 1
    assert "Administrator accessed dashboard: admin_id=" in caplog.text
    users = client.get("/admin/users")
    assert users.status_code == 200
    assert all("password" not in user for user in users.json())
    assert "Administrator retrieved users: admin_id=" in caplog.text
    all_tickets = client.get("/admin/tickets")
    assert all_tickets.status_code == 200
    assert "Administrator retrieved all tickets: admin_id=" in caplog.text
    ticket_id = all_tickets.json()[0]["id"]
    assert client.get(f"/tickets/{ticket_id}").status_code == 200
    assert "Administrator retrieved ticket: ticket_id=" in caplog.text
    updated = client.patch(f"/admin/tickets/{ticket_id}", json={"status": "In Progress", "priority": "High"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "In Progress"
    assert client.patch(f"/admin/tickets/{ticket_id}", json={"status": "Waiting"}).status_code == 422


def test_normal_user_cannot_access_admin_endpoints(client):
    register_and_login(client)
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/users").status_code == 403
    assert client.patch("/admin/tickets/1", json={"priority": "High"}).status_code == 403


def test_admin_can_view_all_tickets_on_regular_list(client, caplog):
    caplog.set_level(logging.INFO, logger="support_tickets")
    register_and_login(client)
    client.post("/tickets", json=ticket_payload())
    client.post("/logout")
    db = next(app.dependency_overrides[get_db]())
    try:
        db.add(User(name="Admin", email="admin@example.com", password=hash_password("AdminPass@123"), role="admin"))
        db.commit()
    finally:
        db.close()
    client.post("/login", json={"email": "admin@example.com", "password": "AdminPass@123"})
    assert len(client.get("/tickets").json()) == 1
    assert len(client.get("/tickets").json()) == 1
    assert "Administrator retrieved tickets: admin_id=" in caplog.text
    assert "Administrator retrieved tickets from cache: admin_id=" in caplog.text


def test_user_ticket_creation_invalidates_admin_all_ticket_cache(client):
    register_and_login(client)
    assert client.post("/tickets", json=ticket_payload()).status_code == 201
    client.post("/logout")

    db = next(app.dependency_overrides[get_db]())
    try:
        db.add(User(name="Admin", email="admin@example.com", password=hash_password("AdminPass@123"), role="admin"))
        db.commit()
    finally:
        db.close()

    client.post("/login", json={"email": "admin@example.com", "password": "AdminPass@123"})
    assert len(client.get("/tickets").json()) == 1
    client.post("/logout")

    register_and_login(client, email="second@example.com")
    assert client.post("/tickets", json=ticket_payload(title="Second user's ticket")).status_code == 201
    client.post("/logout")

    client.post("/login", json={"email": "admin@example.com", "password": "AdminPass@123"})
    assert len(client.get("/tickets").json()) == 2