from .errors import TITLES

PROBLEM_SCHEMA = {
    "type": "object",
    "required": ["type", "title", "status", "detail"],
    "properties": {
        "type": {"type": "string", "example": "about:blank"},
        "title": {"type": "string", "description": "Краткое название ошибки"},
        "status": {"type": "integer", "description": "HTTP-код ответа"},
        "detail": {"type": "string", "description": "Сообщение об ошибке"},
        "field": {"type": "string", "description": "Поле, в котором обнаружена ошибка"},
        "errors": {
            "type": "array",
            "description": "Список ошибок проверки входных данных",
            "items": {
                "type": "object",
                "required": ["field", "message"],
                "properties": {
                    "field": {"type": ["string", "null"]},
                    "message": {"type": "string"},
                },
            },
        },
    },
}


def error_responses(*codes):
    responses = {}
    for code in (*codes, 500):
        responses[code] = {
            "description": TITLES[code],
            "content": {"application/problem+json": {"schema": PROBLEM_SCHEMA}},
        }
        if code == 401:
            responses[code]["headers"] = {
                "WWW-Authenticate": {
                    "description": "Требуемая схема аутентификации",
                    "schema": {"type": "string", "example": "Bearer"},
                }
            }
    return responses


LOCATION = {
    "Location": {
        "description": "Относительный адрес созданного ресурса",
        "schema": {"type": "string"},
    }
}

DOWNLOAD_HEADERS = {
    "Content-Disposition": {
        "description": "Вложение и имя файла",
        "schema": {"type": "string"},
    },
    "Cache-Control": {
        "description": "Запрет кэширования документа",
        "schema": {"type": "string", "example": "no-store"},
    },
}
