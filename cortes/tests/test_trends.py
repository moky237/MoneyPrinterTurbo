from datetime import datetime, timedelta

import httpx
import pytest

from cortes import quota
from cortes.models import Source, TrendScore, Video, VideoSnapshot
from cortes.trends import discovery, scheduler
from cortes.trends.score import Snap, channel_baseline, compute, velocities
from cortes.youtube import YouTubeClient, parse_duration

PUB = datetime(2026, 12, 24, 0, 0)


def series(points):
    return [Snap(PUB + timedelta(hours=h), v, likes, com) for h, v, likes, com in points]


def test_velocity_math():
    v = velocities(series([(1, 1000, None, None), (2, 4000, None, None)]))
    assert v[0][1] == pytest.approx(3000)


def test_not_absolute_views_young_fast_beats_old_big():
    young = compute(series([(2, 20_000, 1500, 200), (3, 45_000, 3500, 400), (4, 80_000, 6000, 700)]),
                    PUB, PUB + timedelta(hours=4), baseline=500)
    old_pub = PUB - timedelta(days=20)
    old = compute([Snap(PUB + timedelta(hours=3), 5_000_000, 50_000, 2000),
                   Snap(PUB + timedelta(hours=4), 5_000_300, 50_001, 2000)],
                  old_pub, PUB + timedelta(hours=4), baseline=500_000)
    assert young.score > old.score + 20, (young, old)
    assert young.components["acceleration"] > 0.5 and young.components["growth"] > 0.5


def test_outperformance_relative_to_channel():
    pts = series([(5, 30_000, 900, 50), (6, 36_000, 1000, 60)])
    hot = compute(pts, PUB, PUB + timedelta(hours=6), baseline=1_000)     # canal pequeno: muito acima
    normal = compute(pts, PUB, PUB + timedelta(hours=6), baseline=50_000)  # canal grande: abaixo da média
    assert hot.components["outperformance"] > 0.9 > normal.components["outperformance"]
    assert hot.score > normal.score


def test_saturation_penalizes():
    pts = series([(1, 5000, 300, 30), (2, 12_000, 700, 60)])
    a = compute(pts, PUB, PUB + timedelta(hours=2))
    b = compute(pts, PUB, PUB + timedelta(hours=2), similar_clips=20)
    assert b.score < a.score * 0.6


def test_missing_data_lowers_confidence_not_crash():
    r = compute(series([(1, 100, None, None)]), PUB, PUB + timedelta(hours=1))
    assert 0 <= r.score <= 100 and r.confidence < 0.6
    assert compute([], PUB, PUB).score == 0


def test_baseline_needs_three_samples():
    assert channel_baseline([(100, 10), (200, 10)]) is None
    assert channel_baseline([(100, 4), (400, 16), (900, 36)]) == pytest.approx(100)


def test_scheduler_adapts():
    assert scheduler.next_interval(2, 50) == timedelta(minutes=30)
    assert scheduler.next_interval(2, 90) == timedelta(minutes=15)
    assert scheduler.next_interval(100, 10) == timedelta(hours=24)
    assert scheduler.next_interval(24 * 15, 99) is None


def test_quota_reserve_atomic_and_day_rollover(s, monkeypatch):
    monkeypatch.setenv("CORTES_QUOTA_YOUTUBE_DATA_DEFAULT", "100")
    t = datetime(2026, 12, 24, 7, 0)  # 23h do dia 23 no Pacífico
    assert quota.quota_day(quota.BUCKETS["youtube.data.default"], t) == "2026-12-23"
    quota.reserve(s, "youtube.data.default", 85, now_utc=t)
    with pytest.raises(quota.QuotaExceeded):
        quota.reserve(s, "youtube.data.default", 10, now_utc=t)  # 90% = 90 é o limite não urgente
    quota.reserve(s, "youtube.data.default", 10, urgent=True, now_utc=t)
    assert quota.used(s, "youtube.data.default", t) == 95
    assert quota.used(s, "youtube.data.default", t + timedelta(hours=2)) == 0  # novo dia no Pacífico


def test_parse_duration():
    assert parse_duration("PT1H2M3S") == 3723 and parse_duration("PT45S") == 45 and parse_duration("P1DT1S") == 86401
    assert parse_duration("garbage") is None


# ---- dublê de transporte HTTP: valida só o parsing e o uso de cota, NÃO a API real ----
def fake_transport():
    def handler(req: httpx.Request):
        p = req.url.path
        if p.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]})
        if p.endswith("/playlistItems"):
            return httpx.Response(200, json={"items": [
                {"contentDetails": {"videoId": f"v{i}", "videoPublishedAt": "2026-12-24T00:00:00Z"}} for i in range(3)]})
        if p.endswith("/videos"):
            ids = req.url.params["id"].split(",")
            items = [{"id": i, "snippet": {"channelId": "UCx", "title": f"t {i}", "publishedAt": "2026-12-24T00:00:00Z"},
                      "statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "5"},
                      "contentDetails": {"duration": "PT40M"}} for i in ids if i != "v2"]
            return httpx.Response(200, json={"items": items})
        return httpx.Response(403, json={"error": {"message": "quota", "errors": [{"reason": "quotaExceeded"}]}})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_discovery_pipeline_with_fake_transport(s):
    src = Source(platform="youtube", external_id="UCx", monitored=True)
    s.add(src); s.commit()
    yt = YouTubeClient(s, api_key="test", http=fake_transport())
    now = datetime(2026, 12, 24, 2, 0)
    new = discovery.poll_source(s, yt, src, now=now)
    assert len(new) == 3 and src.uploads_playlist_id == "UUx"
    assert discovery.poll_source(s, yt, src, now=now) == []  # não duplica
    st = discovery.poll_due(s, yt, now=now)
    assert st == {"due": 3, "updated": 2, "missing": 1, "retired": 0, "off_language": 0}
    v0 = s.query(Video).filter_by(external_id="v0").one()
    assert v0.duration_s == 2400 and v0.last_trend_score is not None and v0.next_poll_at > now
    assert s.query(Video).filter_by(external_id="v2").one().status == "unavailable"
    # a cota é registrada pelo relógio real (dia do Pacífico), não pelo "now" simulado
    assert quota.used(s, "youtube.data.default") == 1 + 2 + 1  # channels + 2x playlistItems + 1 lote


def test_purge_respects_owned_sources(s):
    mine = Source(platform="youtube", external_id="UCme", owned=True)
    other = Source(platform="youtube", external_id="UCother")
    s.add_all([mine, other]); s.flush()
    vm = Video(external_id="m", source_id=mine.id, published_at=PUB)
    vo = Video(external_id="o", source_id=other.id, published_at=PUB, last_trend_score=80.0)
    s.add_all([vm, vo]); s.flush()
    old = PUB - timedelta(days=40)
    for v in (vm, vo):
        s.add(VideoSnapshot(video_id=v.id, taken_at=old, views=1))
        s.add(VideoSnapshot(video_id=v.id, taken_at=PUB, views=2))
        s.add(TrendScore(video_id=v.id, computed_at=old, score=1, version="x"))
    s.commit()
    n = discovery.purge_third_party_metrics(s, 30, now=PUB)
    assert n == 3   # snapshot + nota antigos do terceiro + a cópia desnormalizada da nota
    s.expire_all()
    assert s.get(Video, vo.id).last_trend_score is None   # nota derivada não sobrevive ao TTL
    assert s.query(VideoSnapshot).filter_by(video_id=vo.id).count() == 1
    assert s.query(VideoSnapshot).filter_by(video_id=vm.id).count() == 2


def test_sigmoid_does_not_overflow_when_velocity_collapses():
    # revisão: snapshots próximos com views cacheadas (delta 0) davam OverflowError e abortavam o lote
    t0 = PUB + timedelta(hours=1)
    snaps = [Snap(t0, 1000), Snap(t0 + timedelta(seconds=10), 2000), Snap(t0 + timedelta(seconds=20), 2000)]
    r = compute(snaps, PUB, t0 + timedelta(seconds=20))
    assert 0 <= r.score <= 100 and r.components["acceleration"] == 0.0


def test_hidden_views_are_rescheduled_not_stuck(s):
    src = Source(platform="youtube", external_id="UCx", monitored=True); s.add(src); s.flush()
    v = Video(external_id="hidden", source_id=src.id, published_at=PUB, next_poll_at=PUB)
    s.add(v); s.commit()

    class YT:
        def videos(self, ids):
            return [{"video_id": "hidden", "title": "", "published_at": PUB, "tags": [], "language": "",
                     "duration_s": 60.0, "views": None, "likes": None, "comments": None}]

    now = PUB + timedelta(hours=1)
    st = discovery.poll_due(s, YT(), now=now)
    assert st["no_views"] == 1 and s.get(Video, v.id).next_poll_at > now
