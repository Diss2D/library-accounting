from conftest import assert_problem


def test_openapi(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    operations = [op for methods in schema["paths"].values() for op in methods.values()]
    assert len(operations) == 24
    for operation in operations:
        assert operation["summary"] and operation["description"] and operation["tags"]
        for status, response in operation["responses"].items():
            if int(status) >= 400:
                assert "application/problem+json" in response["content"]
        if "201" in operation["responses"]:
            assert "Location" in operation["responses"]["201"]["headers"]
        if "204" in operation["responses"]:
            assert "content" not in operation["responses"]["204"]
    security = schema["components"]["securitySchemes"]
    assert any(item.get("scheme") == "bearer" for item in security.values())
    reports = {
        "/api/v1/reports/debtors": (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        "/api/v1/reports/loans": "application/pdf",
    }
    for path, media_type in reports.items():
        content = schema["paths"][path]["get"]["responses"]["200"]["content"]
        assert content[media_type]["schema"]["format"] == "binary"


def test_unknown_route(client):
    assert_problem(client.get("/api/v1/unknown"), 404)
