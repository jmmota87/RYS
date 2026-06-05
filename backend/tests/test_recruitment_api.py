import os
import time
import uuid
from pathlib import Path

import pytest
import requests


# Core recruitment API regression tests (candidates, clients, work orders, linking, dashboard)
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    frontend_env = Path("/app/frontend/.env")
    if frontend_env.exists():
        for line in frontend_env.read_text().splitlines():
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip()
                break
if not BASE_URL:
    raise RuntimeError("REACT_APP_BACKEND_URL is required for tests")
BASE_URL = BASE_URL.rstrip("/")
API_BASE = f"{BASE_URL}/api"


@pytest.fixture(scope="session")
def api_client():
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


def _uid(prefix: str) -> str:
    return f"TEST_{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.fixture
def created_entities(api_client):
    tracker = {
        "clients": [],
        "candidates": [],
        "orders": [],
        "recruiters": [],
    }
    yield tracker

    # Cleanup order first -> candidates -> clients
    for order_id in tracker["orders"]:
        api_client.delete(f"{API_BASE}/work-orders/{order_id}")

    for candidate_id in tracker["candidates"]:
        api_client.delete(f"{API_BASE}/candidates/{candidate_id}")

    for client_id in tracker["clients"]:
        api_client.delete(f"{API_BASE}/clients/{client_id}")

    for recruiter_id in tracker["recruiters"]:
        api_client.delete(f"{API_BASE}/recruiters/{recruiter_id}")


def test_candidates_crud_and_persistence(api_client, created_entities):
    create_payload = {
        "full_name": _uid("CANDIDATE"),
        "phone_primary": "5555-1111",
        "phone_secondary": "5555-2222",
        "status": "PENDIENTE",
    }
    create_response = api_client.post(f"{API_BASE}/candidates", json=create_payload)
    assert create_response.status_code == 201
    created = create_response.json()
    created_entities["candidates"].append(created["id"])

    assert created["full_name"] == create_payload["full_name"]
    assert created["phone_primary"] == create_payload["phone_primary"]
    assert created["phone_secondary"] == create_payload["phone_secondary"]
    assert created["status"] == "PENDIENTE"
    assert isinstance(created["id"], str)
    assert isinstance(created.get("order_ids", []), list)

    list_response = api_client.get(f"{API_BASE}/candidates")
    assert list_response.status_code == 200
    candidates = list_response.json()
    fetched = next((c for c in candidates if c["id"] == created["id"]), None)
    assert fetched is not None
    assert fetched["full_name"] == create_payload["full_name"]

    update_payload = {"status": "APTO", "phone_secondary": "5555-3333"}
    update_response = api_client.put(f"{API_BASE}/candidates/{created['id']}", json=update_payload)
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["status"] == "APTO"
    assert updated["phone_secondary"] == "5555-3333"

    verify_response = api_client.get(f"{API_BASE}/candidates")
    assert verify_response.status_code == 200
    verify_candidate = next((c for c in verify_response.json() if c["id"] == created["id"]), None)
    assert verify_candidate is not None
    assert verify_candidate["status"] == "APTO"


def test_candidate_status_validation_accepts_requested_and_rejects_invalid(api_client, created_entities):
    # Validate newly requested statuses are accepted by create/update and invalid value is rejected
    create_payload = {
        "full_name": _uid("CAND_STATUS"),
        "phone_primary": "5555-6666",
        "phone_secondary": "5555-7777",
        "status": "SERVICIO MEDICO",
    }
    create_response = api_client.post(f"{API_BASE}/candidates", json=create_payload)
    assert create_response.status_code == 201
    candidate = create_response.json()
    created_entities["candidates"].append(candidate["id"])
    assert candidate["status"] == "SERVICIO MEDICO"

    update_response = api_client.put(
        f"{API_BASE}/candidates/{candidate['id']}",
        json={"status": "APTO"},
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["status"] == "APTO"

    invalid_response = api_client.post(
        f"{API_BASE}/candidates",
        json={
            "full_name": _uid("CAND_INVALID"),
            "phone_primary": "5555-8888",
            "phone_secondary": "5555-9999",
            "status": "INVALIDO_TEST",
        },
    )
    assert invalid_response.status_code == 422
    detail = invalid_response.json().get("detail", "")
    assert "no permitido" in detail.lower()


def test_candidate_status_rejects_legacy_values_not_in_requested_list(api_client):
    # Strict regression: app requirement says statuses should match requested set exactly
    legacy_payload = {
        "full_name": _uid("CAND_LEGACY"),
        "phone_primary": "5555-0101",
        "phone_secondary": "5555-0102",
        "status": "Entrevistado",
    }
    response = api_client.post(f"{API_BASE}/candidates", json=legacy_payload)
    if response.status_code == 200:
        created_id = response.json().get("id")
        if created_id:
            api_client.delete(f"{API_BASE}/candidates/{created_id}")
    assert response.status_code == 422


def test_clients_crud_and_delete_guard(api_client, created_entities):
    client_payload = {
        "identification": _uid("RNC"),
        "name": _uid("CLIENTE"),
        "warranty_period": "45 días",
        "payment": "Pendiente",
    }
    create_response = api_client.post(f"{API_BASE}/clients", json=client_payload)
    assert create_response.status_code == 201
    client = create_response.json()
    created_entities["clients"].append(client["id"])

    assert client["identification"] == client_payload["identification"]
    assert client["name"] == client_payload["name"]
    assert client["warranty_period"] == "45 días"

    update_payload = {"payment": "Pagado", "name": _uid("CLIENTE_UPD")}
    update_response = api_client.put(f"{API_BASE}/clients/{client['id']}", json=update_payload)
    assert update_response.status_code == 200
    updated_client = update_response.json()
    assert updated_client["payment"] == "Pagado"
    assert updated_client["name"] == update_payload["name"]

    list_response = api_client.get(f"{API_BASE}/clients")
    assert list_response.status_code == 200
    persisted = next((c for c in list_response.json() if c["id"] == client["id"]), None)
    assert persisted is not None
    assert persisted["name"] == update_payload["name"]

    # verify delete guard with linked order
    order_payload = {
        "client_id": client["id"],
        "role_title": "TEST_ROLE",
        "people_count": 2,
        "start_date": "2026-03-01",
    }
    order_response = api_client.post(f"{API_BASE}/work-orders", json=order_payload)
    assert order_response.status_code == 201
    order = order_response.json()
    created_entities["orders"].append(order["id"])

    delete_client_response = api_client.delete(f"{API_BASE}/clients/{client['id']}")
    assert delete_client_response.status_code == 409
    detail = delete_client_response.json().get("detail", "")
    assert "órdenes vinculadas" in detail


def test_work_orders_crud_link_unlink_and_dashboard(api_client, created_entities):
    client_payload = {
        "identification": _uid("RNC"),
        "name": _uid("CLIENTE_ORD"),
        "warranty_period": "30 días",
        "payment": "50%",
    }
    client_response = api_client.post(f"{API_BASE}/clients", json=client_payload)
    assert client_response.status_code == 201
    client = client_response.json()
    created_entities["clients"].append(client["id"])

    candidate_payload = {
        "full_name": _uid("CAND_ORD"),
        "phone_primary": "5555-4444",
        "phone_secondary": "5555-5555",
        "status": "CONTRATADO",
    }
    candidate_response = api_client.post(f"{API_BASE}/candidates", json=candidate_payload)
    assert candidate_response.status_code == 201
    candidate = candidate_response.json()
    created_entities["candidates"].append(candidate["id"])

    order_payload_1 = {
        "client_id": client["id"],
        "role_title": _uid("OPERARIO"),
        "people_count": 3,
        "start_date": "2026-03-02",
    }
    order_payload_2 = {
        "client_id": client["id"],
        "role_title": _uid("SUPERVISOR"),
        "people_count": 1,
        "start_date": "2026-03-04",
    }

    order_response_1 = api_client.post(f"{API_BASE}/work-orders", json=order_payload_1)
    order_response_2 = api_client.post(f"{API_BASE}/work-orders", json=order_payload_2)
    assert order_response_1.status_code == 201
    assert order_response_2.status_code == 201
    order_1 = order_response_1.json()
    order_2 = order_response_2.json()
    created_entities["orders"].extend([order_1["id"], order_2["id"]])

    assert order_1["client_name"] == client["name"]
    assert order_2["people_count"] == 1

    # update and verify persistence
    update_order_response = api_client.put(
        f"{API_BASE}/work-orders/{order_1['id']}",
        json={"people_count": 4, "start_date": "2026-03-03"},
    )
    assert update_order_response.status_code == 200
    updated_order = update_order_response.json()
    assert updated_order["people_count"] == 4
    assert updated_order["start_date"] == "2026-03-03"

    # link candidate to first order
    link_1 = api_client.post(
        f"{API_BASE}/work-orders/{order_1['id']}/candidates",
        json={"candidate_id": candidate["id"]},
    )
    assert link_1.status_code == 200
    linked_order_1 = link_1.json()
    assert candidate["id"] in linked_order_1["candidate_ids"]

    # link same candidate to second order to validate many-to-many over time
    link_2 = api_client.post(
        f"{API_BASE}/work-orders/{order_2['id']}/candidates",
        json={"candidate_id": candidate["id"]},
    )
    assert link_2.status_code == 200
    linked_order_2 = link_2.json()
    assert candidate["id"] in linked_order_2["candidate_ids"]

    # verify candidate has both order IDs
    candidate_list = api_client.get(f"{API_BASE}/candidates")
    assert candidate_list.status_code == 200
    persisted_candidate = next((c for c in candidate_list.json() if c["id"] == candidate["id"]), None)
    assert persisted_candidate is not None
    assert order_1["id"] in persisted_candidate["order_ids"]
    assert order_2["id"] in persisted_candidate["order_ids"]

    # unlink one order and verify only one remains
    unlink_response = api_client.delete(f"{API_BASE}/work-orders/{order_1['id']}/candidates/{candidate['id']}")
    assert unlink_response.status_code == 200
    unlinked_order = unlink_response.json()
    assert candidate["id"] not in unlinked_order["candidate_ids"]

    candidate_list_after_unlink = api_client.get(f"{API_BASE}/candidates")
    assert candidate_list_after_unlink.status_code == 200
    persisted_after_unlink = next((c for c in candidate_list_after_unlink.json() if c["id"] == candidate["id"]), None)
    assert persisted_after_unlink is not None
    assert order_1["id"] not in persisted_after_unlink["order_ids"]
    assert order_2["id"] in persisted_after_unlink["order_ids"]

    # dashboard sanity for fields/shape
    time.sleep(0.2)
    dashboard_response = api_client.get(f"{API_BASE}/dashboard")
    assert dashboard_response.status_code == 200
    dashboard = dashboard_response.json()
    assert isinstance(dashboard.get("total_candidates"), int)
    assert isinstance(dashboard.get("total_clients"), int)
    assert isinstance(dashboard.get("total_orders"), int)
    assert isinstance(dashboard.get("hired_candidates"), int)
    assert isinstance(dashboard.get("open_positions"), int)
    assert isinstance(dashboard.get("recent_candidates"), list)
    assert isinstance(dashboard.get("recent_orders"), list)


def test_recruiters_crud_assignment_and_stats(api_client, created_entities):
    recruiter_payload = {
        "full_name": _uid("RECRUITER"),
        "phone": "5555-1212",
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "active": True,
    }
    recruiter_response = api_client.post(f"{API_BASE}/recruiters", json=recruiter_payload)
    assert recruiter_response.status_code == 201
    recruiter = recruiter_response.json()
    created_entities["recruiters"].append(recruiter["id"])
    assert recruiter["full_name"] == recruiter_payload["full_name"]
    assert recruiter["active"] is True

    update_response = api_client.put(f"{API_BASE}/recruiters/{recruiter['id']}", json={"phone": "5555-3434"})
    assert update_response.status_code == 200
    assert update_response.json()["phone"] == "5555-3434"

    client_response = api_client.post(
        f"{API_BASE}/clients",
        json={"identification": _uid("RNC_REC"), "name": _uid("CLIENT_REC"), "warranty_period": "30 días", "payment": "Pendiente"},
    )
    assert client_response.status_code == 201
    client = client_response.json()
    created_entities["clients"].append(client["id"])

    candidate_response = api_client.post(
        f"{API_BASE}/candidates",
        json={"full_name": _uid("CAND_REC"), "phone_primary": "5555-9090", "phone_secondary": "5555-9191", "status": "CONTRATADO"},
    )
    assert candidate_response.status_code == 201
    candidate = candidate_response.json()
    created_entities["candidates"].append(candidate["id"])

    order_response = api_client.post(
        f"{API_BASE}/work-orders",
        json={"client_id": client["id"], "role_title": _uid("ROLE_REC"), "people_count": 2, "start_date": "2026-07-01", "primary_recruiter_id": recruiter["id"]},
    )
    assert order_response.status_code == 201
    order = order_response.json()
    created_entities["orders"].append(order["id"])
    assert recruiter["id"] in order["recruiter_ids"]
    assert order["primary_recruiter_id"] == recruiter["id"]
    assert order["primary_recruiter_name"] == recruiter["full_name"]

    link_candidate = api_client.post(f"{API_BASE}/work-orders/{order['id']}/candidates", json={"candidate_id": candidate["id"]})
    assert link_candidate.status_code == 200

    stats_response = api_client.get(f"{API_BASE}/recruiters/stats")
    assert stats_response.status_code == 200
    stats = next((row for row in stats_response.json() if row["recruiter"]["id"] == recruiter["id"]), None)
    assert stats is not None
    assert stats["assigned_orders"] == 1
    assert stats["primary_orders"] == 1
    assert stats["required_people"] == 2
    assert stats["covered_positions"] == 1
    assert stats["pending_positions"] == 1
    assert stats["hired_candidates"] == 1
    assert stats["candidates_by_status"]["CONTRATADO"] == 1

    delete_linked_recruiter = api_client.delete(f"{API_BASE}/recruiters/{recruiter['id']}")
    assert delete_linked_recruiter.status_code == 409

    unlink_response = api_client.delete(f"{API_BASE}/work-orders/{order['id']}/recruiters/{recruiter['id']}")
    assert unlink_response.status_code == 200
    assert recruiter["id"] not in unlink_response.json()["recruiter_ids"]

    relink_response = api_client.post(
        f"{API_BASE}/work-orders/{order['id']}/recruiters",
        json={"recruiter_id": recruiter["id"], "make_primary": True},
    )
    assert relink_response.status_code == 200
    assert relink_response.json()["primary_recruiter_id"] == recruiter["id"]

    clear_primary_response = api_client.put(f"{API_BASE}/work-orders/{order['id']}", json={"primary_recruiter_id": None})
    assert clear_primary_response.status_code == 200
    assert clear_primary_response.json()["primary_recruiter_id"] is None
    assert clear_primary_response.json()["primary_recruiter_name"] is None
