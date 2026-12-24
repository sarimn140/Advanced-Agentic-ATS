from sqlalchemy import inspect, text

from .database import Base, engine
from . import models  # noqa: F401


JOB_MIGRATIONS = {
    "min_experience_years": "FLOAT",
    "max_experience_years": "FLOAT",
    "education_requirements": "TEXT NOT NULL DEFAULT '[]'",
    "responsibilities": "TEXT NOT NULL DEFAULT '[]'",
    "extraction_metadata": "TEXT NOT NULL DEFAULT '{}'",
}


def migrate_jobs_table():
    inspector = inspect(engine)

    if "jobs" not in inspector.get_table_names():
        return

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("jobs")
    }

    with engine.begin() as connection:
        for column_name, column_definition in JOB_MIGRATIONS.items():
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f"ALTER TABLE jobs "
                        f"ADD COLUMN {column_name} {column_definition}"
                    )
                )


def init_db():
    Base.metadata.create_all(bind=engine)
    migrate_jobs_table()
    print("Database tables created and migrations checked.")


if __name__ == "__main__":
    init_db()