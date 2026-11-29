from datetime import date
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Response
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from sqlalchemy import select

from .api_docs import DOWNLOAD_HEADERS, error_responses
from .auth import require_librarian
from .models import Copy, Loan, Publication, Reader
from .schemas import StatisticsFilters
from .statistics import Database, Filters, filtered_loans, loan_status

router = APIRouter(prefix="/api/v1/reports", dependencies=[Depends(require_librarian)])

STATUS_NAMES = {"active": "Активная", "overdue": "Просроченная", "completed": "Завершенная"}
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")


def format_date(value: date | None):
    return value.strftime("%d.%m.%Y") if value is not None else "—"


def filter_description(filters: StatisticsFilters):
    period = "За все время"
    if filters.date_from and filters.date_to:
        period = f"с {format_date(filters.date_from)} по {format_date(filters.date_to)}"
    elif filters.date_from:
        period = f"с {format_date(filters.date_from)}"
    elif filters.date_to:
        period = f"по {format_date(filters.date_to)}"
    return f"Период выдачи: {period}; жанр: {filters.genre or 'Все жанры'}"


def clean_text(value: str):
    return ILLEGAL_CHARACTERS_RE.sub("", value)


def write_cell(sheet, row, column, value):
    cell = sheet.cell(row=row, column=column)
    if isinstance(value, str):
        cell.value = clean_text(value)
        cell.data_type = "s"
    else:
        cell.value = value
    return cell


def create_debtors_xlsx(rows, filters: StatisticsFilters, today: date):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Задолжники"
    headers = [
        "ФИО читателя",
        "Номер читательского билета",
        "Название издания",
        "Инвентарный номер экземпляра",
        "Срок возврата",
        "Дней просрочки",
    ]
    widths = [34, 23, 45, 25, 19, 18]
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width

    for row, value in enumerate(
        [
            "Список задолжников",
            f"Дата формирования: {format_date(today)}",
            filter_description(filters),
        ],
        1,
    ):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        cell = write_cell(sheet, row, 1, value)
        cell.font = Font(size=16 if row == 1 else 11, bold=row == 1)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.row_dimensions[row].height = 25 if row == 1 else 30

    line = Side(style="thin", color="000000")
    border = Border(left=line, right=line, top=line, bottom=line)
    header_row = 5
    for column, label in enumerate(headers, 1):
        cell = write_cell(sheet, header_row, column, label)
        cell.border = border
        cell.font = Font(bold=True, color="000000")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    sheet.row_dimensions[header_row].height = 35

    for row_number, row in enumerate(rows, header_row + 1):
        name, card, title, inventory, due = row
        values = [name, card, title, inventory, due, (today - due).days]
        for column, value in enumerate(values, 1):
            cell = write_cell(sheet, row_number, column, value)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.border = border
            if column == 5:
                cell.number_format = "dd.mm.yyyy"
        lines = max(
            (len(str(value)) // max(1, int(width) - 5) + 1 for value, width in zip(values, widths))
        )
        sheet.row_dimensions[row_number].height = max(22, 16 * lines)

    total_row = header_row + len(rows) + 1
    for column in range(1, 7):
        sheet.cell(total_row, column).border = border
    sheet.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=5)
    write_cell(sheet, total_row, 1, "Всего просроченных выдач").font = Font(bold=True)
    write_cell(sheet, total_row, 6, len(rows)).font = Font(bold=True)
    sheet.freeze_panes = "A6"
    sheet.auto_filter.ref = f"A5:F{header_row + len(rows)}"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def register_fonts():
    if "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))


def create_loans_pdf(rows, filters: StatisticsFilters, today: date):
    register_fonts()
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        title="Отчет о выдачах",
        leftMargin=20,
        rightMargin=20,
        topMargin=30,
        bottomMargin=30,
    )
    body = ParagraphStyle("Body", fontName="DejaVuSans", fontSize=8, leading=11)
    header = ParagraphStyle(
        "Header", parent=body, fontName="DejaVuSans-Bold", textColor=colors.black
    )
    title = ParagraphStyle(
        "Title", parent=body, fontName="DejaVuSans-Bold", fontSize=17, leading=22
    )
    info = ParagraphStyle("Info", parent=body, fontSize=10, leading=14)

    def paragraph(value, style=body):
        return Paragraph(escape(clean_text(str(value))), style)

    elements = [
        paragraph("Отчет о выдачах", title),
        Spacer(1, 8),
        paragraph(f"Дата формирования: {format_date(today)}", info),
        paragraph(filter_description(filters), info),
        Spacer(1, 12),
    ]
    headers = [
        "ФИО читателя",
        "Номер билета",
        "Название издания",
        "Инвентарный номер",
        "Дата выдачи",
        "Срок возврата",
        "Дата возврата",
        "Состояние",
    ]
    table_rows = [[paragraph(value, header) for value in headers]]
    counts = dict.fromkeys(STATUS_NAMES, 0)
    for name, card, publication, inventory, issued, due, returned, status in rows:
        counts[status] += 1
        values = [
            name,
            card,
            publication,
            inventory,
            format_date(issued),
            format_date(due),
            format_date(returned),
            STATUS_NAMES[status],
        ]
        table_rows.append([paragraph(value) for value in values])

    if not rows:
        table_rows.append([paragraph("Нет выдач по выбранным фильтрам")] + [""] * 7)

    table = LongTable(table_rows, colWidths=[135, 66, 171, 84, 74, 74, 74, 96], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ]
        )
    )
    if not rows:
        table.setStyle(TableStyle([("SPAN", (0, 1), (-1, 1))]))
    elements.extend(
        [
            table,
            Spacer(1, 12),
            paragraph(
                f"Всего выдач: {len(rows)}; активных: {counts['active']}; просроченных: {counts['overdue']}; завершенных: {counts['completed']}.",
                info,
            ),
        ]
    )

    def page_number(canvas, doc):
        canvas.setFont("DejaVuSans", 8)
        canvas.drawRightString(landscape(A4)[0] - 28, 15, f"Страница {doc.page}")

    document.build(elements, onFirstPage=page_number, onLaterPages=page_number)
    return output.getvalue()


@router.get(
    "/debtors",
    tags=["Документы"],
    summary="Список задолжников (XLSX)",
    description=(
        "Только библиотекарь. Формирует таблицу просроченных невозвращенных выдач "
        "с учетом периода выдачи и жанра. Возвращает файл, а не JSON."
    ),
    response_class=Response,
    responses={
        **error_responses(401, 403, 422),
        200: {
            "description": "Файл XLSX",
            "headers": DOWNLOAD_HEADERS,
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        },
    },
)
def get_debtors_report(db: Database, filters: Filters):
    today = date.today()
    query = (
        filtered_loans(
            select(
                Reader.full_name,
                Reader.card_number,
                Publication.title,
                Copy.inventory_number,
                Loan.due_date,
            ),
            filters,
        )
        .join(Loan.reader)
        .where(Loan.return_date.is_(None), Loan.due_date < today)
        .order_by(Loan.due_date, Loan.id)
    )
    rows = db.execute(query).all()
    return Response(
        content=create_debtors_xlsx(rows, filters, today),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="debtors.xlsx"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/loans",
    tags=["Документы"],
    summary="Отчет о выдачах (PDF)",
    description=(
        "Только библиотекарь. Формирует отчет обо всех выдачах, соответствующих "
        "периоду выдачи и жанру. Возвращает файл, а не JSON."
    ),
    response_class=Response,
    responses={
        **error_responses(401, 403, 422),
        200: {
            "description": "Файл PDF",
            "headers": DOWNLOAD_HEADERS,
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
def get_loans_report(db: Database, filters: Filters):
    today = date.today()
    query = (
        filtered_loans(
            select(
                Reader.full_name,
                Reader.card_number,
                Publication.title,
                Copy.inventory_number,
                Loan.loan_date,
                Loan.due_date,
                Loan.return_date,
                loan_status(today),
            ),
            filters,
        )
        .join(Loan.reader)
        .order_by(Loan.loan_date.desc(), Loan.id.desc())
    )
    rows = db.execute(query).all()
    return Response(
        content=create_loans_pdf(rows, filters, today),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="loans.pdf"',
            "Cache-Control": "no-store",
        },
    )
