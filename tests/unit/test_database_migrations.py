from sqlalchemy import create_engine, inspect, text

from backend.app.database import init_db as init_db_module


def test_legacy_jobs_table_is_migrated_without_losing_rows(monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(init_db_module, "engine", engine)

    try:
        with engine.begin() as connection:
            connection.execute(text("""
                CREATE TABLE jobs (
                    id INTEGER PRIMARY KEY,
                    title VARCHAR(200) NOT NULL,
                    description TEXT NOT NULL,
                    required_skills TEXT NOT NULL,
                    preferred_skills TEXT NOT NULL,
                    status VARCHAR(30) NOT NULL,
                    created_by INTEGER,
                    created_at DATETIME NOT NULL
                )
            """))
            connection.execute(text("""
                INSERT INTO jobs (
                    id, title, description, required_skills,
                    preferred_skills, status, created_at
                ) VALUES (7, 'Python Engineer', 'Existing description',
                          '["python"]', '[]', 'draft',
                          '2026-01-01 00:00:00')
            """))

        init_db_module.init_db()

        inspector = inspect(engine)
        columns = {column["name"] for column in inspector.get_columns("jobs")}
        expected = set(init_db_module.JOB_MIGRATIONS)
        assert expected <= columns

        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT id, title, required_skills FROM jobs WHERE id=7")
            ).one()

        assert row == (7, "Python Engineer", '["python"]')
    finally:
        engine.dispose()
