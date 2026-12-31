"""Как журнал действий (app/api/v1/actions_admin.py) называет то, что делал ученик: по-русски, без имён маршрутов и
событий. Неизвестное — как есть, чтобы новое действие не пропало из ленты, пока ему не дали название."""
import re

# Раздел, в котором дан ответ (task_attempts.session_block). None — тренажёр.
BLOCK_TITLES = {
    None: "Тренажёр", "daily": "Пятиминутка", "oge": "Задания ОГЭ", "placement": "Входная проверка",
    "skills": "Навыки", "retry": "Занятие · повтор задания", "check": "Занятие · проверка",
    "training": "Занятие · тренировка", "control": "Занятие · контроль", "review": "Занятие · повторение",
}
LESSON_STAGES = {"check": "проверка", "training": "тренировка", "control": "контроль", "review": "повторение",
                 "retry": "повтор задания", "daily": "пятиминутка", "journal": "журнал ошибок"}

STATUS_TEXT = {
    400: "неверный запрос", 401: "не вошёл в аккаунт", 403: "нет доступа", 404: "не найдено (или раздел закрыт)",
    409: "задание уже сменилось или занятие закончено", 413: "слишком большой запрос",
    422: "ответ не принят", 429: "слишком часто — сработало ограничение", 500: "ошибка сервера",
    502: "сервис недоступен", 503: "проверка временно недоступна", 504: "сервис не ответил вовремя",
}

PAGE_TITLES = {
    "": "Главная", "path": "Путь", "lesson": "Занятие", "lessons": "Уроки", "practice": "Практика", "oge": "Варианты ОГЭ",
    "skills": "Навыки", "daily": "Пятиминутка", "placement": "Входная проверка", "trainer": "Тренажёр",
    "training": "Тренировка", "assistant": "Помощник", "mistakes": "Мои ошибки", "account": "Аккаунт", "goal": "Цель",
    "quiz": "Быстрая проверка", "login": "Вход", "register": "Регистрация", "help": "Помощь", "parent": "Для родителя",
    "teacher": "Кабинет учителя", "join": "Вступление в класс", "privacy": "Политика конфиденциальности",
    "consent": "Согласие", "forgot-password": "Забыл пароль", "reset-password": "Новый пароль", "r": "Приглашение",
    "s": "Карточка «поделиться»",
}

SOURCES = {
    "practice": "практика", "topic_lesson": "урок", "lesson_card": "занятие «Пути»", "lesson": "занятие", "oge_variant": "вариант ОГЭ",
    "oge_training": "задания ОГЭ", "oge_similar": "похожее задание ОГЭ", "daily": "Пятиминутка", "skills": "навыки", "quiz": "быстрая проверка",
    "placement": "входная проверка", "oge": "задания ОГЭ", "trainer": "тренажёр",
}

EVENT_TITLES = {
    "signup": "Зарегистрировался", "signup_failed": "Регистрация не удалась", "login": "Вошёл",
    "login_failed": "Вход не удался", "logout": "Вышел", "vk_oauth_started": "Вход через VK: начал",
    "vk_oauth_failed": "Вход через VK не удался", "password_reset_requested": "Запросил сброс пароля",
    "password_reset_completed": "Сменил пароль", "landing_viewed": "Открыл лендинг", "dashboard_viewed": "Открыл главную",
    "recommendation_clicked": "Нажал рекомендацию", "diagnostic_started": "Начал диагностику",
    "diagnostic_completed": "Закончил диагностику", "diagnostic_abandoned": "Бросил диагностику",
    "task_started": "Открыл задание", "task_completed": "Верный ответ", "task_failed": "Неверный ответ",
    "AI_opened": "Открыл помощника", "AI_message": "Написал помощнику", "AI_message_failed": "Помощник не ответил",
    "feedback_submitted": "Написал команде", "client_error_shown": "Показали ошибку на экране",
    "grade_content_mismatch_shown": "Показали задания не своего класса", "session_started": "Начал занятие",
    "session_focus_changed": "Сменил тему занятия", "session_completed": "Закончил занятие",
    "session_abandoned": "Бросил занятие", "content_exhausted": "Задания закончились",
    "session_summary_viewed": "Посмотрел итог занятия", "mistake_retry": "Перерешивает ошибку",
    "mistake_review_opened": "Открыл разбор ошибки", "task_content_reported": "Пожаловался на задание",
    "struggle_detected": "Застрял на задании", "struggle_option_selected": "Выбрал, что делать, когда застрял",
    "rhythm_goal_changed": "Изменил цель по ритму", "rhythm_pause_set": "Поставил паузу", "level_up": "Новый уровень",
    "goal_set": "Задал цель", "path_viewed": "Открыл путь", "placement_started": "Начал входную проверку",
    "placement_completed": "Закончил входную проверку", "lesson_started": "Начал занятие",
    "lesson_branch": "Развилка в занятии", "lesson_action": "Действие в занятии", "lesson_finished": "Закончил занятие",
    "lesson_opening_revealed": "Открыл ответ на вопрос урока", "oge_variant_started": "Начал вариант ОГЭ",
    "oge_variant_finished": "Закончил вариант ОГЭ", "oge_review_opened": "Увидел разбор варианта",
    "oge_review_retry_started": "Начал перерешивать ошибки варианта", "oge_similar_opened": "Открыл похожее задание",
    "oge_part2_checked": "Проверил решение части 2",
    "skill_theory_opened": "Открыл теорию навыка", "answer_clarification_shown": "Попросили уточнить запись ответа",
    "together_started": "«Решим вместе»: начал", "together_step": "«Решим вместе»: шаг",
    "together_done": "«Решим вместе»: закончил", "daily_opened": "Открыл Пятиминутку",
    "daily_completed": "Закончил Пятиминутку", "reminders_changed": "Изменил напоминания",
    "class_created": "Создал класс", "class_joined": "Вступил в класс", "class_assignment_created": "Задал задание классу",
    "class_challenge_started": "Начал вызов классу", "quiz_started": "Начал быструю проверку",
    "quiz_finished": "Закончил быструю проверку", "quiz_register_clicked": "Быстрая проверка → регистрация",
    "quiz_claimed": "Сохранил быструю проверку", "parent_link_requested": "Подключает родителя",
    "invite_copied": "Скопировал приглашение", "invite_vk_shared": "Поделился приглашением в VK",
    "referral_linked": "Пришёл по приглашению", "plan_number_opened": "Открыл номер в плане",
    "share_clicked": "Нажал «поделиться»", "achievement_seen": "Посмотрел награду",
    "look_changed": "Изменил свою страницу", "shop_bought": "Купил в магазине", "gift_sent": "Купил подарок другу",
    "gift_received": "Принял подарок",
    "problem_reported": "Сообщил об ошибке", "onboarding_completed": "Прошёл знакомство", "hint_used": "Взял подсказку",
}
# В общей ленте эти события дублируют строку ответа (там есть и сам ответ) — показываем их только в фильтре «события»
DUPLICATED_BY_ANSWERS = {"task_completed", "task_failed"}

# Свойства событий: ключ → подпись (None — значение само по себе понятно)
PROPERTY_TITLES = {"source": None, "number": "№", "oge_number": "№", "topic": None, "phase": "этап", "mode": "режим",
                   "action": "действие", "kind": None, "level": "уровень", "reason": "причина", "retry": None,
                   "assisted": None, "strong": "сильных тем", "growth": "точек роста", "correct": "верных",
                   "to_retry": "к перерешиванию", "count": "заданий"}


def page_title(path: str | None) -> str:
    first = (path or "/").strip("/").split("/")[0]
    return PAGE_TITLES.get(first, path or "/")


def status_text(status: int) -> str:
    return STATUS_TEXT.get(status, "ошибка" if status >= 400 else "ок")


def _property(key: str, value) -> str | None:
    if value in (None, "", [], {}):
        return None
    if key == "source":
        return SOURCES.get(str(value), str(value))
    if key in ("retry", "assisted"):
        return {"retry": "повторная попытка", "assisted": "после подсказки"}[key] if value is True else None
    if key == "phase":
        return f"этап «{LESSON_STAGES.get(str(value), value)}»"
    label = PROPERTY_TITLES.get(key, key)
    text = str(value)[:60]
    if label is None:
        return text
    return f"{label}{text}" if label == "№" else f"{label}: {text}"


def event_line(name: str, page: str | None, properties: dict | None) -> tuple[str, str]:
    """(заголовок, подробности) события фронтенда."""
    props = dict(properties or {})
    if name == "page_viewed":
        return f"Открыл страницу «{page_title(page)}»", page or ""
    title = EVENT_TITLES.get(name, name)
    skip = {"task_id", "lesson_id", "anonymous_id", "session_id"}
    parts = [p for k, v in props.items() if k not in skip for p in [_property(k, v)] if p]
    return title, " · ".join(parts[:6])


def task_snippet(text: str | None, limit: int = 90) -> str:
    """Начало условия одной строкой: без лишних пробелов и переносов, LaTeX — как есть."""
    if not text:
        return ""
    s = re.sub(r"\s+", " ", text).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit - 1]
    if cut.count("$") % 2:          # не разрезаем формулу: в админке она рисуется, а половина «$…» — нет
        cut = cut[:cut.rindex("$")]
    return cut.rstrip() + "…"
