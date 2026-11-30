from datetime import date, timedelta

from conftest import assert_problem


def loan_payload(data, copy_key="free"):
    today = date.today()
    return {
        "reader_id": data["reader"],
        "copy_id": data[copy_key],
        "loan_date": today.isoformat(),
        "due_date": (today + timedelta(days=7)).isoformat(),
    }


def test_create_loan(client, admin, data):
    response = client.post("/api/v1/loans", headers=admin, json=loan_payload(data))
    assert response.status_code == 201
    assert response.json()["status"] == "active"
    path = response.headers["location"]
    assert path == f"/api/v1/loans/{response.json()['id']}"
    assert client.get(path, headers=admin).json()["copy_id"] == data["free"]
    assert client.get(f"/api/v1/copies/{data['free']}", headers=admin).json()["available"] is False


def test_double_loan(client, admin, data):
    response = client.post("/api/v1/loans", headers=admin, json=loan_payload(data, "overdue_copy"))
    assert_problem(response, 409)


def test_return_loan(client, admin, data):
    path = f"/api/v1/loans/{data['overdue']}"
    payload = {"return_date": date.today().isoformat()}
    response = client.patch(path, headers=admin, json=payload)
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert (
        client.get(f"/api/v1/copies/{data['overdue_copy']}", headers=admin).json()["available"]
        is True
    )
    assert_problem(client.patch(path, headers=admin, json=payload), 409)


def test_loan_filters_and_reader_scope(client, admin, reader, data):
    response = client.get("/api/v1/loans", headers=admin, params={"status": "overdue"})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == data["overdue"]
    response = client.get("/api/v1/loans/mine", headers=reader)
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert {item["id"] for item in response.json()["items"]} == {data["overdue"], data["returned"]}
    assert_problem(client.get("/api/v1/loans", headers=reader), 403)
    assert_problem(client.get(f"/api/v1/loans/{data['active']}", headers=reader), 403)
