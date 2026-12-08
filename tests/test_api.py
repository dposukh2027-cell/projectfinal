from tests.conftest import token


def test_health_and_version_contract(client):
    assert client.get("/health").json()["ready"] is True
    assert client.get("/version").json()["version"] == "1.0.0"


def test_client_registration_creates_account_and_rejects_duplicate(client):
    registration = {"username": "New.Client_1", "password": "safe-password-123"}
    created = client.post("/api/auth/register", json=registration)
    assert created.status_code == 201
    assert created.json()["role"] == "client"
    assert client.post("/api/auth/register", json={"username": "new.client_1", "password": "another-password"}).status_code == 409
    headers = {"Authorization": f"Bearer {created.json()['access_token']}"}
    ticket = client.post("/api/tickets", headers=headers, json={"title": "My new request", "description": "I need help with my customer account."})
    assert ticket.status_code == 201
    assert ticket.json()["owner_id"] > 0


def test_client_registration_validates_username_and_password(client):
    response = client.post("/api/auth/register", json={"username": "x", "password": "short"})
    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "validation_error"


def test_ticket_creation_idempotency_and_owner_authorization(client):
    first_token = token(client, "client-one", "client-password")
    other_token = token(client, "client-two", "second-password")
    headers = {"Authorization": f"Bearer {first_token}", "Idempotency-Key": "request-123"}
    body = {"title": "Payment failed", "description": "My payment failed when paying invoice."}
    first = client.post("/api/tickets", headers=headers, json=body)
    second = client.post("/api/tickets", headers=headers, json=body)
    assert first.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    denied = client.get(f"/api/tickets/{first.json()['id']}", headers={"Authorization": f"Bearer {other_token}"})
    assert denied.status_code == 403
    assert denied.json()["error"]["kind"] == "forbidden"


def test_short_ticket_description_is_accepted_and_flagged_for_more_information(client):
    client_token = token(client, "client-one", "client-password")
    response = client.post(
        "/api/tickets",
        headers={"Authorization": f"Bearer {client_token}"},
        json={"title": "Розкажи рецепт борща", "description": "Покроково розкажи"},
    )
    assert response.status_code == 201
    assert response.json()["triage"]["missing_info"] is True


def test_agent_transition_audit_and_reply_versions(client):
    client_token = token(client, "client-one", "client-password")
    agent_token = token(client, "agent-one", "agent-password")
    created = client.post("/api/tickets", headers={"Authorization": f"Bearer {client_token}"}, json={"title": "App crash", "description": "The app crashes after sign in."}).json()
    headers = {"Authorization": f"Bearer {agent_token}"}
    updated = client.patch(f"/api/tickets/{created['id']}", headers=headers, json={"status": "in_progress", "suggested_reply": "We are investigating this crash now."})
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["reply_versions"][-1]["edited"] is True
    client_headers = {"Authorization": f"Bearer {client_token}"}
    private_view = client.get(f"/api/tickets/{created['id']}", headers=client_headers).json()
    assert private_view["reply_versions"] == []
    assert "після перевірки" in private_view["triage"]["suggested_reply"]
    unresolved = client.patch(f"/api/tickets/{created['id']}", headers=headers, json={"status": "resolved"})
    assert unresolved.status_code == 400
    assert unresolved.json()["error"]["kind"] == "reply_required"
    assert client.post(f"/api/tickets/{created['id']}/approve", headers=headers).status_code == 200
    client_reply = client.get(f"/api/tickets/{created['id']}", headers=client_headers).json()
    assert client_reply["reply_versions"][-1]["approved"] is True
    assert client_reply["reply_versions"][-1]["edited"] is True
    assert client_reply["reply_versions"][-1]["body"] == "We are investigating this crash now."
    resolved = client.patch(f"/api/tickets/{created['id']}", headers=headers, json={"status": "resolved"})
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    client_view = client.get(f"/api/tickets/{created['id']}", headers=client_headers)
    assert client_view.json()["status"] == "resolved"
    assert client.get("/api/stats", headers=headers).json()["statuses"]["resolved"] == 1


def test_invalid_input_returns_common_error_envelope(client):
    response = client.post("/api/tickets", json={"title": "", "description": "short"})
    assert response.status_code == 401
    authenticated = token(client, "client-one", "client-password")
    invalid = client.post("/api/tickets", headers={"Authorization": f"Bearer {authenticated}"}, json={"title": "", "description": "short"})
    assert invalid.status_code == 422
    assert set(invalid.json()["error"]) == {"kind", "message", "retryable", "request_id"}
