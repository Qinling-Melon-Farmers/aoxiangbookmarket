"""init schema: 10 表 + 索引；PostgreSQL 额外建 pg_trgm 模糊搜索索引

Revision ID: 0001
Revises:
Create Date: 2026-08-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("CURRENT_TIMESTAMP")


def _pg_trgm_indexes() -> None:
    """模糊搜索 GIN 索引（仅 PostgreSQL）。

    CREATE EXTENSION 需要超级用户/_owner 权限，云数据库一般默认提供；
    若报权限错误请用管理员执行一次：CREATE EXTENSION IF NOT EXISTS pg_trgm;
    """
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE INDEX ix_textbooks_title_trgm ON textbooks USING gin (title gin_trgm_ops)")
    op.execute("CREATE INDEX ix_courses_name_trgm ON courses USING gin (name gin_trgm_ops)")
    op.execute(
        "CREATE INDEX ix_courses_course_code_trgm ON courses USING gin (course_code gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_textbook_aliases_alias_trgm "
        "ON textbook_aliases USING gin (alias gin_trgm_ops)"
    )


def _drop_pg_trgm_indexes() -> None:
    for name in (
        "ix_textbook_aliases_alias_trgm",
        "ix_courses_course_code_trgm",
        "ix_courses_name_trgm",
        "ix_textbooks_title_trgm",
    ):
        op.execute(f"DROP INDEX IF EXISTS {name}")


def upgrade() -> None:
    op.create_table(
        "colleges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("campus", sa.String(length=16), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_colleges")),
        sa.UniqueConstraint("code", name=op.f("uq_colleges_code")),
        sa.UniqueConstraint("name", name=op.f("uq_colleges_name")),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.String(length=32), nullable=False),
        sa.Column("real_name", sa.String(length=64), nullable=False),
        sa.Column("student_type", sa.String(length=16), nullable=False),
        sa.Column("grade", sa.Integer(), nullable=False),
        sa.Column("college_id", sa.Integer(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("contact", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("student_id", name=op.f("uq_users_student_id")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.ForeignKeyConstraint(
            ["college_id"], ["colleges.id"], name=op.f("fk_users_college_id_colleges")
        ),
    )
    op.create_index(op.f("ix_users_student_id"), "users", ["student_id"], unique=True)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("college_id", sa.Integer(), nullable=True),
        sa.Column("term", sa.String(length=32), nullable=True),
        sa.Column("credit", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courses")),
        sa.UniqueConstraint("course_code", name=op.f("uq_courses_course_code")),
        sa.ForeignKeyConstraint(
            ["college_id"], ["colleges.id"], name=op.f("fk_courses_college_id_colleges")
        ),
    )
    op.create_index(op.f("ix_courses_course_code"), "courses", ["course_code"], unique=True)
    op.create_index("ix_courses_name", "courses", ["name"], unique=False)

    op.create_table(
        "textbooks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("isbn", sa.String(length=32), nullable=True),
        sa.Column("author", sa.String(length=255), nullable=True),
        sa.Column("publisher", sa.String(length=128), nullable=True),
        sa.Column("edition", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_textbooks")),
    )
    op.create_index(op.f("ix_textbooks_title"), "textbooks", ["title"], unique=False)
    op.create_index(op.f("ix_textbooks_isbn"), "textbooks", ["isbn"], unique=False)

    op.create_table(
        "course_textbooks",
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_textbooks_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["textbook_id"],
            ["textbooks.id"],
            name=op.f("fk_course_textbooks_textbook_id_textbooks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("course_id", "textbook_id", name=op.f("pk_course_textbooks")),
    )

    op.create_table(
        "textbook_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(length=255), nullable=False),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_textbook_aliases")),
        sa.ForeignKeyConstraint(
            ["textbook_id"],
            ["textbooks.id"],
            name=op.f("fk_textbook_aliases_textbook_id_textbooks"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_textbook_aliases_textbook_id"), "textbook_aliases", ["textbook_id"], unique=False
    )
    op.create_index(op.f("ix_textbook_aliases_alias"), "textbook_aliases", ["alias"], unique=False)

    op.create_table(
        "listings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("seller_id", sa.Integer(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("college_id", sa.Integer(), nullable=True),
        sa.Column("price_fen", sa.Integer(), nullable=False),
        sa.Column("condition", sa.String(length=16), nullable=False),
        sa.Column("delivery", sa.String(length=16), nullable=False),
        sa.Column("pickup_location", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_listings")),
        sa.ForeignKeyConstraint(
            ["seller_id"], ["users.id"], name=op.f("fk_listings_seller_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["textbook_id"], ["textbooks.id"], name=op.f("fk_listings_textbook_id_textbooks")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_listings_course_id_courses")
        ),
        sa.ForeignKeyConstraint(
            ["college_id"], ["colleges.id"], name=op.f("fk_listings_college_id_colleges")
        ),
    )
    op.create_index(op.f("ix_listings_seller_id"), "listings", ["seller_id"], unique=False)
    op.create_index(op.f("ix_listings_status"), "listings", ["status"], unique=False)
    op.create_index("ix_listings_status_created", "listings", ["status", "created_at"])
    op.create_index("ix_listings_textbook_status", "listings", ["textbook_id", "status"])
    op.create_index("ix_listings_college_status", "listings", ["college_id", "status"])

    op.create_table(
        "listing_images",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("listing_id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(length=255), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_listing_images")),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["listings.id"],
            name=op.f("fk_listing_images_listing_id_listings"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_listing_images_listing_id"), "listing_images", ["listing_id"], unique=False
    )

    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("listing_id", sa.Integer(), nullable=False),
        sa.Column("from_user_id", sa.Integer(), nullable=False),
        sa.Column("to_user_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["listings.id"],
            name=op.f("fk_messages_listing_id_listings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["from_user_id"], ["users.id"], name=op.f("fk_messages_from_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["to_user_id"], ["users.id"], name=op.f("fk_messages_to_user_id_users")
        ),
    )
    op.create_index(
        "ix_messages_listing_pair", "messages", ["listing_id", "from_user_id", "to_user_id"]
    )

    op.create_table(
        "auth_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_codes")),
    )
    op.create_index(op.f("ix_auth_codes_email"), "auth_codes", ["email"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        _pg_trgm_indexes()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _drop_pg_trgm_indexes()
    for table in (
        "auth_codes",
        "messages",
        "listing_images",
        "listings",
        "textbook_aliases",
        "course_textbooks",
        "textbooks",
        "courses",
        "users",
        "colleges",
    ):
        op.drop_table(table)
