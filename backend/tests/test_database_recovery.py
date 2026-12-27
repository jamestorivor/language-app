from sqlalchemy import create_engine, text

from app.db.session import engine


def test_database_pool_checks_stale_connections_before_use(tmp_path):
    assert engine.pool._pre_ping is True
    local = create_engine(f"sqlite:///{tmp_path / 'pool.db'}", pool_pre_ping=engine.pool._pre_ping)
    try:
        with local.connect() as connection:
            assert connection.scalar(text("select 1")) == 1
            stale = connection.connection.driver_connection
        # Simulate a pooled connection that was dropped while idle.
        stale.close()
        with local.connect() as connection:
            assert connection.scalar(text("select 1")) == 1
    finally:
        local.dispose()
