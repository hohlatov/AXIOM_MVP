"""cascade delete on user-owned data

Revision ID: 459b7728b9ef
Revises: 51d1a655fd7c
Create Date: 2026-09-12 03:12:47.071717

Closes docs/architecture/technical-debt.md, H5: none of the FKs from
user-owned tables back to `users` had ON DELETE behaviour, so deleting a
user account (152-FZ "right to erasure") was impossible without manually
truncating 6+ child tables in the right order first.

Personal content (diagnostics, chat, trainer attempts, knowledge state,
feedback) cascades — there is no legitimate reason to keep it once the
account it belongs to is gone. analytics_events.user_id is the one
exception: SET NULL, not CASCADE — the event row itself (an anonymous
funnel/count signal) stays useful for aggregate analysis after the
personal link is severed; it isn't personal content in the same sense.

trainer_tasks (content, not user data) is untouched on purpose.

Postgres has no "ALTER CONSTRAINT ... ON DELETE" — each FK is dropped and
recreated with the same name so this migration is transparent to the ORM
models (which already declare the matching ondelete= now) and to anything
that might reference the constraint name.
"""
from alembic import op


revision = '459b7728b9ef'
down_revision = '51d1a655fd7c'
branch_labels = None
depends_on = None

# (constraint_name, table, column, referred_table, referred_column, ondelete)
CASCADE_FKS = [
    ("chat_sessions_user_id_fkey", "chat_sessions", "user_id", "users", "id"),
    ("chat_messages_session_id_fkey", "chat_messages", "session_id", "chat_sessions", "id"),
    ("diagnostic_sessions_user_id_fkey", "diagnostic_sessions", "user_id", "users", "id"),
    ("diagnostic_answers_session_id_fkey", "diagnostic_answers", "session_id", "diagnostic_sessions", "id"),
    ("diagnostic_results_session_id_fkey", "diagnostic_results", "session_id", "diagnostic_sessions", "id"),
    ("task_attempts_user_id_fkey", "task_attempts", "user_id", "users", "id"),
    ("knowledge_state_user_id_fkey", "knowledge_state", "user_id", "users", "id"),
    ("feedback_user_id_fkey", "feedback", "user_id", "users", "id"),
]

SET_NULL_FKS = [
    ("analytics_events_user_id_fkey", "analytics_events", "user_id", "users", "id"),
]


def upgrade() -> None:
    for name, table, column, ref_table, ref_column in CASCADE_FKS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, ref_table, [column], [ref_column], ondelete="CASCADE")

    for name, table, column, ref_table, ref_column in SET_NULL_FKS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, ref_table, [column], [ref_column], ondelete="SET NULL")


def downgrade() -> None:
    for name, table, column, ref_table, ref_column in SET_NULL_FKS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, ref_table, [column], [ref_column])

    for name, table, column, ref_table, ref_column in reversed(CASCADE_FKS):
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, ref_table, [column], [ref_column])
