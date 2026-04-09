from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings

Base = declarative_base()


def _prepare_sqlite_directory(url: str) -> None:
    if not url.startswith("sqlite:///"):
        return
    db_path = url.removeprefix("sqlite:///")
    if db_path == ":memory:":
        return
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)


settings = get_settings()
_prepare_sqlite_directory(settings.database_url)

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {},
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def init_db() -> None:
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _run_sqlite_migrations()


def _run_sqlite_migrations() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    columns = {
        "starred": "ALTER TABLE recommendations ADD COLUMN starred BOOLEAN DEFAULT 0",
        "publication_date": "ALTER TABLE papers ADD COLUMN publication_date VARCHAR(32)",
        "venue_name": "ALTER TABLE papers ADD COLUMN venue_name VARCHAR(255)",
        "venue_type": "ALTER TABLE papers ADD COLUMN venue_type VARCHAR(64)",
        "publisher": "ALTER TABLE papers ADD COLUMN publisher VARCHAR(255)",
        "presentation_type": "ALTER TABLE papers ADD COLUMN presentation_type VARCHAR(64)",
        "ccf_rank": "ALTER TABLE papers ADD COLUMN ccf_rank VARCHAR(8)",
        "ccf_category": "ALTER TABLE papers ADD COLUMN ccf_category VARCHAR(128)",
        "venue_metadata_source": "ALTER TABLE papers ADD COLUMN venue_metadata_source VARCHAR(64)",
        "citation_sum_verified": "ALTER TABLE papers ADD COLUMN citation_sum_verified INTEGER",
        "verified_author_count": "ALTER TABLE papers ADD COLUMN verified_author_count INTEGER",
        "total_author_count": "ALTER TABLE papers ADD COLUMN total_author_count INTEGER",
        "citation_match_quality": "ALTER TABLE papers ADD COLUMN citation_match_quality VARCHAR(32)",
        "metadata_updated_at": "ALTER TABLE papers ADD COLUMN metadata_updated_at DATETIME",
    }
    inspector = inspect(engine)
    existing = {column["name"] for column in inspector.get_columns("papers")}
    with engine.begin() as connection:
        for column_name, statement in columns.items():
            target_table = "recommendations" if column_name == "starred" else "papers"
            table_columns = {column["name"] for column in inspector.get_columns(target_table)}
            if column_name not in table_columns:
                connection.execute(text(statement))
        connection.execute(
            text("UPDATE recommendations SET starred = 1, status = 'new' WHERE status = 'saved'")
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
