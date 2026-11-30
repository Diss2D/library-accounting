from io import BytesIO

from openpyxl import load_workbook

from conftest import assert_problem


def test_statistics(client, admin):
    response = client.get("/api/v1/statistics", headers=admin)
    assert response.status_code == 200
    body = response.json()
    assert body["counts"] == {"total": 3, "active": 1, "overdue": 1, "completed": 1}
    assert sum(row["count"] for row in body["monthly"]) == 3
    assert sum(row["count"] for row in body["popularity"]) == 3


def test_statistics_filters(client, admin):
    response = client.get("/api/v1/statistics", headers=admin, params={"genre": "Роман"})
    assert response.status_code == 200
    assert response.json()["counts"] == {"total": 1, "active": 0, "overdue": 1, "completed": 0}
    response = client.get(
        "/api/v1/statistics",
        headers=admin,
        params={"date_from": "2026-02-01", "date_to": "2026-01-01"},
    )
    assert_problem(response, 422)


def test_xlsx_report(client, admin):
    response = client.get("/api/v1/reports/debtors", headers=admin)
    assert response.status_code == 200
    assert (
        response.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "debtors.xlsx" in response.headers["content-disposition"]
    workbook = load_workbook(BytesIO(response.content))
    try:
        sheet = workbook.active
        assert sheet["A1"].value == "Список задолжников"
        assert sheet["A6"].value == "Иванов Иван Иванович"
        assert sheet["F6"].value == 2
        assert sheet["F7"].value == 1
    finally:
        workbook.close()


def test_pdf_report(client, admin, reader):
    response = client.get("/api/v1/reports/loans", headers=admin, params={"genre": "Роман"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "loans.pdf" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")
    assert response.content.rstrip().endswith(b"%%EOF")
    assert_problem(client.get("/api/v1/reports/loans", headers=reader), 403)
