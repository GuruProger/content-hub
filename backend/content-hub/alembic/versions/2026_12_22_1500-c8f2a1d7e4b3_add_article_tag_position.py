"""add article tag position

Revision ID: c8f2a1d7e4b3
Revises: 3a7c9e5f1b2d
Create Date: 2026-12-22 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c8f2a1d7e4b3"
down_revision: Union[str, None] = "3a7c9e5f1b2d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BACKFILL_POSITIONS = """
WITH ranked AS (
    SELECT
        article_id,
        tag_id,
        row_number() OVER (PARTITION BY article_id ORDER BY tag_id) - 1 AS pos
    FROM article_tag
)
UPDATE article_tag
SET position = ranked.pos
FROM ranked
WHERE article_tag.article_id = ranked.article_id
  AND article_tag.tag_id = ranked.tag_id
"""


def upgrade() -> None:
    """Add article_tag.position and backfill deterministic positions."""
    op.add_column(
        "article_tag",
        sa.Column(
            "position",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.execute(BACKFILL_POSITIONS)


def downgrade() -> None:
    """Drop article_tag.position."""
    op.drop_column("article_tag", "position")
