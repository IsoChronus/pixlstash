"""Index the grid's order by image size and by text content.

The same shape as the stack leader indexes of 0052, for the two sorts that had
none. ``deleted`` leads although every row in the index has the same value:
without statistics SQLite prefers ``ix_picture_deleted`` to an index on which
the query has no equality term.

Revision ID: 0177_add_size_and_text_grid_indexes
Revises: 0176_add_character_reference_centre
Create Date: 2026-12-28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0177_add_size_and_text_grid_indexes"
down_revision: Union[str, None] = "0176_add_character_reference_centre"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

__all__ = ["revision", "down_revision", "branch_labels", "depends_on"]

_LEADERS = sa.text("deleted = 0 AND (stack_id IS NULL OR stack_position = 0)")


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("picture"):
        return
    for name, key in (
        ("ix_picture_grid_leaders_image_size", sa.text("width * height")),
        ("ix_picture_grid_leaders_text_score", "text_score"),
    ):
        # ``IF NOT EXISTS``, because the inspector does not list an index that
        # holds an expression.
        op.create_index(
            name,
            "picture",
            ["deleted", key, "id"],
            sqlite_where=_LEADERS,
            if_not_exists=True,
        )
    # Only where someone ran ANALYZE by hand. Beside indexes with statistics, one
    # without them looks smallest, and the grid's other sorts would take it and
    # sort every picture.
    if inspector.has_table("sqlite_stat1"):
        op.execute("ANALYZE picture")


def downgrade() -> None:
    for name in (
        "ix_picture_grid_leaders_image_size",
        "ix_picture_grid_leaders_text_score",
    ):
        op.drop_index(name, table_name="picture", if_exists=True)
