from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

# Список обязателен и закрыт (не произвольная строка) — иначе опечатки на фронте
# тихо плодят мусорные имена событий, которые потом не сойдутся в отчётах.
# Источник — docs/product/analytics-spec.md, §3-4.
ALLOWED_EVENTS: set[str] = {
    # Auth
    "signup", "signup_failed",
    "login", "login_failed",
    "logout",
    "account_deleted",  # анонимно: аккаунта уже нет
    "vk_oauth_started", "vk_oauth_failed",
    "password_reset_requested", "password_reset_completed",
    # Навигация / основные экраны
    "landing_viewed",  # + utm_source/utm_medium/utm_campaign первого визита и домен referrer
    "page_viewed",     # каждый переход по сайту, путь без параметров (журнал действий, docs/security/user-action-log.md)
    "dashboard_viewed",
    "recommendation_clicked",
    # Диагностика
    "diagnostic_started", "diagnostic_completed", "diagnostic_abandoned",
    # Тренажёр
    "task_started", "task_completed", "task_failed",
    # ИИ-ассистент
    "AI_opened", "AI_message", "AI_message_failed",
    # Обратная связь
    "feedback_submitted",
    # Диагностика фронтенда
    "client_error_shown",
    "grade_content_mismatch_shown",
    # Геймификация W0 (docs/product/user-scenarios, события из сценариев S01–S04, S10, N01)
    "session_started", "session_focus_changed", "session_completed", "session_abandoned",
    "content_exhausted", "session_summary_viewed",
    "mistake_retry", "mistake_review_opened", "task_content_reported",
    "struggle_detected", "struggle_option_selected",
    "rhythm_goal_changed", "rhythm_pause_set",
    "level_up",
    # Путь ученика: цель, путь, входная диагностика, занятие по теме
    "goal_set", "path_viewed", "placement_started", "placement_completed",
    "lesson_started", "lesson_branch", "lesson_action", "lesson_finished", "lesson_opening_revealed",
    # Варианты ОГЭ (docs/architecture/valentina-ui-migration.md)
    "oge_variant_started", "oge_variant_finished", "oge_part2_checked",
    # Навыки (фаза 3)
    "skill_theory_opened",
    # Запись ответа (гипотеза E1): сервер вернул «уточни запись» — из него доля уточнений, порог ≤ 5 %
    "answer_clarification_shown",
    # «Решаем вместе» — пошаговый разбор (гипотеза: после него чаще закрывают ошибку похожим заданием)
    "together_started", "together_step", "together_done",
    # «Пятиминутка» (гипотеза: ежедневный короткий ритуал поднимает D1/D7)
    "daily_opened", "daily_completed", "reminders_changed",
    # Кабинет учителя (гипотеза: учитель приводит класс — быстрый путь к пилоту и проверка канала «школы»)
    "class_created", "class_joined", "class_assignment_created", "class_challenge_started",
    # Фичи роста (docs/product/growth-features.md): A1 прогноз без регистрации, A2 отчёт родителю, A4 «позови друга»,
    # R1 план недели, R6 + A6 карточки «поделиться», «Сообщить об ошибке»
    "quiz_started", "quiz_finished", "quiz_register_clicked", "quiz_claimed",
    "parent_link_requested", "invite_copied", "invite_vk_shared", "referral_linked",
    "plan_number_opened", "share_clicked", "achievement_seen", "problem_reported",
    # «Моя страница» (docs/product/my-page.md): пользуются ли оформлением, магазином и подарками
    "look_changed", "shop_bought", "gift_sent", "gift_received",
    # Заготовки на будущее — фичи ещё нет, но схема закреплена заранее
    # (см. analytics-spec.md §3), чтобы её не забыли при реализации.
    "onboarding_completed", "hint_used",
    "subscription_started", "subscription_cancelled",
}


class EventIn(BaseModel):
    event_name: str
    anonymous_id: str = Field(min_length=1, max_length=64)
    properties: dict[str, Any] = Field(default_factory=dict)
    session_id: str | None = Field(default=None, max_length=64)
    page: str | None = Field(default=None, max_length=255)
    occurred_at: datetime
