"""second look record code

One nullable column on ``second_look_volunteer``: ``record_code``, the code printed on a volunteer's hours record so a
counselor can check it on the public verify page (services/second_look_hours.py). It is set the first time the
record unlocks, so every existing volunteer starts with NULL.

Additive and reversible. ADD COLUMN plus CREATE UNIQUE INDEX are plain statements on SQLite, so the table is not
rebuilt and no vote that cascades from a volunteer is at risk. SQLite lets a unique index hold any number of NULLs.

Revision ID: a4d9c2e7f150
Revises: 8e1f4b2c6a93
Create Date: 2026-11-30 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4d9c2e7f150'
down_revision: Union[str, None] = '8e1f4b2c6a93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('second_look_volunteer', sa.Column('record_code', sa.String(length=16), nullable=True))
    op.create_index(op.f('ix_second_look_volunteer_record_code'), 'second_look_volunteer', ['record_code'],
                    unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_second_look_volunteer_record_code'), table_name='second_look_volunteer')
    with op.batch_alter_table('second_look_volunteer', schema=None) as batch_op:
        batch_op.drop_column('record_code')
