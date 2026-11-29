from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

TITLES = {
    400: "Некорректный запрос",
    401: "Требуется аутентификация",
    403: "Доступ запрещен",
    404: "Ресурс не найден",
    405: "Метод не разрешен",
    409: "Конфликт данных",
    422: "Ошибка проверки данных",
    500: "Внутренняя ошибка сервера",
}


def problem_response(status, detail, field=None, errors=None, headers=None):
    try:
        title = TITLES.get(status) or HTTPStatus(status).phrase
    except ValueError:
        title = "Ошибка запроса"

    content = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
    }
    if field is not None:
        content["field"] = field
    if errors is not None:
        content["errors"] = errors

    return JSONResponse(
        status_code=status,
        content=content,
        media_type="application/problem+json",
        headers=headers,
    )


def validation_message(error):
    messages = {
        "missing": "Заполните обязательное поле",
        "string_too_short": "Введите значение",
        "string_too_long": "Превышена допустимая длина",
        "int_type": "Введите целое число",
        "int_parsing": "Введите целое число",
        "greater_than": "Введите положительное число",
        "greater_than_equal": "Значение меньше допустимого предела",
        "less_than_equal": "Значение превышает допустимый предел",
        "date_from_datetime_parsing": "Введите корректную дату",
        "date_parsing": "Введите корректную дату",
        "json_invalid": "Некорректный JSON",
    }
    message = error.get("msg", "")
    if error["type"] == "value_error" and message.startswith("Value error, "):
        return message.removeprefix("Value error, ")
    return messages.get(error["type"], "Проверьте введенные данные")


def register_error_handlers(app: FastAPI):
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        detail = exc.detail
        field = None
        if isinstance(detail, dict):
            field = detail.get("field")
            detail = detail.get("message")
        if not isinstance(detail, str):
            detail = TITLES.get(exc.status_code, "Не удалось выполнить запрос")
        if exc.status_code == 404 and detail == "Not Found":
            detail = "Запрошенный ресурс не найден"
        elif exc.status_code == 405 and detail == "Method Not Allowed":
            detail = "HTTP-метод не поддерживается для этого адреса"
        return problem_response(exc.status_code, detail, field=field, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = []
        for error in exc.errors():
            location = error.get("loc", ())
            field = location[-1] if len(location) > 1 else None
            if not isinstance(field, str):
                field = None
            errors.append({"field": field, "message": validation_message(error)})

        first = errors[0] if errors else {"field": None, "message": "Некорректные данные"}
        return problem_response(422, first["message"], field=first["field"], errors=errors)

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        return problem_response(500, "Не удалось выполнить запрос")
