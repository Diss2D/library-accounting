from conftest import assert_problem

PUBLICATION = {
    "title": "Новое издание",
    "author": "Автор",
    "publication_year": 2020,
    "genre": "Роман",
    "isbn": "9780000000009",
}


def test_create_publication(client, admin):
    response = client.post("/api/v1/publications", headers=admin, json=PUBLICATION)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == PUBLICATION["title"]
    assert body["total_copies"] == body["available_copies"] == 0
    assert response.headers["location"] == f"/api/v1/publications/{body['id']}"
    assert client.get(response.headers["location"], headers=admin).json() == body


def test_get_publication(client, admin, data):
    response = client.get(f"/api/v1/publications/{data['first']}", headers=admin)
    assert response.status_code == 200
    assert response.json()["total_copies"] == 2
    assert response.json()["available_copies"] == 1


def test_update_publication(client, admin, data):
    path = f"/api/v1/publications/{data['third']}"
    response = client.put(path, headers=admin, json=PUBLICATION)
    assert response.status_code == 200
    assert client.get(path, headers=admin).json()["title"] == PUBLICATION["title"]


def test_delete_publication(client, admin, data):
    path = f"/api/v1/publications/{data['third']}"
    response = client.delete(path, headers=admin)
    assert response.status_code == 204
    assert response.content == b""
    assert_problem(client.get(path, headers=admin), 404)


def test_publication_conflicts(client, admin, data):
    response = client.post(
        "/api/v1/publications", headers=admin, json={**PUBLICATION, "isbn": "9780000000001"}
    )
    assert assert_problem(response, 409)["field"] == "isbn"
    assert_problem(client.delete(f"/api/v1/publications/{data['first']}", headers=admin), 409)


def test_publication_validation(client, admin):
    response = client.post(
        "/api/v1/publications", headers=admin, json={**PUBLICATION, "publication_year": 0}
    )
    assert assert_problem(response, 422)["field"] == "publication_year"


def test_catalog_pages(client, admin, data):
    params = {"sort": "publication_year", "direction": "desc", "page_size": 1}
    first = client.get("/api/v1/publications", headers=admin, params=params).json()
    second = client.get("/api/v1/publications", headers=admin, params={**params, "page": 2}).json()
    assert first["total"] == second["total"] == 3
    assert [item["id"] for item in first["items"]] == [data["third"]]
    assert [item["id"] for item in second["items"]] == [data["second"]]


def test_catalog_filters(client, admin, data):
    response = client.get(
        "/api/v1/publications", headers=admin, params={"genre": "Роман", "search": "Альфа"}
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == data["first"]
    genres = client.get("/api/v1/publications/genres", headers=admin)
    assert genres.status_code == 200
    assert set(genres.json()) == {"Роман", "Повесть"}


def test_invalid_page(client, admin):
    response = client.get("/api/v1/readers", headers=admin, params={"page_size": 101})
    assert assert_problem(response, 422)["field"] == "page_size"
