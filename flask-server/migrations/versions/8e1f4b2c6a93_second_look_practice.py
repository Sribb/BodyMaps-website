"""second look practice

Two nullable columns on ``second_look_item`` for the practice items of the learning guide: ``correct_image_paths``
(the three correct-outline pictures for the same slices) and ``marker`` (where the planted mistake is, so the
feedback can circle it). Only practice items set them; see models/second_look.py.

Additive and reversible: existing rows get NULL in both, and nothing else is touched. Adding a nullable column is a
plain ALTER TABLE ADD COLUMN on SQLite, so the table is not rebuilt and no vote that cascades from an item is at risk.

Revision ID: 8e1f4b2c6a93
Revises: 5c3e9a7d1b42
Create Date: 2026-11-28 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8e1f4b2c6a93'
down_revision: Union[str, None] = '5c3e9a7d1b42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('second_look_item', schema=None) as batch_op:
        batch_op.add_column(sa.Column('correct_image_paths', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('marker', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('second_look_item', schema=None) as batch_op:
        batch_op.drop_column('marker')
        batch_op.drop_column('correct_image_paths')
