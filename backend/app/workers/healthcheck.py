"""Container health check for the Celery worker.

    python -m app.workers.healthcheck   -> exit 0 if healthy, else 1.

Healthy means:
  1. the worker's heartbeat thread wrote its file recently, so the process
     is alive and not deadlocked, and
  2. the Redis broker answers.

It deliberately does NOT ping the worker over Celery's control channel: with
--pool=solo the worker cannot reply while it runs a task, and documentation
generation takes minutes, so a ping check would restart a healthy busy worker
mid-job (that happened; see celery_app._start_heartbeat).
"""

import os
import sys
import time

MAX_HEARTBEAT_AGE_SECONDS = 60


def main() -> int:
    from app.workers.celery_app import HEARTBEAT_FILE

    try:
        age = time.time() - os.path.getmtime(HEARTBEAT_FILE)
    except OSError:
        print("unhealthy: no heartbeat yet")
        return 1
    if age > MAX_HEARTBEAT_AGE_SECONDS:
        print(f"unhealthy: heartbeat is {age:.0f}s old")
        return 1

    import redis

    from app.core.config import settings

    try:
        client = redis.from_url(settings.REDIS_URL, socket_timeout=5, socket_connect_timeout=5)
        client.ping()
        client.close()
    except Exception as exc:
        print(f"unhealthy: broker unreachable ({type(exc).__name__})")
        return 1

    print(f"healthy: heartbeat {age:.0f}s ago, broker reachable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
