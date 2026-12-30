"""add article cover

Revision ID: b7d9e1f3a5c8
Revises: f3c5d7a9b1e2
Create Date: 2026-12-30 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d9e1f3a5c8"
down_revision: Union[str, None] = "f3c5d7a9b1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable cover image bytes to articles."""
    op.add_column("article", sa.Column("cover", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    """Remove the article cover column."""
    op.drop_column("article", "cover")
