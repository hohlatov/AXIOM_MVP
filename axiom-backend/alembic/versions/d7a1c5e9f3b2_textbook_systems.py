"""trainer_tasks: systems of equations written as in a textbook (brace, one equation per line); fix one broken formula

Revision ID: d7a1c5e9f3b2
Revises: c6f0b4d8e2a9
Create Date: 2026-11-21
"""
import re

from alembic import op
import sqlalchemy as sa

from app.content.generators import textbook_system


revision = 'd7a1c5e9f3b2'
down_revision = 'c6f0b4d8e2a9'
branch_labels = None
depends_on = None

# «$-8 ^\circC$» — KaTeX не знает \circC и рисует ошибку; градусы — внутри формулы, буква C — после неё
BROKEN_DEGREE = re.compile(r"\s*\^\\circ([A-Za-zА-Яа-я])\$")


def upgrade() -> None:
    conn = op.get_bind()
    tasks = sa.table('trainer_tasks', sa.column('id'), sa.column('question'))
    rows = conn.execute(sa.select(tasks.c.id, tasks.c.question).where(
        sa.or_(tasks.c.question.like('Решите систему%'),
               tasks.c.question.contains('\\circ', autoescape=True)))).all()
    for task_id, question in rows:
        fixed = textbook_system(question) or BROKEN_DEGREE.sub(r"^\\circ$\1", question)
        if fixed != question:
            conn.execute(sa.update(tasks).where(tasks.c.id == task_id).values(question=fixed))


def downgrade() -> None:
    # Содержание заданий: старая запись в строку была хуже, возвращать её незачем
    pass
