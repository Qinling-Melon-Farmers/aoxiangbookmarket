"""从 0001 真实旧表数据升级到 Phase 4 契约。"""

import sqlite3
from pathlib import Path

import pytest
from alembic.config import Config

from alembic import command
from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def legacy_database(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.db"
    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "0001")
    yield database_path, config
    get_settings.cache_clear()


def _insert_user(
    database_path: Path, *, student_id: str, email: str, real_name: str = "旧用户"
) -> None:
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO users (
                student_id, real_name, student_type, grade, college_id, email,
                password_hash, contact, role, status
            ) VALUES (?, ?, '本科', 2023, NULL, ?, 'hash', NULL, 'student', '正常')
            """,
            (student_id, real_name, email),
        )


def test_0002_normalizes_real_legacy_identity_rows(legacy_database):
    database_path, config = legacy_database
    _insert_user(
        database_path,
        student_id=" 2022300001 ",
        email=" Student@MAIL.NWPU.EDU.CN ",
    )
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO auth_codes (
                email, code_hash, purpose, expires_at, used, error_count, ip
            ) VALUES (?, 'hash', 'register', '2026-08-29 12:00:00', 0, 0, NULL)
            """,
            (" Student@MAIL.NWPU.EDU.CN ",),
        )

    command.upgrade(config, "head")

    with sqlite3.connect(database_path) as connection:
        user = connection.execute("SELECT student_id, campus_email FROM users").fetchone()
        auth_code = connection.execute("SELECT campus_email FROM auth_codes").fetchone()
    assert user == ("2022300001", "student@mail.nwpu.edu.cn")
    assert auth_code == ("student@mail.nwpu.edu.cn",)


@pytest.mark.parametrize(
    ("first_student_id", "first_email", "second_student_id", "second_email", "error"),
    [
        (
            " 2022300001",
            "first@mail.nwpu.edu.cn",
            "2022300001 ",
            "second@mail.nwpu.edu.cn",
            "学号规范化后冲突",
        ),
        (
            "2022300001",
            " Duplicate@MAIL.NWPU.EDU.CN",
            "2022300002",
            "duplicate@mail.nwpu.edu.cn ",
            "校园邮箱规范化后冲突",
        ),
    ],
)
def test_0002_blocks_normalized_identity_collisions(
    legacy_database,
    first_student_id,
    first_email,
    second_student_id,
    second_email,
    error,
):
    database_path, config = legacy_database
    _insert_user(database_path, student_id=first_student_id, email=first_email)
    _insert_user(database_path, student_id=second_student_id, email=second_email)

    with pytest.raises(RuntimeError, match=error):
        command.upgrade(config, "head")


@pytest.mark.parametrize(
    ("student_id", "email", "error"),
    [
        ("ABC123", "student@mail.nwpu.edu.cn", "学号格式无效"),
        ("2022300001", "not-an-email", "校园邮箱格式无效"),
        ("2022300001", "student@example.com", "不是受支持的校园邮箱"),
    ],
)
def test_0002_blocks_invalid_legacy_identities(legacy_database, student_id, email, error):
    database_path, config = legacy_database
    _insert_user(database_path, student_id=student_id, email=email)

    with pytest.raises(RuntimeError, match=error):
        command.upgrade(config, "head")


def test_0002_merges_parent_courses_without_losing_legacy_offerings(legacy_database):
    database_path, config = legacy_database
    _insert_user(
        database_path,
        student_id="2022300001",
        email="student@mail.nwpu.edu.cn",
    )
    with sqlite3.connect(database_path) as connection:
        college_id = connection.execute(
            "INSERT INTO colleges (code, name, campus) VALUES ('MATH', '数学学院', '友谊')"
        ).lastrowid
        first_course_id = connection.execute(
            """
            INSERT INTO courses (course_code, name, college_id, term, credit, source)
            VALUES ('u14m11003.01', '高等数学旧名', ?, '2024-2025-2', 5.0, 'legacy')
            """,
            (college_id,),
        ).lastrowid
        second_course_id = connection.execute(
            """
            INSERT INTO courses (course_code, name, college_id, term, credit, source)
            VALUES ('U14M11003.02', '高等数学标准名', ?, '2025-2026-1', 5.5, 'legacy')
            """,
            (college_id,),
        ).lastrowid
        first_textbook_id = connection.execute(
            "INSERT INTO textbooks (title, edition) VALUES ('高等数学上册', '第七版')"
        ).lastrowid
        second_textbook_id = connection.execute(
            "INSERT INTO textbooks (title, edition) VALUES ('高等数学上册', '第八版')"
        ).lastrowid
        connection.executemany(
            "INSERT INTO course_textbooks (course_id, textbook_id) VALUES (?, ?)",
            [
                (first_course_id, first_textbook_id),
                (second_course_id, second_textbook_id),
            ],
        )
        seller_id = connection.execute("SELECT id FROM users").fetchone()[0]
        connection.execute(
            """
            INSERT INTO listings (
                seller_id, textbook_id, course_id, college_id, price_fen, condition,
                delivery, pickup_location, description, status, views
            ) VALUES (?, ?, ?, ?, 1200, '九成新', '自取', '友谊校区', NULL, '在售', 0)
            """,
            (seller_id, first_textbook_id, first_course_id, college_id),
        )

    command.upgrade(config, "head")

    with sqlite3.connect(database_path) as connection:
        courses = connection.execute(
            "SELECT id, course_code, name FROM courses ORDER BY id"
        ).fetchall()
        offerings = connection.execute(
            """
            SELECT lesson_code, term, course_id, teaching_unit_id
            FROM course_offerings WHERE source='legacy' ORDER BY lesson_code
            """
        ).fetchall()
        unit = connection.execute(
            "SELECT source, source_code, name, college_id FROM teaching_units"
        ).fetchone()
        links = connection.execute(
            """
            SELECT o.lesson_code, t.edition
            FROM offering_textbooks ot
            JOIN course_offerings o ON o.id=ot.offering_id
            JOIN textbooks t ON t.id=ot.textbook_id
            ORDER BY o.lesson_code
            """
        ).fetchall()
        listing_course_id = connection.execute("SELECT course_id FROM listings").fetchone()[0]

    assert len(courses) == 1
    assert courses[0][1:] == ("U14M11003", "高等数学标准名")
    assert [row[:2] for row in offerings] == [
        ("U14M11003.01", "2024-2025-2"),
        ("U14M11003.02", "2025-2026-1"),
    ]
    assert {row[2] for row in offerings} == {courses[0][0]}
    assert all(row[3] is not None for row in offerings)
    assert unit == ("legacy", f"college:{college_id}", "数学学院", college_id)
    assert links == [("U14M11003.01", "第七版"), ("U14M11003.02", "第八版")]
    assert listing_course_id == courses[0][0]


def test_0002_downgrade_upgrade_preserves_card_account_and_supported_delivery(
    legacy_database,
):
    database_path, config = legacy_database
    command.upgrade(config, "head")
    with sqlite3.connect(database_path) as connection:
        user_id = connection.execute(
            """
            INSERT INTO users (
                student_id, nickname, student_type, grade, college_id, campus_email,
                password_hash, contact, verification_method, role, status
            ) VALUES (
                '2022300001', '测试用户', '本科', 2023, NULL, NULL,
                'hash', NULL, 'campus_card', 'student', '正常'
            )
            """
        ).lastrowid
        textbook_id = connection.execute(
            """
            INSERT INTO textbooks (title, normalized_title, isbn, author, publisher, edition)
            VALUES ('测试教材', '测试教材', NULL, NULL, NULL, NULL)
            """
        ).lastrowid
        connection.execute(
            """
            INSERT INTO listings (
                seller_id, textbook_id, course_id, college_id, price_fen, condition,
                delivery, handoff_location, description, status, views
            ) VALUES (?, ?, NULL, NULL, 1000, '九成新', '卖家送达', '校内', NULL, '在售', 0)
            """,
            (user_id, textbook_id),
        )

    command.downgrade(config, "0001")
    with sqlite3.connect(database_path) as connection:
        downgraded_email = connection.execute("SELECT email FROM users").fetchone()[0]
        downgraded_delivery = connection.execute("SELECT delivery FROM listings").fetchone()[0]
    assert downgraded_email.endswith("@mail.nwpu.edu.cn")
    assert downgraded_delivery == "自取"

    command.upgrade(config, "head")
    with sqlite3.connect(database_path) as connection:
        account = connection.execute(
            "SELECT campus_email, verification_method FROM users"
        ).fetchone()
        delivery = connection.execute("SELECT delivery FROM listings").fetchone()[0]
    assert account == (None, "campus_card")
    assert delivery == "买家自取"
