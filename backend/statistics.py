from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .api_docs import error_responses
from .auth import require_librarian
from .database import get_db
from .models import Copy, Loan, Publication
from .schemas import (
    LoanCounts,
    MonthlyLoans,
    PublicationPopularity,
    StatisticsData,
    StatisticsFilters,
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_librarian)])

Database = Annotated[Session, Depends(get_db)]
Filters = Annotated[StatisticsFilters, Query()]


def filtered_loans(query, filters: StatisticsFilters):
    query = query.select_from(Loan).join(Loan.copy).join(Copy.publication)
    if filters.date_from is not None:
        query = query.where(Loan.loan_date >= filters.date_from)
    if filters.date_to is not None:
        query = query.where(Loan.loan_date <= filters.date_to)
    if filters.genre is not None:
        query = query.where(Publication.genre == filters.genre)
    return query


def loan_status(today: date):
    return case(
        (Loan.return_date.is_not(None), "completed"),
        (Loan.due_date < today, "overdue"),
        else_="active",
    )


@router.get(
    "/statistics",
    response_model=StatisticsData,
    tags=["Аналитика"],
    summary="Получение статистики",
    description=(
        "Только библиотекарь. Возвращает сводные показатели, выдачи по месяцам и "
        "популярность изданий. Фильтры по дате выдачи и жанру применяются ко всем "
        "показателям."
    ),
    response_description="Сводные данные",
    responses=error_responses(401, 403, 422),
)
def get_statistics(db: Database, filters: Filters):
    status = loan_status(date.today())
    count = func.count(Loan.id)
    status_query = filtered_loans(select(status, count), filters).group_by(status)
    totals = dict(db.execute(status_query).all())
    counts = LoanCounts(
        total=sum(totals.values()),
        active=totals.get("active", 0),
        overdue=totals.get("overdue", 0),
        completed=totals.get("completed", 0),
    )

    month = func.to_char(Loan.loan_date, "YYYY-MM")
    monthly_query = filtered_loans(select(month, count), filters).group_by(month).order_by(month)
    month_counts = dict(db.execute(monthly_query).all())
    monthly = []
    if month_counts:
        first = filters.date_from or date.fromisoformat(min(month_counts) + "-01")
        last = filters.date_to or date.fromisoformat(max(month_counts) + "-01")
        for index in range(first.year * 12 + first.month - 1, last.year * 12 + last.month):
            year, month_index = divmod(index, 12)
            label = f"{year:04d}-{month_index + 1:02d}"
            monthly.append(MonthlyLoans(month=label, count=month_counts.get(label, 0)))

    popularity_query = (
        filtered_loans(
            select(Publication.id, Publication.title, Publication.author, count), filters
        )
        .group_by(Publication.id, Publication.title, Publication.author)
        .order_by(count.desc(), Publication.title, Publication.id)
    )
    popularity = [
        PublicationPopularity(publication_id=id_, title=title, author=author, count=amount)
        for id_, title, author, amount in db.execute(popularity_query)
    ]
    return StatisticsData(counts=counts, monthly=monthly, popularity=popularity)
