"""Phase 4 课程目录、校园成员认证与隐私加固

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-29

"""

from __future__ import annotations

import re
import secrets
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from email_validator import EmailNotValidError, validate_email

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("CURRENT_TIMESTAMP")
STUDENT_ID_PATTERN = re.compile(r"^\d{6,15}$")
CAMPUS_EMAIL_SUFFIX = "@mail.nwpu.edu.cn"
CARD_ROUNDTRIP_REAL_NAME = "__AOXIANG_CAMPUS_CARD_MIGRATION__"
CARD_ROUNDTRIP_EMAIL = re.compile(r"^axc-([0-9a-f]+)-[0-9a-f]{24}@mail\.nwpu\.edu\.cn$")


def _normalize_text(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", value or "").strip().casefold()
    return re.sub(r"[\s\-_·•:：,，.。()（）\[\]【】]+", "", text)


def _normalize_isbn(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    isbn = re.sub(r"[^0-9Xx]", "", unicodedata.normalize("NFKC", value))
    if len(isbn) == 10:
        total = sum(
            (10 - index) * (10 if char.upper() == "X" else int(char))
            for index, char in enumerate(isbn)
        )
        return isbn.upper() if total % 11 == 0 else None
    if len(isbn) == 13 and isbn.isdigit():
        total = sum(
            int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(isbn[:12])
        )
        return isbn if (10 - total % 10) % 10 == int(isbn[-1]) else None
    return None


def _normalize_legacy_lesson_code(value: str | None) -> str:
    return unicodedata.normalize("NFKC", value or "").strip().upper()


def _legacy_course_rank(row: dict[str, object]) -> tuple[int, int, int]:
    term = str(row.get("term") or "")
    match = re.fullmatch(r"(\d{4})-(\d{4})-([123])", term)
    if match and int(match.group(2)) == int(match.group(1)) + 1:
        return int(match.group(1)), int(match.group(3)), int(row["id"])
    return -1, -1, int(row["id"])


def _normalize_legacy_email(value: str | None, *, row_id: int, table: str) -> str:
    raw = (value or "").strip()
    try:
        normalized = validate_email(raw, check_deliverability=False).normalized.casefold()
    except EmailNotValidError as exc:
        raise RuntimeError(f"{table} 旧记录 {row_id} 的校园邮箱格式无效") from exc
    if not normalized.endswith(CAMPUS_EMAIL_SUFFIX):
        raise RuntimeError(f"{table} 旧记录 {row_id} 不是受支持的校园邮箱")
    if len(normalized) > 255:
        raise RuntimeError(f"{table} 旧记录 {row_id} 的校园邮箱长度超限")
    return normalized


def _preflight_and_normalize_legacy_identities() -> None:
    """在任何 DDL 前按运行时规则规范旧身份，并阻断非法值与规范化碰撞。"""
    bind = op.get_bind()
    users = list(
        bind.execute(sa.text("SELECT id, student_id, email FROM users ORDER BY id")).mappings()
    )
    normalized_student_ids: dict[str, int] = {}
    normalized_emails: dict[str, int] = {}
    normalized_users: list[tuple[int, str, str]] = []
    for row in users:
        row_id = int(row["id"])
        student_id = str(row["student_id"] or "").strip()
        if not STUDENT_ID_PATTERN.fullmatch(student_id):
            raise RuntimeError(f"users 旧记录 {row_id} 的学号格式无效")
        previous_student = normalized_student_ids.setdefault(student_id, row_id)
        if previous_student != row_id:
            raise RuntimeError(f"users 旧记录 {previous_student} 与 {row_id} 的学号规范化后冲突")

        campus_email = _normalize_legacy_email(row["email"], row_id=row_id, table="users")
        previous_email = normalized_emails.setdefault(campus_email, row_id)
        if previous_email != row_id:
            raise RuntimeError(f"users 旧记录 {previous_email} 与 {row_id} 的校园邮箱规范化后冲突")
        normalized_users.append((row_id, student_id, campus_email))

    auth_codes = list(
        bind.execute(sa.text("SELECT id, email FROM auth_codes ORDER BY id")).mappings()
    )
    normalized_codes = [
        (
            int(row["id"]),
            _normalize_legacy_email(row["email"], row_id=int(row["id"]), table="auth_codes"),
        )
        for row in auth_codes
    ]

    for row_id, student_id, campus_email in normalized_users:
        bind.execute(
            sa.text("UPDATE users SET student_id=:student_id, email=:email WHERE id=:row_id"),
            {"student_id": student_id, "email": campus_email, "row_id": row_id},
        )
    for row_id, campus_email in normalized_codes:
        bind.execute(
            sa.text("UPDATE auth_codes SET email=:email WHERE id=:row_id"),
            {"email": campus_email, "row_id": row_id},
        )


def _upgrade_users() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_email")
        batch.drop_constraint("uq_users_email", type_="unique")
        batch.drop_constraint("uq_users_student_id", type_="unique")
        batch.alter_column(
            "email",
            new_column_name="campus_email",
            existing_type=sa.String(255),
            nullable=True,
        )
        batch.alter_column("student_id", existing_type=sa.String(32), type_=sa.String(15))
        batch.add_column(sa.Column("nickname", sa.String(64), nullable=True))
        batch.add_column(sa.Column("verification_method", sa.String(32), nullable=True))
    with op.batch_alter_table("users") as batch:
        batch.create_index("ix_users_campus_email", ["campus_email"], unique=True)

    bind = op.get_bind()
    users = list(
        bind.execute(
            sa.text("SELECT id, campus_email, real_name FROM users ORDER BY id")
        ).mappings()
    )
    for user in users:
        user_id = int(user["id"])
        campus_email = str(user["campus_email"] or "").casefold()
        is_card_roundtrip = user["real_name"] == CARD_ROUNDTRIP_REAL_NAME
        marker = CARD_ROUNDTRIP_EMAIL.fullmatch(campus_email)
        clear_marker_email = bool(
            is_card_roundtrip and marker and int(marker.group(1), 16) == user_id
        )
        bind.execute(
            sa.text(
                "UPDATE users SET nickname=:nickname, verification_method=:method, "
                "campus_email=:campus_email WHERE id=:user_id"
            ),
            {
                "nickname": f"用户{secrets.randbelow(100_000_000):08d}",
                "method": "campus_card" if is_card_roundtrip else "email",
                "campus_email": None if clear_marker_email else user["campus_email"],
                "user_id": user_id,
            },
        )
    with op.batch_alter_table("users") as batch:
        batch.alter_column("nickname", existing_type=sa.String(64), nullable=False)
        batch.alter_column("verification_method", existing_type=sa.String(32), nullable=False)
        batch.drop_column("real_name")


def _upgrade_auth_codes() -> None:
    with op.batch_alter_table("auth_codes") as batch:
        batch.drop_index("ix_auth_codes_email")
        batch.alter_column(
            "email",
            new_column_name="campus_email",
            existing_type=sa.String(255),
            nullable=False,
        )
    with op.batch_alter_table("auth_codes") as batch:
        batch.create_index("ix_auth_codes_campus_email", ["campus_email"], unique=False)


def _upgrade_listings() -> None:
    bind = op.get_bind()
    unsupported_delivery = list(
        bind.execute(
            sa.text(
                "SELECT id, delivery FROM listings "
                "WHERE delivery NOT IN ('自取', '买家自取', '卖家送达')"
            )
        ).mappings()
    )
    if unsupported_delivery:
        ids = ", ".join(str(row["id"]) for row in unsupported_delivery[:20])
        raise RuntimeError(f"出售信息 {ids} 使用已取消的交付方式，请先人工改为线下面交方式")
    with op.batch_alter_table("listings") as batch:
        batch.alter_column(
            "pickup_location",
            new_column_name="handoff_location",
            existing_type=sa.String(255),
            nullable=False,
        )
    op.execute(
        sa.text(
            "UPDATE listings SET delivery = CASE "
            "WHEN delivery IN ('自取', '买家自取') THEN '买家自取' "
            "ELSE '卖家送达' END"
        )
    )
    op.create_index("ix_listings_price_fen", "listings", ["price_fen"])
    image_rows = list(
        bind.execute(
            sa.text("SELECT id, listing_id FROM listing_images ORDER BY listing_id, sort, id")
        ).mappings()
    )
    next_sort: dict[int, int] = {}
    for row in image_rows:
        value = next_sort.get(row["listing_id"], 0)
        bind.execute(
            sa.text("UPDATE listing_images SET sort=:sort WHERE id=:id"),
            {"sort": value, "id": row["id"]},
        )
        next_sort[row["listing_id"]] = value + 1
    with op.batch_alter_table("listing_images") as batch:
        batch.create_unique_constraint("uq_listing_images_listing_sort", ["listing_id", "sort"])


def _upgrade_course_catalog() -> None:
    bind = op.get_bind()
    course_rows = [
        dict(row)
        for row in bind.execute(
            sa.text(
                "SELECT id, course_code, name, college_id, term, credit, source, "
                "created_at, updated_at FROM courses ORDER BY id"
            )
        ).mappings()
    ]
    course_textbook_rows = [
        dict(row)
        for row in bind.execute(
            sa.text(
                "SELECT course_id, textbook_id FROM course_textbooks "
                "ORDER BY course_id, textbook_id"
            )
        ).mappings()
    ]
    grouped_courses: dict[str, list[dict[str, object]]] = {}
    for row in course_rows:
        lesson_code = _normalize_legacy_lesson_code(str(row["course_code"]))
        parent_code = re.sub(r"\.\d+$", "", lesson_code)
        if not lesson_code or not parent_code:
            raise RuntimeError(f"课程 {row['id']} 的课程号规范化后为空")
        row["lesson_code"] = lesson_code
        row["parent_code"] = parent_code
        grouped_courses.setdefault(parent_code, []).append(row)

    canonical_by_old_id: dict[int, int] = {}
    for parent_code, rows in grouped_courses.items():
        canonical = max(rows, key=_legacy_course_rank)
        canonical_id = int(canonical["id"])
        for row in rows:
            old_id = int(row["id"])
            canonical_by_old_id[old_id] = canonical_id
            if old_id == canonical_id:
                continue
            bind.execute(
                sa.text("UPDATE listings SET course_id=:canonical_id WHERE course_id=:old_id"),
                {"canonical_id": canonical_id, "old_id": old_id},
            )
            bind.execute(
                sa.text("DELETE FROM course_textbooks WHERE course_id=:old_id"),
                {"old_id": old_id},
            )
            bind.execute(sa.text("DELETE FROM courses WHERE id=:old_id"), {"old_id": old_id})
        bind.execute(
            sa.text("UPDATE courses SET course_code=:course_code WHERE id=:course_id"),
            {"course_code": parent_code, "course_id": canonical_id},
        )

    with op.batch_alter_table("courses") as batch:
        batch.drop_constraint("uq_courses_course_code", type_="unique")
        batch.add_column(sa.Column("normalized_name", sa.String(128), nullable=True))
        batch.create_index("ix_courses_normalized_name", ["normalized_name"], unique=False)
    for row in bind.execute(sa.text("SELECT id, name FROM courses")).mappings():
        bind.execute(
            sa.text("UPDATE courses SET normalized_name=:normalized_name WHERE id=:id"),
            {"id": row["id"], "normalized_name": _normalize_text(row["name"])},
        )
    with op.batch_alter_table("courses") as batch:
        batch.alter_column("normalized_name", existing_type=sa.String(128), nullable=False)

    with op.batch_alter_table("textbooks") as batch:
        batch.drop_index("ix_textbooks_isbn")
        batch.add_column(sa.Column("normalized_title", sa.String(255), nullable=True))
        batch.create_index("ix_textbooks_normalized_title", ["normalized_title"], unique=False)
    textbook_rows = list(bind.execute(sa.text("SELECT id, title, isbn FROM textbooks")).mappings())
    seen_isbns: dict[str, int] = {}
    normalized_textbook_isbns: dict[int, str | None] = {}
    for row in textbook_rows:
        raw_isbn = row["isbn"]
        isbn = _normalize_isbn(raw_isbn)
        if raw_isbn and str(raw_isbn).strip() and isbn is None:
            raise RuntimeError(f"教材 {row['id']} 的既有 ISBN 无效，请先人工修订")
        if isbn and isbn in seen_isbns:
            raise RuntimeError(f"教材 {seen_isbns[isbn]} 与 {row['id']} 的规范化 ISBN 重复：{isbn}")
        if isbn:
            seen_isbns[isbn] = row["id"]
        normalized_textbook_isbns[row["id"]] = isbn
    for row in textbook_rows:
        isbn = normalized_textbook_isbns[row["id"]]
        bind.execute(
            sa.text(
                "UPDATE textbooks SET normalized_title=:normalized_title, isbn=:isbn WHERE id=:id"
            ),
            {
                "id": row["id"],
                "normalized_title": _normalize_text(row["title"]),
                "isbn": isbn,
            },
        )
    with op.batch_alter_table("textbooks") as batch:
        batch.alter_column("normalized_title", existing_type=sa.String(255), nullable=False)
        batch.alter_column("isbn", existing_type=sa.String(32), type_=sa.String(13), nullable=True)
        batch.create_index("ix_textbooks_isbn", ["isbn"], unique=True)

    op.execute(
        "DELETE FROM textbook_aliases WHERE id NOT IN "
        "(SELECT MIN(id) FROM textbook_aliases GROUP BY textbook_id, alias)"
    )
    op.execute(
        "UPDATE textbook_aliases SET source='legacy' WHERE source IS NULL OR TRIM(source)=''"
    )
    with op.batch_alter_table("textbook_aliases") as batch:
        batch.alter_column("source", existing_type=sa.Text(), nullable=False)
        batch.create_unique_constraint(
            "uq_textbook_aliases_textbook_alias", ["textbook_id", "alias"]
        )

    op.create_table(
        "catalog_import_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.String(36), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.String(32), nullable=False),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("terms", sa.JSON(), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_catalog_import_runs"),
    )
    op.create_index(
        "ix_catalog_import_runs_batch_id", "catalog_import_runs", ["batch_id"], unique=True
    )
    op.create_index("ix_catalog_import_runs_source", "catalog_import_runs", ["source"])
    op.create_index(
        "ix_catalog_import_runs_input_sha256",
        "catalog_import_runs",
        ["input_sha256"],
        unique=True,
    )

    op.create_table(
        "teaching_units",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("source_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("normalized_name", sa.String(128), nullable=False),
        sa.Column("college_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["college_id"],
            ["colleges.id"],
            name="fk_teaching_units_college_id_colleges",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_teaching_units"),
        sa.UniqueConstraint("source", "source_code", name="uq_teaching_units_source_source_code"),
    )
    op.create_index("ix_teaching_units_normalized_name", "teaching_units", ["normalized_name"])
    op.create_index("ix_teaching_units_college_id", "teaching_units", ["college_id"])

    op.create_table(
        "course_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(128), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name="fk_course_aliases_course_id_courses",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_course_aliases"),
        sa.UniqueConstraint("course_id", "alias", name="uq_course_aliases_course_alias"),
    )
    op.create_index("ix_course_aliases_course_id", "course_aliases", ["course_id"])
    op.create_index("ix_course_aliases_alias", "course_aliases", ["alias"])

    op.create_table(
        "course_offerings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("teaching_unit_id", sa.Integer(), nullable=True),
        sa.Column("import_run_id", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("lesson_code", sa.String(64), nullable=False),
        sa.Column("term", sa.String(32), nullable=False),
        sa.Column("credit", sa.Float(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name="fk_course_offerings_course_id_courses",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["teaching_unit_id"],
            ["teaching_units.id"],
            name="fk_course_offerings_teaching_unit_id_teaching_units",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["import_run_id"],
            ["catalog_import_runs.id"],
            name="fk_course_offerings_import_run_id_catalog_import_runs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_course_offerings"),
        sa.UniqueConstraint(
            "source", "term", "external_id", name="uq_course_offerings_source_term_external_id"
        ),
    )
    op.create_index("ix_course_offerings_course_id", "course_offerings", ["course_id"])
    op.create_index("ix_course_offerings_active", "course_offerings", ["active"])
    op.create_index("ix_course_offerings_course_term", "course_offerings", ["course_id", "term"])

    op.create_table(
        "offering_textbooks",
        sa.Column("offering_id", sa.Integer(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["offering_id"],
            ["course_offerings.id"],
            name="fk_offering_textbooks_offering_id_course_offerings",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["textbook_id"],
            ["textbooks.id"],
            name="fk_offering_textbooks_textbook_id_textbooks",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("offering_id", "textbook_id", name="pk_offering_textbooks"),
    )

    used_college_ids = {
        int(row["college_id"]) for row in course_rows if row["college_id"] is not None
    }
    college_names = {
        int(row["id"]): str(row["name"])
        for row in bind.execute(sa.text("SELECT id, name FROM colleges")).mappings()
        if int(row["id"]) in used_college_ids
    }
    teaching_unit_by_college: dict[int, int] = {}
    for college_id in sorted(used_college_ids):
        college_name = college_names.get(college_id)
        if college_name is None:
            raise RuntimeError(f"旧课程引用的学院 {college_id} 不存在")
        source_code = f"college:{college_id}"
        bind.execute(
            sa.text(
                "INSERT INTO teaching_units "
                "(source, source_code, name, normalized_name, college_id) "
                "VALUES ('legacy', :source_code, :name, :normalized_name, :college_id)"
            ),
            {
                "source_code": source_code,
                "name": college_name,
                "normalized_name": _normalize_text(college_name),
                "college_id": college_id,
            },
        )
        teaching_unit_by_college[college_id] = int(
            bind.execute(
                sa.text(
                    "SELECT id FROM teaching_units "
                    "WHERE source='legacy' AND source_code=:source_code"
                ),
                {"source_code": source_code},
            ).scalar_one()
        )

    offering_by_old_course: dict[int, int] = {}
    for row in course_rows:
        old_id = int(row["id"])
        college_id = int(row["college_id"]) if row["college_id"] is not None else None
        term = str(row["term"] or "").strip() or "legacy"
        external_id = f"legacy:{old_id}"
        bind.execute(
            sa.text(
                "INSERT INTO course_offerings "
                "(course_id, teaching_unit_id, import_run_id, source, external_id, "
                "lesson_code, term, credit, active, created_at, updated_at) "
                "VALUES (:course_id, :teaching_unit_id, NULL, 'legacy', :external_id, "
                ":lesson_code, :term, :credit, :active, :created_at, :updated_at)"
            ),
            {
                "course_id": canonical_by_old_id[old_id],
                "teaching_unit_id": (
                    teaching_unit_by_college[college_id] if college_id is not None else None
                ),
                "external_id": external_id,
                "lesson_code": row["lesson_code"],
                "term": term,
                "credit": row["credit"],
                "active": True,
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            },
        )
        offering_by_old_course[old_id] = int(
            bind.execute(
                sa.text(
                    "SELECT id FROM course_offerings "
                    "WHERE source='legacy' AND term=:term AND external_id=:external_id"
                ),
                {"term": term, "external_id": external_id},
            ).scalar_one()
        )

    for row in course_textbook_rows:
        bind.execute(
            sa.text(
                "INSERT INTO offering_textbooks (offering_id, textbook_id, source) "
                "VALUES (:offering_id, :textbook_id, 'legacy')"
            ),
            {
                "offering_id": offering_by_old_course[int(row["course_id"])],
                "textbook_id": row["textbook_id"],
            },
        )
    op.drop_table("course_textbooks")
    with op.batch_alter_table("courses") as batch:
        batch.drop_column("source")
        batch.drop_column("credit")
        batch.drop_column("term")
        batch.drop_column("college_id")

    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_courses_normalized_name_trgm ON courses "
            "USING gin (normalized_name gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX ix_textbooks_normalized_title_trgm ON textbooks "
            "USING gin (normalized_title gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX ix_course_aliases_alias_trgm ON course_aliases "
            "USING gin (alias gin_trgm_ops)"
        )


def _upgrade_verifications() -> None:
    op.create_table(
        "verification_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=True),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_verification_requests_user_id_users"
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["users.id"], name="fk_verification_requests_reviewer_id_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verification_requests"),
    )
    op.create_index("ix_verification_requests_user_id", "verification_requests", ["user_id"])
    op.create_index("ix_verification_requests_status", "verification_requests", ["status"])
    op.create_index(
        "ix_verification_requests_reviewer_id", "verification_requests", ["reviewer_id"]
    )
    op.create_index("ix_verification_requests_expires_at", "verification_requests", ["expires_at"])

    op.create_table(
        "verification_materials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["verification_requests.id"],
            name="fk_verification_materials_request_id_verification_requests",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verification_materials"),
        sa.UniqueConstraint("storage_key", name="uq_verification_materials_storage_key"),
    )
    op.create_index(
        "ix_verification_materials_request_id", "verification_materials", ["request_id"]
    )


def _upgrade_timestamps() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in (
        "colleges",
        "users",
        "courses",
        "textbooks",
        "textbook_aliases",
        "listings",
        "listing_images",
        "messages",
        "auth_codes",
    ):
        for column in ("created_at", "updated_at"):
            op.execute(
                f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                f"TYPE TIMESTAMP WITH TIME ZONE USING \"{column}\" AT TIME ZONE 'UTC'"
            )
    op.execute(
        "ALTER TABLE auth_codes ALTER COLUMN expires_at TYPE TIMESTAMP WITH TIME ZONE "
        "USING expires_at AT TIME ZONE 'UTC'"
    )


def upgrade() -> None:
    _preflight_and_normalize_legacy_identities()
    _upgrade_users()
    _upgrade_auth_codes()
    _upgrade_listings()
    _upgrade_course_catalog()
    _upgrade_verifications()
    op.create_index(
        "ix_messages_listing_pair_created",
        "messages",
        ["listing_id", "from_user_id", "to_user_id", "created_at"],
    )
    op.create_index("ix_messages_listing_id", "messages", ["listing_id"])
    _upgrade_timestamps()


def _downgrade_course_catalog() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for name in (
            "ix_course_aliases_alias_trgm",
            "ix_textbooks_normalized_title_trgm",
            "ix_courses_normalized_name_trgm",
        ):
            op.execute(f"DROP INDEX IF EXISTS {name}")

    with op.batch_alter_table("courses") as batch:
        batch.add_column(sa.Column("college_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("term", sa.String(32), nullable=True))
        batch.add_column(sa.Column("credit", sa.Float(), nullable=True))
        batch.add_column(sa.Column("source", sa.String(64), nullable=True))
        batch.create_foreign_key(
            "fk_courses_college_id_colleges", "colleges", ["college_id"], ["id"]
        )
    op.execute(
        "UPDATE courses SET "
        "term=(SELECT term FROM course_offerings WHERE course_id=courses.id "
        "ORDER BY term DESC LIMIT 1), "
        "credit=(SELECT credit FROM course_offerings WHERE course_id=courses.id "
        "ORDER BY term DESC LIMIT 1), "
        "source=(SELECT source FROM course_offerings WHERE course_id=courses.id "
        "ORDER BY term DESC LIMIT 1)"
    )
    op.create_table(
        "course_textbooks",
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name="fk_course_textbooks_course_id_courses",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["textbook_id"],
            ["textbooks.id"],
            name="fk_course_textbooks_textbook_id_textbooks",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("course_id", "textbook_id", name="pk_course_textbooks"),
    )
    op.execute(
        "INSERT INTO course_textbooks (course_id, textbook_id) "
        "SELECT DISTINCT o.course_id, ot.textbook_id FROM offering_textbooks ot "
        "JOIN course_offerings o ON o.id=ot.offering_id"
    )
    for table in (
        "offering_textbooks",
        "course_offerings",
        "course_aliases",
        "teaching_units",
        "catalog_import_runs",
    ):
        op.drop_table(table)
    with op.batch_alter_table("textbook_aliases") as batch:
        batch.drop_constraint("uq_textbook_aliases_textbook_alias", type_="unique")
        batch.alter_column("source", existing_type=sa.Text(), nullable=True)
    with op.batch_alter_table("textbooks") as batch:
        batch.drop_index("ix_textbooks_isbn")
        batch.drop_index("ix_textbooks_normalized_title")
        batch.alter_column("isbn", existing_type=sa.String(13), type_=sa.String(32), nullable=True)
        batch.drop_column("normalized_title")
        batch.create_index("ix_textbooks_isbn", ["isbn"], unique=False)
    with op.batch_alter_table("courses") as batch:
        batch.drop_index("ix_courses_normalized_name")
        batch.drop_column("normalized_name")
        batch.create_unique_constraint("uq_courses_course_code", ["course_code"])


def _downgrade_timestamps() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in (
        "colleges",
        "users",
        "courses",
        "textbooks",
        "textbook_aliases",
        "listings",
        "listing_images",
        "messages",
        "auth_codes",
    ):
        for column in ("created_at", "updated_at"):
            op.execute(
                f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                f"TYPE TIMESTAMP WITHOUT TIME ZONE USING \"{column}\" AT TIME ZONE 'UTC'"
            )
    op.execute(
        "ALTER TABLE auth_codes ALTER COLUMN expires_at TYPE TIMESTAMP WITHOUT TIME ZONE "
        "USING expires_at AT TIME ZONE 'UTC'"
    )


def downgrade() -> None:
    _downgrade_timestamps()
    op.drop_index("ix_messages_listing_id", table_name="messages")
    op.drop_index("ix_messages_listing_pair_created", table_name="messages")
    op.drop_table("verification_materials")
    op.drop_table("verification_requests")
    _downgrade_course_catalog()

    with op.batch_alter_table("listing_images") as batch:
        batch.drop_constraint("uq_listing_images_listing_sort", type_="unique")

    op.execute("UPDATE listings SET delivery='自取'")
    op.drop_index("ix_listings_price_fen", table_name="listings")
    with op.batch_alter_table("listings") as batch:
        batch.alter_column(
            "handoff_location",
            new_column_name="pickup_location",
            existing_type=sa.String(255),
            nullable=False,
        )

    with op.batch_alter_table("auth_codes") as batch:
        batch.drop_index("ix_auth_codes_campus_email")
        batch.alter_column(
            "campus_email",
            new_column_name="email",
            existing_type=sa.String(255),
            nullable=False,
        )
    with op.batch_alter_table("auth_codes") as batch:
        batch.create_index("ix_auth_codes_email", ["email"], unique=False)

    bind = op.get_bind()
    missing_email_users = list(
        bind.execute(
            sa.text(
                "SELECT id, verification_method FROM users WHERE campus_email IS NULL ORDER BY id"
            )
        ).mappings()
    )
    for user in missing_email_users:
        if user["verification_method"] != "campus_card":
            raise RuntimeError("只有一卡通认证账号可以在降级时缺少校园邮箱")
        marker_email = f"axc-{int(user['id']):x}-{secrets.token_hex(12)}{CAMPUS_EMAIL_SUFFIX}"
        bind.execute(
            sa.text("UPDATE users SET campus_email=:email WHERE id=:user_id"),
            {"email": marker_email, "user_id": user["id"]},
        )
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("real_name", sa.String(64), nullable=True))
    op.execute(
        sa.text(
            "UPDATE users SET real_name = CASE "
            "WHEN verification_method='campus_card' THEN :card_marker ELSE '用户' END"
        ).bindparams(card_marker=CARD_ROUNDTRIP_REAL_NAME)
    )
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_campus_email")
        batch.alter_column(
            "campus_email",
            new_column_name="email",
            existing_type=sa.String(255),
            nullable=False,
        )
        batch.alter_column("student_id", existing_type=sa.String(15), type_=sa.String(32))
        batch.alter_column("real_name", existing_type=sa.String(64), nullable=False)
        batch.drop_column("verification_method")
        batch.drop_column("nickname")
    with op.batch_alter_table("users") as batch:
        batch.create_unique_constraint("uq_users_email", ["email"])
        batch.create_unique_constraint("uq_users_student_id", ["student_id"])
        batch.create_index("ix_users_email", ["email"], unique=True)
