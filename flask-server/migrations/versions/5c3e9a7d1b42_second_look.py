"""second look

``second_look_item`` - one "Is this outline right?" check: a structure of a case shown on three pictures, with the
planted truth and whether it is a hidden known-answer (gold) or tutorial check.
``second_look_volunteer`` - a nickname under a signed-in account (an account may hold several for a local pilot).
``second_look_vote`` - one volunteer's answer to one check, with an optional tapped spot. One per volunteer per item.
See models/second_look.py.

Purely additive and reversible: the three tables come up empty and nothing existing is touched.

Revision ID: 5c3e9a7d1b42
Revises: f7d2a9c41e68
Create Date: 2026-11-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5c3e9a7d1b42'
down_revision: Union[str, None] = 'f7d2a9c41e68'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'second_look_item',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('batch', sa.String(length=64), nullable=False),
        sa.Column('case_number', sa.Integer(), nullable=False),
        sa.Column('case_id', sa.String(length=32), nullable=False),
        sa.Column('structure', sa.String(length=64), nullable=False),
        sa.Column('variant', sa.String(length=16), nullable=False),
        sa.Column('truth', sa.String(length=16), nullable=False),
        sa.Column('is_gold', sa.Boolean(), nullable=False),
        sa.Column('is_tutorial', sa.Boolean(), nullable=False),
        sa.Column('slices', sa.JSON(), nullable=False),
        sa.Column('changed_image_index', sa.Integer(), nullable=True),
        sa.Column('image_paths', sa.JSON(), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=True),
        sa.Column('handed_out_assignment_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['handed_out_assignment_id'], ['annotation_assignment.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('second_look_item', schema=None) as batch_op:
        batch_op.create_index('ix_second_look_item_batch', ['batch'], unique=False)
        batch_op.create_index('ix_second_look_item_case_number', ['case_number'], unique=False)

    op.create_table(
        'second_look_volunteer',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('nickname', sa.String(length=40), nullable=False),
        sa.Column('tutorial_done', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user_account.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('second_look_volunteer', schema=None) as batch_op:
        batch_op.create_index('ix_second_look_volunteer_user_id', ['user_id'], unique=False)

    op.create_table(
        'second_look_vote',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('item_id', sa.String(length=36), nullable=False),
        sa.Column('volunteer_id', sa.String(length=36), nullable=False),
        sa.Column('answer', sa.String(length=16), nullable=False),
        sa.Column('tap_image_index', sa.Integer(), nullable=True),
        sa.Column('tap_x', sa.Float(), nullable=True),
        sa.Column('tap_y', sa.Float(), nullable=True),
        sa.Column('elapsed_ms', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['item_id'], ['second_look_item.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volunteer_id'], ['second_look_volunteer.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('item_id', 'volunteer_id', name='uq_second_look_vote_item_volunteer'),
    )
    with op.batch_alter_table('second_look_vote', schema=None) as batch_op:
        batch_op.create_index('ix_second_look_vote_item_id', ['item_id'], unique=False)
        batch_op.create_index('ix_second_look_vote_volunteer_id', ['volunteer_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('second_look_vote', schema=None) as batch_op:
        batch_op.drop_index('ix_second_look_vote_volunteer_id')
        batch_op.drop_index('ix_second_look_vote_item_id')
    op.drop_table('second_look_vote')
    with op.batch_alter_table('second_look_volunteer', schema=None) as batch_op:
        batch_op.drop_index('ix_second_look_volunteer_user_id')
    op.drop_table('second_look_volunteer')
    with op.batch_alter_table('second_look_item', schema=None) as batch_op:
        batch_op.drop_index('ix_second_look_item_case_number')
        batch_op.drop_index('ix_second_look_item_batch')
    op.drop_table('second_look_item')
