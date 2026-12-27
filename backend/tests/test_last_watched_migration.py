import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_migration_preserves_existing_podcasts():
    path = Path(__file__).resolve().parents[1] / "alembic/versions/f2a6b9c1d340_podcast_last_watched.py"
    spec = importlib.util.spec_from_file_location("last_watched_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE podcasts (id INTEGER PRIMARY KEY)"))
        connection.execute(text("INSERT INTO podcasts (id) VALUES (1)"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            assert connection.execute(text("SELECT id, last_watched FROM podcasts")).one() == (1, None)
            connection.execute(text("UPDATE podcasts SET last_watched = 20"))
            migration.downgrade()
            assert "last_watched" not in {column["name"] for column in inspect(connection).get_columns("podcasts")}
            assert connection.execute(text("SELECT id FROM podcasts")).scalar_one() == 1
