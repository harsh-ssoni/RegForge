import time

from sqlalchemy import create_engine, event, exc
from app.core.config import settings

# Supabase is reached over a long network path (the project is hosted in
# ap-southeast-2 / Sydney): each round trip costs ~400 ms and opening a new
# connection ~6 s. The pool is tuned to avoid both:
#   * no pool_pre_ping: it spent one extra round trip on EVERY request;
#     connections are instead checked only after sitting idle (see below);
#   * a larger pool kept open for a long time, so new connections are rare.
IDLE_CHECK_SECONDS = 60

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=False,
    pool_size=10,
    max_overflow=10,
    # Replace a connection only after 30 minutes, well under server timeouts.
    pool_recycle=1800,
    # Fail fast when Supabase is unreachable (e.g. a paused project) instead
    # of blocking on the OS TCP timeout (~2 min), which stalled API requests
    # and Celery worker startup.
    connect_args={"connect_timeout": 10},
)


@event.listens_for(engine, "checkin")
def _remember_last_use(dbapi_connection, connection_record):
    connection_record.info["last_used"] = time.monotonic()


@event.listens_for(engine, "checkout")
def _ping_if_idle(dbapi_connection, connection_record, connection_proxy):
    """Ping only connections idle for a while (the server may have dropped
    them); busy connections skip the extra round trip. Raising
    DisconnectionError makes the pool transparently open a fresh one."""
    last_used = connection_record.info.get("last_used")
    if last_used is None or time.monotonic() - last_used < IDLE_CHECK_SECONDS:
        return
    try:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SELECT 1")
        finally:
            cursor.close()
    except Exception as err:
        raise exc.DisconnectionError() from err
