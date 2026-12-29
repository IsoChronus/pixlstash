"""Index the rated pictures the smart score learns from, in the order it reads them.

Revision ID: 0178_add_smart_score_example_index
Revises: 0177_rebuild_16_bit_grey_picture_data
Create Date: 2026-12-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0178_add_smart_score_example_index"
down_revision: Union[str, None] = "0177_rebuild_16_bit_grey_picture_data"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

__all__ = ["revision", "down_revision", "branch_labels", "depends_on"]


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("picture"):
        return
    op.create_index(
        "ix_picture_smart_score_examples",
        "picture",
        ["deleted", "score", "created_at"],
        sqlite_where=sa.text("score IS NOT NULL AND image_embedding IS NOT NULL"),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_picture_smart_score_examples", table_name="picture", if_exists=True
    )
