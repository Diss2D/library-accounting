from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .api_docs import LOCATION, error_responses
from .auth import get_current_user, require_librarian, require_reader
from .database import get_db
from .models import Copy, Loan, Publication, Reader, User
from .schemas import (
    AvailableCopyData,
    AvailableCopyPage,
    CopyCreate,
    CopyData,
    CopyInput,
    CopyPage,
    LoanCreate,
    LoanData,
    LoanPage,
    LoanReturn,
    PublicationData,
    PublicationInput,
    PublicationPage,
    ReaderData,
    ReaderInput,
    ReaderPage,
)

router = APIRouter(prefix="/api/v1")

Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Librarian = Annotated[User, Depends(require_librarian)]
CurrentReader = Annotated[User, Depends(require_reader)]


def save_changes(db: Session):
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        messages = {
            "uq_publications_isbn": ("Издание с таким ISBN уже существует", "isbn"),
            "uq_copies_inventory_number": (
                "Такой инвентарный номер уже существует",
                "inventory_number",
            ),
            "uq_readers_card_number": (
                "Такой номер читательского билета уже существует",
                "card_number",
            ),
            "uq_loans_open_copy": ("Экземпляр уже выдан", "copy_id"),
            "copies_publication_id_fkey": (
                "Издание связано с экземплярами или не существует",
                None,
            ),
        }
        message, field = messages.get(constraint, ("Конфликт данных", None))
        raise HTTPException(status_code=409, detail={"message": message, "field": field}) from error


def available_condition():
    return ~Copy.loans.any(Loan.return_date.is_(None))


def publication_query():
    total = (
        select(func.count(Copy.id))
        .where(Copy.publication_id == Publication.id)
        .correlate(Publication)
        .scalar_subquery()
    )
    available = (
        select(func.count(Copy.id))
        .where(Copy.publication_id == Publication.id, available_condition())
        .correlate(Publication)
        .scalar_subquery()
    )
    return select(Publication, total, available)


def publication_data(publication: Publication, total: int, available: int):
    return PublicationData(
        id=publication.id,
        title=publication.title,
        author=publication.author,
        publication_year=publication.publication_year,
        genre=publication.genre,
        isbn=publication.isbn,
        total_copies=total,
        available_copies=available,
    )


def find_publication(db: Session, publication_id: int):
    publication = db.get(Publication, publication_id)
    if publication is None:
        raise HTTPException(status_code=404, detail="Издание не найдено")
    return publication


def get_publication_data(db: Session, publication_id: int):
    row = db.execute(publication_query().where(Publication.id == publication_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Издание не найдено")
    return publication_data(*row)


@router.get(
    "/publications/genres",
    response_model=list[str],
    tags=["Издания"],
    summary="Список жанров",
    description=(
        "Возвращает уникальные жанры из каталога в порядке возрастания. Доступно обеим " "ролям."
    ),
    response_description="Список жанров",
    responses=error_responses(401),
)
def get_genres(db: Database, user: CurrentUser):
    return db.scalars(select(Publication.genre).distinct().order_by(Publication.genre)).all()


@router.get(
    "/publications",
    response_model=PublicationPage,
    tags=["Издания"],
    summary="Каталог изданий",
    description=(
        "Доступно обеим ролям. Поиск по названию и автору, фильтр по жанру. items — текущая "
        "страница, total — число записей после фильтрации."
    ),
    response_description="Страница каталога",
    responses=error_responses(401, 422),
)
def get_publications(
    db: Database,
    user: CurrentUser,
    search: str = Query(default="", max_length=255, description="Название или автор издания"),
    genre: str = Query(default="", max_length=100, description="Точное название жанра"),
    sort: Literal["title", "author", "publication_year"] = "title",
    direction: Literal["asc", "desc"] = Query(default="asc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=5, ge=1, le=100, description="Число записей на странице"),
):
    conditions = []
    if search.strip():
        conditions.append(
            or_(
                Publication.title.icontains(search.strip(), autoescape=True),
                Publication.author.icontains(search.strip(), autoescape=True),
            )
        )
    if genre:
        conditions.append(Publication.genre == genre)

    total = db.scalar(select(func.count(Publication.id)).where(*conditions)) or 0
    column = {
        "title": Publication.title,
        "author": Publication.author,
        "publication_year": Publication.publication_year,
    }[sort]
    order = column.desc() if direction == "desc" else column.asc()
    rows = db.execute(
        publication_query()
        .where(*conditions)
        .order_by(order, Publication.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PublicationPage(items=[publication_data(*row) for row in rows], total=total)


@router.get(
    "/publications/{publication_id}",
    response_model=PublicationData,
    tags=["Издания"],
    summary="Получение издания",
    description=(
        "Возвращает издание по идентификатору и количество всех и доступных экземпляров. "
        "Доступно обеим ролям."
    ),
    response_description="Данные издания",
    responses=error_responses(401, 404, 422),
)
def get_publication(publication_id: int, db: Database, user: CurrentUser):
    return get_publication_data(db, publication_id)


@router.post(
    "/publications",
    response_model=PublicationData,
    status_code=201,
    tags=["Издания"],
    summary="Создание издания",
    description=(
        "Добавляет издание в каталог. Только библиотекарь. ISBN необязателен, но при наличии "
        "должен быть уникальным."
    ),
    response_description="Издание создано",
    responses={**error_responses(401, 403, 409, 422), 201: {"headers": LOCATION}},
)
def create_publication(data: PublicationInput, response: Response, db: Database, user: Librarian):
    publication = Publication(**data.model_dump())
    db.add(publication)
    save_changes(db)
    response.headers["Location"] = f"/api/v1/publications/{publication.id}"
    return get_publication_data(db, publication.id)


@router.put(
    "/publications/{publication_id}",
    response_model=PublicationData,
    tags=["Издания"],
    summary="Изменение издания",
    description="Обновляет все редактируемые поля издания. Только библиотекарь.",
    response_description="Издание изменено",
    responses=error_responses(401, 403, 404, 409, 422),
)
def update_publication(publication_id: int, data: PublicationInput, db: Database, user: Librarian):
    publication = find_publication(db, publication_id)
    for field, value in data.model_dump().items():
        setattr(publication, field, value)
    save_changes(db)
    return get_publication_data(db, publication_id)


@router.delete(
    "/publications/{publication_id}",
    status_code=204,
    tags=["Издания"],
    summary="Удаление издания",
    description="Удаляет издание, только если у него нет экземпляров. Только библиотекарь.",
    response_description="Издание удалено, тело отсутствует",
    responses=error_responses(401, 403, 404, 409, 422),
)
def delete_publication(publication_id: int, db: Database, user: Librarian):
    publication = find_publication(db, publication_id)
    if db.scalar(select(Copy.id).where(Copy.publication_id == publication_id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="Нельзя удалить издание, имеющее экземпляры")
    db.delete(publication)
    save_changes(db)
    return Response(status_code=204)


def copy_data(copy: Copy, available: bool):
    return CopyData(
        id=copy.id,
        publication_id=copy.publication_id,
        inventory_number=copy.inventory_number,
        available=available,
    )


def get_copy_data(db: Session, copy_id: int):
    row = db.execute(select(Copy, available_condition()).where(Copy.id == copy_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Экземпляр не найден")
    return copy_data(*row)


@router.get(
    "/publications/{publication_id}/copies",
    response_model=CopyPage,
    tags=["Экземпляры"],
    summary="Экземпляры издания",
    description=(
        "Только библиотекарь. Поиск по инвентарному номеру и фильтр по доступности. items — "
        "текущая страница, total — число записей после фильтрации."
    ),
    response_description="Страница экземпляров",
    responses=error_responses(401, 403, 404, 422),
)
def get_copies(
    publication_id: int,
    db: Database,
    user: Librarian,
    search: str = Query(default="", max_length=50, description="Инвентарный номер"),
    available: bool | None = Query(default=None, description="Фильтр по доступности"),
    sort: Literal["id", "inventory_number", "available"] = "id",
    direction: Literal["asc", "desc"] = Query(default="asc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Число записей на странице"),
):
    find_publication(db, publication_id)
    conditions = [Copy.publication_id == publication_id]
    if search.strip():
        conditions.append(Copy.inventory_number.icontains(search.strip(), autoescape=True))
    if available is not None:
        conditions.append(available_condition() if available else ~available_condition())

    total = db.scalar(select(func.count(Copy.id)).where(*conditions)) or 0
    column = {
        "id": Copy.id,
        "inventory_number": Copy.inventory_number,
        "available": available_condition(),
    }[sort]
    order = column.desc() if direction == "desc" else column.asc()
    rows = db.execute(
        select(Copy, available_condition())
        .where(*conditions)
        .order_by(order, Copy.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CopyPage(items=[copy_data(*row) for row in rows], total=total)


@router.get(
    "/copies/available",
    response_model=AvailableCopyPage,
    tags=["Экземпляры"],
    summary="Доступные экземпляры",
    description=(
        "Только библиотекарь. Возвращает экземпляры без незавершенной выдачи. Поиск по "
        "номеру, названию и автору; фильтр по изданию. total учитывает все подходящие "
        "записи."
    ),
    response_description="Страница доступных экземпляров",
    responses=error_responses(401, 403, 422),
)
def get_available_copies(
    db: Database,
    user: Librarian,
    search: str = Query(
        default="", max_length=255, description="Инвентарный номер, название или автор"
    ),
    publication_id: int | None = Query(
        default=None, gt=0, le=2147483647, description="Идентификатор издания"
    ),
    sort: Literal["id", "inventory_number", "publication_title", "publication_author"] = "id",
    direction: Literal["asc", "desc"] = Query(default="asc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Число записей на странице"),
):
    query = select(Copy).join(Copy.publication).where(available_condition())
    if publication_id is not None:
        query = query.where(Copy.publication_id == publication_id)
    if search.strip():
        value = search.strip()
        query = query.where(
            or_(
                Copy.inventory_number.icontains(value, autoescape=True),
                Publication.title.icontains(value, autoescape=True),
                Publication.author.icontains(value, autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    column = {
        "id": Copy.id,
        "inventory_number": Copy.inventory_number,
        "publication_title": Publication.title,
        "publication_author": Publication.author,
    }[sort]
    order = column.desc() if direction == "desc" else column.asc()
    copies = db.scalars(
        query.options(joinedload(Copy.publication))
        .order_by(order, Copy.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AvailableCopyPage(
        items=[
            AvailableCopyData(
                **copy_data(copy, True).model_dump(),
                publication_title=copy.publication.title,
                publication_author=copy.publication.author,
                publication_year=copy.publication.publication_year,
            )
            for copy in copies
        ],
        total=total,
    )


@router.get(
    "/copies/{copy_id}",
    response_model=CopyData,
    tags=["Экземпляры"],
    summary="Получение экземпляра",
    description=(
        "Возвращает экземпляр по идентификатору и признак доступности. Только библиотекарь."
    ),
    response_description="Данные экземпляра",
    responses=error_responses(401, 403, 404, 422),
)
def get_copy(copy_id: int, db: Database, user: Librarian):
    return get_copy_data(db, copy_id)


@router.post(
    "/copies",
    response_model=CopyData,
    status_code=201,
    tags=["Экземпляры"],
    summary="Добавление экземпляра",
    description=(
        "Добавляет экземпляр существующего издания с уникальным инвентарным номером. Только "
        "библиотекарь."
    ),
    response_description="Экземпляр создан",
    responses={**error_responses(401, 403, 404, 409, 422), 201: {"headers": LOCATION}},
)
def create_copy(data: CopyCreate, response: Response, db: Database, user: Librarian):
    find_publication(db, data.publication_id)
    copy = Copy(**data.model_dump())
    db.add(copy)
    save_changes(db)
    response.headers["Location"] = f"/api/v1/copies/{copy.id}"
    return get_copy_data(db, copy.id)


@router.put(
    "/copies/{copy_id}",
    response_model=CopyData,
    tags=["Экземпляры"],
    summary="Изменение экземпляра",
    description="Изменяет инвентарный номер экземпляра. Только библиотекарь.",
    response_description="Экземпляр изменен",
    responses=error_responses(401, 403, 404, 409, 422),
)
def update_copy(copy_id: int, data: CopyInput, db: Database, user: Librarian):
    copy = db.get(Copy, copy_id)
    if copy is None:
        raise HTTPException(status_code=404, detail="Экземпляр не найден")
    copy.inventory_number = data.inventory_number
    save_changes(db)
    return get_copy_data(db, copy_id)


@router.get(
    "/readers",
    response_model=ReaderPage,
    tags=["Читатели"],
    summary="Список читателей",
    description=(
        "Только библиотекарь. Поиск по ФИО или номеру билета. items — текущая страница, "
        "total — число записей после фильтрации."
    ),
    response_description="Страница читателей",
    responses=error_responses(401, 403, 422),
)
def get_readers(
    db: Database,
    user: Librarian,
    search: str = Query(
        default="", max_length=150, description="ФИО или номер читательского билета"
    ),
    sort: Literal["id", "full_name", "card_number"] = "id",
    direction: Literal["asc", "desc"] = Query(default="asc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Число записей на странице"),
):
    conditions = []
    if search.strip():
        value = search.strip()
        conditions.append(
            or_(
                Reader.full_name.icontains(value, autoescape=True),
                Reader.card_number.icontains(value, autoescape=True),
            )
        )
    total = db.scalar(select(func.count(Reader.id)).where(*conditions)) or 0
    column = {"id": Reader.id, "full_name": Reader.full_name, "card_number": Reader.card_number}[
        sort
    ]
    order = column.desc() if direction == "desc" else column.asc()
    readers = db.scalars(
        select(Reader)
        .where(*conditions)
        .order_by(order, Reader.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ReaderPage(items=[ReaderData.model_validate(reader) for reader in readers], total=total)


@router.put(
    "/readers/{reader_id}",
    response_model=ReaderData,
    tags=["Читатели"],
    summary="Изменение читателя",
    description="Изменяет ФИО и номер читательского билета. Только библиотекарь.",
    response_description="Читатель изменен",
    responses=error_responses(401, 403, 404, 409, 422),
)
def update_reader(reader_id: int, data: ReaderInput, db: Database, user: Librarian):
    reader = db.get(Reader, reader_id)
    if reader is None:
        raise HTTPException(status_code=404, detail="Читатель не найден")
    reader.full_name = data.full_name
    reader.card_number = data.card_number
    save_changes(db)
    return reader


def loan_data(loan: Loan):
    if loan.return_date is not None:
        status = "completed"
    elif loan.due_date < date.today():
        status = "overdue"
    else:
        status = "active"
    return LoanData(
        id=loan.id,
        reader_id=loan.reader_id,
        copy_id=loan.copy_id,
        loan_date=loan.loan_date,
        due_date=loan.due_date,
        return_date=loan.return_date,
        reader_name=loan.reader.full_name,
        inventory_number=loan.copy.inventory_number,
        publication_title=loan.copy.publication.title,
        status=status,
    )


def loan_query():
    return select(Loan).options(
        joinedload(Loan.reader), joinedload(Loan.copy).joinedload(Copy.publication)
    )


def get_loan_page(db, search, status, sort, direction, page, page_size, reader_id=None):
    query = select(Loan).join(Loan.reader).join(Loan.copy).join(Copy.publication)
    if reader_id is not None:
        query = query.where(Loan.reader_id == reader_id)
    if search.strip():
        value = search.strip()
        query = query.where(
            or_(
                Reader.full_name.icontains(value, autoescape=True),
                Reader.card_number.icontains(value, autoescape=True),
                Publication.title.icontains(value, autoescape=True),
                Publication.author.icontains(value, autoescape=True),
                Copy.inventory_number.icontains(value, autoescape=True),
            )
        )
    if status == "completed":
        query = query.where(Loan.return_date.is_not(None))
    elif status in ("open", "active", "overdue"):
        query = query.where(Loan.return_date.is_(None))
        if status == "active":
            query = query.where(Loan.due_date >= date.today())
        elif status == "overdue":
            query = query.where(Loan.due_date < date.today())

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    column = {
        "loan_date": Loan.loan_date,
        "reader_name": Reader.full_name,
        "publication_title": Publication.title,
        "inventory_number": Copy.inventory_number,
    }[sort]
    order = column.desc() if direction == "desc" else column.asc()
    loans = db.scalars(
        query.options(joinedload(Loan.reader), joinedload(Loan.copy).joinedload(Copy.publication))
        .order_by(order, Loan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return LoanPage(items=[loan_data(loan) for loan in loans], total=total)


@router.get(
    "/loans",
    response_model=LoanPage,
    tags=["Выдачи"],
    summary="Список выдач",
    description=(
        "Только библиотекарь. Поиск по читателю, билету, изданию, автору и инвентарному "
        "номеру. Фильтр по состоянию. items — текущая страница, total — число записей после "
        "фильтрации."
    ),
    response_description="Страница выдач",
    responses=error_responses(401, 403, 422),
)
def get_loans(
    db: Database,
    user: Librarian,
    search: str = Query(
        default="", max_length=255, description="ФИО, билет, название, автор или инвентарный номер"
    ),
    status: Literal["", "open", "active", "overdue", "completed"] = Query(
        default="", description="Состояние: open — все незавершенные; пустое значение — все выдачи"
    ),
    sort: Literal[
        "loan_date", "reader_name", "publication_title", "inventory_number"
    ] = "loan_date",
    direction: Literal["asc", "desc"] = Query(default="desc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Число записей на странице"),
):
    return get_loan_page(db, search, status, sort, direction, page, page_size)


@router.get(
    "/loans/mine",
    response_model=LoanPage,
    tags=["Выдачи"],
    summary="Собственные выдачи",
    description=(
        "Только читатель. Возвращает только его выдачи с поиском, фильтрацией и сортировкой. "
        "total — число подходящих собственных выдач."
    ),
    response_description="Страница собственных выдач",
    responses=error_responses(401, 403, 422),
)
def get_my_loans(
    db: Database,
    user: CurrentReader,
    search: str = Query(
        default="", max_length=255, description="ФИО, билет, название, автор или инвентарный номер"
    ),
    status: Literal["", "open", "active", "overdue", "completed"] = Query(
        default="", description="Состояние: open — все незавершенные; пустое значение — все выдачи"
    ),
    sort: Literal[
        "loan_date", "reader_name", "publication_title", "inventory_number"
    ] = "loan_date",
    direction: Literal["asc", "desc"] = Query(default="desc", description="Направление сортировки"),
    page: int = Query(default=1, ge=1, le=2147483647, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Число записей на странице"),
):
    return get_loan_page(db, search, status, sort, direction, page, page_size, user.reader_id)


@router.get(
    "/loans/{loan_id}",
    response_model=LoanData,
    tags=["Выдачи"],
    summary="Получение выдачи",
    description="Возвращает сведения о выдаче по идентификатору. Только библиотекарь.",
    response_description="Данные выдачи",
    responses=error_responses(401, 403, 404, 422),
)
def get_loan(loan_id: int, db: Database, user: Librarian):
    loan = db.scalar(loan_query().where(Loan.id == loan_id))
    if loan is None:
        raise HTTPException(status_code=404, detail="Выдача не найдена")
    return loan_data(loan)


@router.post(
    "/loans",
    response_model=LoanData,
    status_code=201,
    tags=["Выдачи"],
    summary="Оформление выдачи",
    description=(
        "Оформляет выдачу доступного экземпляра существующему читателю. Срок возврата не "
        "раньше даты выдачи. Только библиотекарь."
    ),
    response_description="Выдача создана",
    responses={**error_responses(401, 403, 404, 409, 422), 201: {"headers": LOCATION}},
)
def create_loan(data: LoanCreate, response: Response, db: Database, user: Librarian):
    if db.get(Reader, data.reader_id) is None:
        raise HTTPException(status_code=404, detail="Читатель не найден")
    if db.get(Copy, data.copy_id) is None:
        raise HTTPException(status_code=404, detail="Экземпляр не найден")
    if (
        db.scalar(select(Loan.id).where(Loan.copy_id == data.copy_id, Loan.return_date.is_(None)))
        is not None
    ):
        raise HTTPException(status_code=409, detail="Экземпляр уже выдан")
    loan = Loan(**data.model_dump())
    db.add(loan)
    save_changes(db)
    response.headers["Location"] = f"/api/v1/loans/{loan.id}"
    return loan_data(loan)


@router.patch(
    "/loans/{loan_id}",
    response_model=LoanData,
    tags=["Выдачи"],
    summary="Возврат экземпляра",
    description=(
        "Устанавливает дату возврата незавершенной выдачи. Повторный возврат запрещен. "
        "Только библиотекарь."
    ),
    response_description="Выдача завершена",
    responses=error_responses(401, 403, 404, 409, 422),
)
def return_loan(loan_id: int, data: LoanReturn, db: Database, user: Librarian):
    loan = db.scalar(select(Loan).where(Loan.id == loan_id).with_for_update())
    if loan is None:
        raise HTTPException(status_code=404, detail="Выдача не найдена")
    if loan.return_date is not None:
        raise HTTPException(status_code=409, detail="Экземпляр уже возвращен")
    if data.return_date < loan.loan_date:
        raise HTTPException(
            status_code=422, detail="Дата возврата не может быть раньше даты выдачи"
        )
    loan.return_date = data.return_date
    save_changes(db)
    return loan_data(loan)
