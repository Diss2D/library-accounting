from conftest import assert_problem


def test_readers_list(client, admin, data):
    response = client.get(
        "/api/v1/readers",
        headers=admin,
        params={"sort": "card_number", "direction": "desc", "page_size": 1},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["id"] == data["other"]
    response = client.get("/api/v1/readers", headers=admin, params={"search": "ЧБ-001"})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == data["reader"]


def test_update_reader(client, admin, data):
    response = client.put(
        f"/api/v1/readers/{data['reader']}",
        headers=admin,
        json={"full_name": "Иванов Иван Петрович", "card_number": "ЧБ-010"},
    )
    assert response.status_code == 200
    assert response.json()["card_number"] == "ЧБ-010"
    response = client.get("/api/v1/readers", headers=admin, params={"search": "ЧБ-010"})
    assert response.json()["items"][0]["full_name"] == "Иванов Иван Петрович"


def test_copy_lists(client, admin, data):
    response = client.get(
        f"/api/v1/publications/{data['first']}/copies", headers=admin, params={"available": False}
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == data["overdue_copy"]
    response = client.get(
        "/api/v1/copies/available",
        headers=admin,
        params={"page_size": 1, "sort": "inventory_number", "direction": "desc"},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["id"] == data["returned_copy"]


def test_create_and_update_copy(client, admin, data):
    response = client.post(
        "/api/v1/copies",
        headers=admin,
        json={"publication_id": data["first"], "inventory_number": "ИНВ-010"},
    )
    assert response.status_code == 201
    path = response.headers["location"]
    assert path == f"/api/v1/copies/{response.json()['id']}"
    response = client.put(path, headers=admin, json={"inventory_number": "ИНВ-011"})
    assert response.status_code == 200
    assert client.get(path, headers=admin).json()["inventory_number"] == "ИНВ-011"
    assert_problem(client.put(path, headers=admin, json={"inventory_number": "ИНВ-001"}), 409)
