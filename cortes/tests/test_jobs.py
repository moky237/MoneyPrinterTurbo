import random
import threading
from datetime import datetime, timedelta

from cortes import jobs
from cortes.models import Job
from cortes.worker import PermanentError, WorkerRunner

T0 = datetime(2026, 12, 24, 12, 0)


def test_idempotent_enqueue(s):
    a = jobs.enqueue(s, "transcribe", {"v": 1}, idempotency_key="transcribe:v1")
    b = jobs.enqueue(s, "transcribe", {"v": 2}, idempotency_key="transcribe:v1")
    s.commit()
    assert a.id == b.id and s.query(Job).count() == 1


def test_claim_respects_priority_capabilities_and_exclusivity(s):
    jobs.enqueue(s, "render", requires=["gpu"], priority=1, run_after=T0)
    low = jobs.enqueue(s, "poll", priority=50, run_after=T0)
    s.commit()
    j = jobs.claim(s, "cpu-worker", [], now=T0)
    assert j.id == low.id  # a de GPU é mais urgente, mas este worker não tem GPU
    assert jobs.claim(s, "cpu-worker-2", [], now=T0) is None
    g = jobs.claim(s, "gpu-worker", ["gpu"], now=T0)
    assert g.kind == "render" and g.lease_owner == "gpu-worker" and g.attempts == 1


def test_concurrent_claims_give_each_job_once(db):
    s = db()
    for i in range(80):
        jobs.enqueue(s, "poll", {"i": i}, run_after=T0)
    s.commit(); s.close()
    got, lock = [], threading.Lock()

    def worker(name):
        sess = db()
        while True:
            j = jobs.claim(sess, name, now=T0)
            if j is None:
                break
            with lock:
                got.append(j.id)
        sess.close()

    ts = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(got) == sorted(set(got)) and len(got) == 80


def test_expired_lease_is_reclaimed_and_old_owner_loses(s):
    jobs.enqueue(s, "transcribe", run_after=T0); s.commit()
    j = jobs.claim(s, "w1", now=T0, lease=timedelta(minutes=5))
    assert jobs.claim(s, "w2", now=T0 + timedelta(minutes=4)) is None
    j2 = jobs.claim(s, "w2", now=T0 + timedelta(minutes=6))
    assert j2.id == j.id and j2.attempts == 2 and j2.lease_owner == "w2"
    try:
        jobs.complete(s, j, "w1")
        raise AssertionError("w1 não deveria conseguir concluir")
    except jobs.LeaseLost:
        pass
    jobs.complete(s, j2, "w2", {"ok": True})
    assert s.get(Job, j.id).status == "done"


def test_fail_backoff_then_dead(s):
    jobs.enqueue(s, "upload", max_attempts=2, run_after=T0); s.commit()
    rng = random.Random(1)
    j = jobs.claim(s, "w", now=T0)
    jobs.fail(s, j, "w", "erro 503", now=T0, rng=rng)
    j = s.get(Job, j.id)
    assert j.status == "failed" and j.run_after > T0
    assert jobs.claim(s, "w", now=T0 + timedelta(seconds=5)) is None  # ainda no backoff
    j = jobs.claim(s, "w", now=T0 + timedelta(hours=2))
    jobs.fail(s, j, "w", "erro 503 de novo", now=T0 + timedelta(hours=2), rng=rng)
    assert s.get(Job, j.id).status == "dead"


def test_backoff_grows_and_caps():
    r = random.Random(0)
    d = [jobs.backoff_delay(n, rng=r) for n in (1, 2, 3, 10)]
    assert 24 <= d[0] <= 36 and d[1] > d[0] and d[3] <= 3600 * 1.2


def test_worker_runner_success_retry_permanent_and_checkpoint(db):
    s = db()
    jobs.enqueue(s, "ok"); jobs.enqueue(s, "flaky"); jobs.enqueue(s, "bad")
    s.commit()
    calls = {"flaky": 0}

    def ok(ctx):
        ctx.report(0.5, "metade", checkpoint={"etapa": 1})
        return {"done": True}

    def flaky(ctx):
        calls["flaky"] += 1
        raise RuntimeError("falha temporária")

    def bad(ctx):
        raise PermanentError("sem licença")

    r = WorkerRunner({"ok": ok, "flaky": flaky, "bad": bad}, worker_id="w", factory=db)
    while r.run_once():
        pass
    s.expire_all()
    by = {j.kind: j for j in s.query(Job)}
    assert by["ok"].status == "done" and by["ok"].result == {"done": True} and by["ok"].checkpoint == {"etapa": 1}
    assert by["flaky"].status == "failed" and "falha temporária" in by["flaky"].last_error
    assert by["bad"].status == "dead"
    s.close()


def test_claim_does_not_starve_behind_many_incompatible_jobs(s):
    # revisão: só os 50 primeiros eram olhados; 60 de GPU escondiam a de CPU
    for _ in range(60):
        jobs.enqueue(s, "render", requires=["gpu"], priority=1, run_after=T0)
    cpu = jobs.enqueue(s, "poll", priority=99, run_after=T0)
    s.commit()
    assert jobs.claim(s, "cpu", [], now=T0).id == cpu.id


def test_old_owner_cannot_fail_or_complete_after_takeover(s):
    jobs.enqueue(s, "upload", run_after=T0); s.commit()
    j = jobs.claim(s, "w1", now=T0, lease=timedelta(minutes=1))
    j2 = jobs.claim(s, "w2", now=T0 + timedelta(minutes=2))
    for fn in (lambda: jobs.fail(s, j, "w1", "x"), lambda: jobs.complete(s, j, "w1")):
        try:
            fn(); raise AssertionError("dono antigo não pode gravar")
        except jobs.LeaseLost:
            pass
    row = s.get(Job, j2.id, populate_existing=True)
    assert row.status == "running" and row.lease_owner == "w2"


def test_permanent_error_after_lease_loss_does_not_kill_worker(db):
    s = db(); jobs.enqueue(s, "bad"); s.commit()

    def bad(ctx):
        sess = db()  # outro worker toma a tarefa enquanto este ainda roda
        sess.execute(Job.__table__.update().values(lease_owner="intruso")); sess.commit(); sess.close()
        raise PermanentError("x")

    r = WorkerRunner({"bad": bad}, worker_id="w", factory=db)
    assert r.run_once() is True  # antes da correção levantava LeaseLost e derrubava o worker
    s.close()


def test_heartbeat_survives_transient_error(db, monkeypatch):
    # revisão: uma falha no batimento matava a thread e o lease vencia com a tarefa ainda rodando
    import time
    from cortes import worker as wmod
    s = db(); jobs.enqueue(s, "slow"); s.commit()
    real_beat = wmod.JobContext.beat
    calls = {"n": 0}

    def flaky_beat(self):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("database is locked")
        return real_beat(self)

    monkeypatch.setattr(wmod.JobContext, "beat", flaky_beat)

    def slow(ctx):
        time.sleep(1.2)
        return {"ok": 1}

    r = WorkerRunner({"slow": slow}, worker_id="w", factory=db, lease=timedelta(seconds=0.6))
    r.run_once()
    s.expire_all()
    j = s.query(Job).one()
    assert calls["n"] >= 3 and j.status == "done", (calls, j.status, j.last_error)
    s.close()
