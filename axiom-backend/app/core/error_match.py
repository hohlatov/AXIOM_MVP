"""
Классификация ошибки по неверному ответу — без LLM (docs/architecture/ai-integration.md, фаза 2).

У заданий из базы знаний есть дистракторы: типичные неверные ответы с кодом ошибки и подсказкой
(например, «$-2{,}5$» вместо «$2{,}5$» — ошибка знака при переносе). Если ответ ученика совпал
с дистрактором, мы знаем, что именно он сделал не так. Совпадения нет — ошибка есть, а причина
неизвестна: молчим, а не гадаем.
"""
from dataclasses import dataclass

from app.core.answer_check import answers_match


@dataclass(frozen=True)
class ErrorMatch:
    code: str    # «3.1.1.sign_transfer»
    title: str   # название ошибки из каталога: «Ошибка знака при переносе слагаемого»
    hint: str    # подсказка именно к этому неверному ответу (текст с формулами в $...$)


def find_by_code(error_hints: list[dict] | None, code: str | None) -> ErrorMatch | None:
    """Описание уже опознанной ошибки (из журнала) по её коду."""
    for hint in error_hints or []:
        if code and hint["error_code"] == code:
            return ErrorMatch(code=code, title=hint.get("title", ""), hint=hint.get("hint", ""))
    return None


def match_error(error_hints: list[dict] | None, answer: str | None) -> ErrorMatch | None:
    if not error_hints or answer is None or not answer.strip():
        return None
    for hint in error_hints:
        if answers_match(answer, hint["answer"]):
            return ErrorMatch(code=hint["error_code"], title=hint.get("title", ""), hint=hint.get("hint", ""))
    return None
