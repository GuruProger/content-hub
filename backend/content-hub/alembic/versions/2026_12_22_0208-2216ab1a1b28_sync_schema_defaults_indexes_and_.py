"""sync schema defaults indexes and cascades

Revision ID: 2216ab1a1b28
Revises: d692800f8637
Create Date: 2026-12-22 02:08:52.348608

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2216ab1a1b28"
down_revision: Union[str, None] = "d692800f8637"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACCOUNT_STATUS_ENUM = sa.Enum("ACTIVE", "DELETED", "BANNED", name="account_status")


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "user",
        "status",
        existing_type=ACCOUNT_STATUS_ENUM,
        existing_nullable=False,
        server_default=sa.text("'ACTIVE'::account_status"),
    )
    for table_name in ("user", "article"):
        columns = ("created_at", "updated_at") if table_name == "article" else ("created_at",)
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=sa.text("now()"),
            )

    op.create_index("ix_article_user_id", "article", ["user_id"], unique=False)
    op.create_index("ix_comment_article_id", "comment", ["article_id"], unique=False)
    op.create_index("ix_comment_user_id", "comment", ["user_id"], unique=False)
    op.create_index("ix_article_tag_tag_id", "article_tag", ["tag_id"], unique=False)
    op.create_index("ix_like_article_user_id", "like_article", ["user_id"], unique=False)
    op.create_index("ix_like_comment_user_id", "like_comment", ["user_id"], unique=False)
    op.create_index("ix_article_created_at", "article", ["created_at"], unique=False)

    op.drop_constraint("fk_article_user_id_user", "article", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_user_id_user",
        "article",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("fk_comment_article_id_article", "comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_comment_article_id_article",
        "comment",
        "article",
        ["article_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_comment_user_id_user", "comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_comment_user_id_user",
        "comment",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("fk_article_tag_article_id_article", "article_tag", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_tag_article_id_article",
        "article_tag",
        "article",
        ["article_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_article_tag_tag_id_tag", "article_tag", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_tag_tag_id_tag",
        "article_tag",
        "tag",
        ["tag_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("fk_like_article_article_id_article", "like_article", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_article_article_id_article",
        "like_article",
        "article",
        ["article_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_like_article_user_id_user", "like_article", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_article_user_id_user",
        "like_article",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("fk_like_comment_comment_id_comment", "like_comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_comment_comment_id_comment",
        "like_comment",
        "comment",
        ["comment_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_like_comment_user_id_user", "like_comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_comment_user_id_user",
        "like_comment",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_like_comment_user_id_user", "like_comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_comment_user_id_user",
        "like_comment",
        "user",
        ["user_id"],
        ["id"],
    )
    op.drop_constraint("fk_like_comment_comment_id_comment", "like_comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_comment_comment_id_comment",
        "like_comment",
        "comment",
        ["comment_id"],
        ["id"],
    )

    op.drop_constraint("fk_like_article_user_id_user", "like_article", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_article_user_id_user",
        "like_article",
        "user",
        ["user_id"],
        ["id"],
    )
    op.drop_constraint("fk_like_article_article_id_article", "like_article", type_="foreignkey")
    op.create_foreign_key(
        "fk_like_article_article_id_article",
        "like_article",
        "article",
        ["article_id"],
        ["id"],
    )

    op.drop_constraint("fk_article_tag_tag_id_tag", "article_tag", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_tag_tag_id_tag",
        "article_tag",
        "tag",
        ["tag_id"],
        ["id"],
    )
    op.drop_constraint("fk_article_tag_article_id_article", "article_tag", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_tag_article_id_article",
        "article_tag",
        "article",
        ["article_id"],
        ["id"],
    )

    op.drop_constraint("fk_comment_user_id_user", "comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_comment_user_id_user",
        "comment",
        "user",
        ["user_id"],
        ["id"],
    )
    op.drop_constraint("fk_comment_article_id_article", "comment", type_="foreignkey")
    op.create_foreign_key(
        "fk_comment_article_id_article",
        "comment",
        "article",
        ["article_id"],
        ["id"],
    )

    op.drop_constraint("fk_article_user_id_user", "article", type_="foreignkey")
    op.create_foreign_key(
        "fk_article_user_id_user",
        "article",
        "user",
        ["user_id"],
        ["id"],
    )

    op.drop_index("ix_article_created_at", table_name="article")
    op.drop_index("ix_like_comment_user_id", table_name="like_comment")
    op.drop_index("ix_like_article_user_id", table_name="like_article")
    op.drop_index("ix_article_tag_tag_id", table_name="article_tag")
    op.drop_index("ix_comment_user_id", table_name="comment")
    op.drop_index("ix_comment_article_id", table_name="comment")
    op.drop_index("ix_article_user_id", table_name="article")

    for table_name in ("article", "user"):
        columns = ("updated_at", "created_at") if table_name == "article" else ("created_at",)
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=None,  # pyright: ignore[reportArgumentType]
            )
    op.alter_column(
        "user",
        "status",
        existing_type=ACCOUNT_STATUS_ENUM,
        existing_nullable=False,
        server_default=None,  # pyright: ignore[reportArgumentType]
    )
