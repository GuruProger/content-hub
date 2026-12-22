"""lowercase user identity fields

Revision ID: 9b4e7c2a6d18
Revises: c8f2a1d7e4b3
Create Date: 2026-12-22 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine import Connection


# revision identifiers, used by Alembic.
revision: str = "9b4e7c2a6d18"
down_revision: Union[str, None] = "c8f2a1d7e4b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _find_conflicts(connection: Connection, column: str) -> list[tuple[str, str]]:
    rows = connection.execute(
        sa.text(
            f'SELECT lower({column}) AS normalized, '
            f"string_agg(id::text || ':' || {column}, ', ' ORDER BY id) "
            f'AS conflicts FROM "user" '
            f"GROUP BY lower({column}) HAVING count(*) > 1"
        )
    ).fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]


def upgrade() -> None:
    """Lowercase existing usernames and emails, failing on normalization conflicts."""
    connection = op.get_bind()
    conflicts: list[str] = []
    for column in ("username", "email"):
        for normalized, entries in _find_conflicts(connection, column):
            conflicts.append(f"user.{column} {normalized!r} <- {entries}")
    if conflicts:
        raise RuntimeError(
            "Cannot lowercase user identity fields because normalization "
            "would create duplicates: " + "; ".join(conflicts)
        )

    op.execute(
        sa.text(
            'UPDATE "user" SET username = lower(username) '
            "WHERE username <> lower(username)"
        )
    )
    op.execute(
        sa.text(
            'UPDATE "user" SET email = lower(email) '
            "WHERE email <> lower(email)"
        )
    )


def downgrade() -> None:
    """Lowercasing is intentionally irreversible."""
    pass
