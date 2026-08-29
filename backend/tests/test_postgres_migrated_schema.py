"""直接检查 Alembic 生成的 PostgreSQL schema，避免 ORM fixture 重建掩盖迁移缺口。"""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.skipif(
    os.environ.get("CHECK_MIGRATED_POSTGRES_SCHEMA") != "1",
    reason="仅在 CI 的 Alembic PostgreSQL schema 检查步骤运行",
)
async def test_migrated_schema_has_trigram_indexes_and_query_plans():
    database_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            assert connection.dialect.name == "postgresql"
            extension = await connection.scalar(
                text("SELECT extname FROM pg_extension WHERE extname = 'pg_trgm'")
            )
            assert extension == "pg_trgm"

            result = await connection.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE schemaname = current_schema() AND indexname IN ("
                    "'ix_courses_normalized_name_trgm', "
                    "'ix_textbooks_normalized_title_trgm', "
                    "'ix_course_aliases_alias_trgm', "
                    "'ix_textbook_aliases_alias_trgm')"
                )
            )
            definitions = dict(result.all())
            assert set(definitions) == {
                "ix_courses_normalized_name_trgm",
                "ix_textbooks_normalized_title_trgm",
                "ix_course_aliases_alias_trgm",
                "ix_textbook_aliases_alias_trgm",
            }
            for definition in definitions.values():
                lowered = definition.lower()
                assert "using gin" in lowered
                assert "gin_trgm_ops" in lowered

            await connection.execute(text("SET LOCAL enable_seqscan = off"))
            course_plan = "\n".join(
                await connection.scalars(
                    text(
                        "EXPLAIN (COSTS OFF) SELECT id FROM courses "
                        "WHERE normalized_name ILIKE '%高等数学%'"
                    )
                )
            )
            textbook_plan = "\n".join(
                await connection.scalars(
                    text(
                        "EXPLAIN (COSTS OFF) SELECT id FROM textbooks "
                        "WHERE normalized_title ILIKE '%高等数学%'"
                    )
                )
            )
            assert "ix_courses_normalized_name_trgm" in course_plan
            assert "ix_textbooks_normalized_title_trgm" in textbook_plan

            revision_count = await connection.scalar(text("SELECT count(*) FROM alembic_version"))
            assert revision_count == 1
    finally:
        await engine.dispose()
