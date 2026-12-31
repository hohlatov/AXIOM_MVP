"""Журнал ошибок: ошибки по карточкам занятий «Пути»

Пять тем «Пути» идут на карточках движка Валентины — это не задания нашего банка, и ошибка на них в журнал не
попадала. Теперь запись журнала ссылается либо на задание банка (task_id), либо хранит карточку (card) с номером ОГЭ и
навыком. По карточкам открыта одна ошибка на навык. Прежние строки не меняются.

downgrade удаляет ошибки по карточкам: прежняя схема хранить их не может. Из наборов «Пятиминутки» карточки тоже уходят:
прежняя версия читает номера заданий как UUID и на карточке отвечала бы ошибкой 500.

Revision ID: d8c3f1a6b9e2
Revises: c5a9d3e7f2b4
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'd8c3f1a6b9e2'
down_revision = 'c5a9d3e7f2b4'
branch_labels = None
depends_on = None

UNFIXED_CARD = sa.text("status <> 'fixed' AND skill_id IS NOT NULL")


def upgrade() -> None:
    op.alter_column('mistakes', 'task_id', existing_type=sa.UUID(), nullable=True)
    op.alter_column('mistakes', 'attempt_id', existing_type=sa.UUID(), nullable=True)
    op.add_column('mistakes', sa.Column('number', sa.Integer(), nullable=True))
    op.add_column('mistakes', sa.Column('skill_id', sa.String(64), nullable=True))
    op.add_column('mistakes', sa.Column('card', postgresql.JSONB(), nullable=True))
    op.add_column('mistakes', sa.Column('last_wrong_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('mistakes', sa.Column('repeat_card', postgresql.JSONB(), nullable=True))
    op.add_column('mistakes', sa.Column('practice_attempt_id', sa.UUID(), nullable=True))
    op.add_column('mistakes', sa.Column('fixed_by_practice_attempt_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_mistakes_practice_attempt', 'mistakes', 'practice_attempts',
                          ['practice_attempt_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('fk_mistakes_fixed_by_practice_attempt', 'mistakes', 'practice_attempts',
                          ['fixed_by_practice_attempt_id'], ['id'], ondelete='SET NULL')
    op.create_check_constraint(
        'ck_mistakes_task_or_card', 'mistakes',
        '(task_id IS NOT NULL AND attempt_id IS NOT NULL AND card IS NULL) OR '
        '(task_id IS NULL AND card IS NOT NULL AND number IS NOT NULL AND skill_id IS NOT NULL '
        'AND practice_attempt_id IS NOT NULL)')
    op.create_index('uq_mistakes_user_skill_unfixed', 'mistakes', ['user_id', 'number', 'skill_id'], unique=True,
                    postgresql_where=UNFIXED_CARD)


def downgrade() -> None:
    op.execute('DELETE FROM mistakes WHERE task_id IS NULL')
    op.execute('''
        UPDATE learning_sessions s SET plan = (s.plan - 'cards') || jsonb_build_object(
            'tasks', (SELECT coalesce(jsonb_agg(t.id ORDER BY t.n), '[]') FROM jsonb_array_elements_text(s.plan->'tasks')
                      WITH ORDINALITY AS t(id, n) WHERE NOT jsonb_exists(s.plan->'cards', t.id)),
            'answers', (SELECT coalesce(jsonb_object_agg(a.key, a.value), '{}') FROM jsonb_each(s.plan->'answers') AS a
                        WHERE NOT jsonb_exists(s.plan->'cards', a.key)))
        WHERE s.mode = 'daily' AND jsonb_typeof(s.plan->'cards') = 'object'
    ''')
    op.drop_index('uq_mistakes_user_skill_unfixed', table_name='mistakes', postgresql_where=UNFIXED_CARD)
    op.drop_constraint('ck_mistakes_task_or_card', 'mistakes', type_='check')
    op.drop_constraint('fk_mistakes_fixed_by_practice_attempt', 'mistakes', type_='foreignkey')
    op.drop_constraint('fk_mistakes_practice_attempt', 'mistakes', type_='foreignkey')
    for column in ('fixed_by_practice_attempt_id', 'practice_attempt_id', 'repeat_card', 'last_wrong_at', 'card', 'skill_id', 'number'):
        op.drop_column('mistakes', column)
    op.alter_column('mistakes', 'attempt_id', existing_type=sa.UUID(), nullable=False)
    op.alter_column('mistakes', 'task_id', existing_type=sa.UUID(), nullable=False)
