"""second look care signals

Four nullable columns on ``second_look_vote``, a short summary of how the pointer behaved during each check:
``pointer_on_images_ms`` (time over the three pictures), ``pointer_travel_px`` (how far it moved), ``pointer_pauses``
(rests of 300 ms or more) and ``answer_input`` (mouse, touch, pen or keyboard). services/second_look_care.py turns them,
with the answer time and same-answer runs, into a care score. Answers saved before this have NULL in all four.

Additive and reversible. ADD COLUMN is a plain statement on SQLite, so the table is not rebuilt.

Revision ID: c3f8a1d6e927
Revises: a4d9c2e7f150
Create Date: 2026-12-03 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f8a1d6e927'
down_revision: Union[str, None] = 'a4d9c2e7f150'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ('pointer_on_images_ms', sa.Integer()),
    ('pointer_travel_px', sa.Integer()),
    ('pointer_pauses', sa.Integer()),
    ('answer_input', sa.String(length=8)),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column('second_look_vote', sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('second_look_vote', schema=None) as batch_op:
        for name, _ in reversed(COLUMNS):
            batch_op.drop_column(name)
