"""Worker startup re-dispatches jobs whose Celery message was lost."""

import json

from app.models.documentation_generation_job import DocumentationGenerationJob
from app.workers import celery_app as worker_module

from conftest import make_project_with_version, make_user


class FakeRedis:
    """Pending count, plus unacked messages as {tag: routing_key}."""

    def __init__(self, pending=0, unacked=None):
        self._pending = pending
        self.unacked = dict(unacked or {})
        self.released = []

    def llen(self, _):
        return self._pending

    def hgetall(self, _):
        return {tag: json.dumps([{}, "", key]) for tag, key in self.unacked.items()}

    def hdel(self, _, *tags):
        for tag in tags:
            self.unacked.pop(tag, None)
            self.released.append(tag)

    def zrem(self, *_):
        pass

    def close(self):
        pass

def _setup(db_session, monkeypatch, broker):
    import redis

    import app.supabase_db.session as session_module
    import app.workers.documentation.dispatch as dispatch_module

    user = make_user(db_session)
    _, version = make_project_with_version(db_session, user, status="generating")
    job = DocumentationGenerationJob(documentation_version_id=version.id, status="running")
    db_session.add(job)
    db_session.commit()

    monkeypatch.setattr(db_session, "close", lambda: None)
    monkeypatch.setattr(session_module, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(redis, "from_url", lambda *a, **k: broker)
    dispatched = []

    def fake_dispatch(db, j):
        dispatched.append(j.id)
        db.commit()
        return "task-id"

    monkeypatch.setattr(dispatch_module, "dispatch_generation_job", fake_dispatch)
    return job, version, dispatched


def test_orphaned_job_is_redispatched_when_broker_is_empty(db_session, monkeypatch):
    job, version, dispatched = _setup(db_session, monkeypatch, FakeRedis())
    assert worker_module.requeue_orphaned_jobs() == 1
    assert dispatched == [job.id]
    db_session.refresh(job)
    db_session.refresh(version)
    assert job.status == "queued"
    assert version.status == "queued"


def test_nothing_requeued_while_messages_are_in_flight(db_session, monkeypatch):
    _, _, dispatched = _setup(db_session, monkeypatch, FakeRedis(pending=1))
    assert worker_module.requeue_orphaned_jobs() == 0
    assert dispatched == []


def test_unacked_message_of_its_queue_blocks_requeue(db_session, monkeypatch):
    _, _, dispatched = _setup(db_session, monkeypatch, FakeRedis(unacked={"t1": "documentation"}))
    assert worker_module.requeue_orphaned_jobs() == 0
    assert dispatched == []


def test_unacked_messages_of_other_queues_do_not_block_requeue(db_session, monkeypatch):
    job, _, dispatched = _setup(db_session, monkeypatch, FakeRedis(unacked={"t1": "tests"}))
    assert worker_module.requeue_orphaned_jobs() == 1
    assert dispatched == [job.id]


def test_single_replica_releases_only_its_own_queues(monkeypatch):
    import redis

    broker = FakeRedis(unacked={"d": "documentation", "i": "impact", "t": "tests"})
    monkeypatch.setattr(redis, "from_url", lambda *a, **k: broker)
    monkeypatch.setenv("WORKER_SINGLE_REPLICA", "true")
    assert worker_module.release_stale_messages({"documentation", "impact"}) == 2
    assert sorted(broker.released) == ["d", "i"]
    assert broker.unacked == {"t": "tests"}  # the test runner's in-flight message survives


def test_multi_replica_leaves_unacked_messages_alone(monkeypatch):
    import redis

    broker = FakeRedis(unacked={"d": "documentation"})
    monkeypatch.setattr(redis, "from_url", lambda *a, **k: broker)
    monkeypatch.setenv("WORKER_SINGLE_REPLICA", "false")
    assert worker_module.release_stale_messages({"documentation"}) == 0
    assert broker.released == []

def test_worker_healthcheck_uses_heartbeat_not_ping(tmp_path, monkeypatch):
    """A busy solo worker must stay healthy (regression: it was restarted mid-job)."""
    import os
    import time

    import redis

    from app.workers import healthcheck

    beat = tmp_path / "hb"
    monkeypatch.setattr(worker_module, "HEARTBEAT_FILE", str(beat))

    class OkRedis:
        def ping(self):
            return True

        def close(self):
            pass

    monkeypatch.setattr(redis, "from_url", lambda *a, **k: OkRedis())

    assert healthcheck.main() == 1  # no heartbeat yet
    beat.write_text("x")
    assert healthcheck.main() == 0  # fresh heartbeat, no control ping needed
    old = time.time() - 120
    os.utime(beat, (old, old))
    assert healthcheck.main() == 1  # stale heartbeat => dead/deadlocked
