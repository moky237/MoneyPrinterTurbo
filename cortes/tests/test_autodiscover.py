"""Descoberta automática com um DUBLÊ do cliente YouTube (FakeYT): não é integração real.
A integração real foi exercitada à parte com a chave (registrado em PROGRESS.md)."""
from datetime import datetime, timedelta

from cortes import jobs
from cortes.models import DiscoveryProfile, Source, Topic, TrendScore, Video
from cortes.trends import autodiscover, periodic, signals, topics
from cortes.youtube import parse_duration

NOW = datetime(2026, 12, 24, 12, 0)


class FakeYT:
    """Dublê determinístico: 2 canais falam de 'Neymar Flamengo' em vídeos longos; 1 canal de música."""

    def __init__(self):
        self.calls = []
        h = lambda x: NOW - timedelta(hours=x)
        self.vids = {
            "a1": dict(channel_id="UCa", channel_title="Podcast A", title="Neymar revela tudo sobre o Flamengo | Podcast #12",
                       published_at=h(10), duration_s=5400, views=300_000, likes=20_000, comments=3000, category_id="22", tags=["podcast"]),
            "b1": dict(channel_id="UCb", channel_title="Canal B", title="Neymar no Flamengo? A verdade",
                       published_at=h(20), duration_s=900, views=50_000, likes=2_000, comments=400, category_id="24", tags=[]),
            "m1": dict(channel_id="UCm", channel_title="Música M", title="Clipe oficial", published_at=h(5),
                       duration_s=200, views=10_000, likes=100, comments=5, category_id="10", tags=[]),
        }
        # histórico: canal A costuma fazer ~40k em vídeos longos -> a1 está muito acima da base
        self.hist = {f"ha{i}": dict(channel_id="UCa", published_at=h(24 * (i + 2)), duration_s=4000,
                                    views=40_000, likes=1, comments=1) for i in range(6)}

    def _item(self, vid, meta=True):
        d = {**(self.vids.get(vid) or self.hist[vid]), "video_id": vid}
        if not meta:
            d["title"] = None
        d.setdefault("tags", []); d.setdefault("category_id", ""); d.setdefault("language", "pt")
        d.setdefault("title", "")
        return d

    def search_videos(self, q, published_after, region="BR", language="pt", order="viewCount", max_results=50):
        self.calls.append(("search", q))
        return [{"video_id": k, "channel_id": v["channel_id"], "channel_title": v["channel_title"],
                 "title": v["title"], "published_at": v["published_at"]} for k, v in self.vids.items() if k != "m1"]

    def most_popular(self, region="BR", category_id=None, max_results=50):
        self.calls.append(("popular", category_id))
        return [self._item("m1")]

    def videos(self, ids):
        self.calls.append(("videos", len(ids)))
        return [self._item(i) for i in ids if i in self.vids]

    def batch_stats(self, ids):
        self.calls.append(("stats", len(ids)))
        return [self._item(i, meta=False) for i in ids if i in self.vids or i in self.hist]

    def channels(self, ids):
        self.calls.append(("channels", len(ids)))
        return [{"channel_id": c, "title": c, "country": "BR", "custom_url": "", "description": "", "published_at": None,
                 "subscribers": 100_000, "views": 10_000_000, "video_count": 200, "uploads_playlist": "UU" + c[2:]}
                for c in ids]

    def recent_uploads(self, playlist_id, max_results=25):
        self.calls.append(("uploads", playlist_id))
        if playlist_id == "UUa":
            return [{"video_id": k, "published_at": v["published_at"]} for k, v in self.hist.items()]
        return []


def test_parse_duration_both_formats():
    assert parse_duration("1363s") == 1363.0 and parse_duration("PT1H2M3S") == 3723.0 and parse_duration("") is None


def test_signals():
    assert signals.niche_relevance("Neymar no Flamengo", [], ["flamengo"]) > 0.5
    assert signals.niche_relevance("Neymar no Flamengo", [], ["flamengo"], ["neymar"]) == 0.0
    assert signals.niche_relevance("x", [], []) is None
    assert signals.reuse_potential(5400, "22", "Podcast #1") > signals.reuse_potential(200, "10", "Clipe")


def test_run_profile_discovers_profiles_scores_and_promotes(s):
    prof = DiscoveryProfile(name="futebol", niche="futebol", keywords=["neymar", "flamengo"], trending_categories=["10"],
                            searches_per_run=1, max_monitored_sources=1, profile_channels_per_run=5)
    s.add(prof); s.commit()
    yt = FakeYT()
    st = autodiscover.run_profile(s, yt, prof, now=NOW)
    assert st["searches"] == 1 and st["trending_calls"] == 1 and st["new_videos"] == 3 and st["new_channels"] == 3
    assert prof.state["kw_idx"] == 1  # rodízio de palavras-chave avançou
    a = s.query(Source).filter_by(external_id="UCa").one()
    assert a.discovered_via == "search" and a.profile["subscribers"] == 100_000
    assert a.profile["baseline_long"] is not None and a.profile["long_share"] == 1.0
    v = s.query(Video).filter_by(external_id="a1").one()
    ts = s.query(TrendScore).filter_by(video_id=v.id).one()
    m = ts.components["_metrics"]
    assert ts.version == "trend-v2" and m["baseline_source"] == "channel_history" and m["outperformance_ratio"] > 3
    assert ts.components["niche_relevance"] > 0.5 and ts.components["reuse_potential"] > 0.8
    # b1 fala do mesmo assunto, de outro canal -> saturação > 0 para ambos
    assert m["similar_channels"] >= 1 and ts.components["saturation"] > 0
    # teto de 1 fonte monitorada: só o melhor canal é promovido
    mon = s.query(Source).filter_by(monitored=True).all()
    assert [x.external_id for x in mon] == ["UCa"] and "promovido" in mon[0].monitor_reason
    music = s.query(Video).filter_by(external_id="m1").one()
    assert music.last_trend_score < v.last_trend_score
    # 2ª execução: nada duplicado
    st2 = autodiscover.run_profile(s, yt, prof, now=NOW + timedelta(hours=1))
    assert st2["new_videos"] == 0 and s.query(Video).count() == 3


def test_topics_need_two_channels(s):
    prof = DiscoveryProfile(name="p", keywords=["neymar"], searches_per_run=1, trending_categories=["10"])
    s.add(prof); s.commit()
    autodiscover.run_profile(s, FakeYT(), prof, now=NOW)
    out = topics.update_topics(s, now=NOW)
    keys = {r["key"] for r in out}
    assert "neymar" in keys and "flamengo" in keys
    assert "clipe oficial" not in keys and "podcast" not in keys  # só 1 canal
    t = s.query(Topic).filter_by(key="neymar").one()
    assert t.last_score > 0
    # novo snapshot 2h depois com o mesmo momentum: crescimento ~1, sem "early"
    out2 = topics.update_topics(s, now=NOW + timedelta(hours=2))
    row = next(r for r in out2 if r["key"] == "neymar")
    assert row["growth"] is not None and abs(row["growth"] - 1) < 1e-6 and row["early"] is False


def test_periodic_tick_is_idempotent_per_window(s):
    a = periodic.enqueue_periodic(s, now=NOW)
    b = periodic.enqueue_periodic(s, now=NOW + timedelta(minutes=5))
    assert a["discover.auto"] == b["discover.auto"] and a["discover.purge"] == b["discover.purge"]
    c = periodic.enqueue_periodic(s, now=NOW + timedelta(minutes=16))
    assert c["discover.due"] != a["discover.due"]


def test_derived_metrics_off_collects_only_raw_data(s):
    prof = DiscoveryProfile(name="off", keywords=["neymar"], searches_per_run=1, trending_categories=["10"])
    s.add(prof); s.commit()
    yt = FakeYT()
    st = autodiscover.run_profile(s, yt, prof, now=NOW, derived=False)
    assert st["new_videos"] == 3 and st["derived_metrics"] is False
    assert s.query(TrendScore).count() == 0 and st["history"] == 0 and st["promoted"] == 0
    assert not any(c[0] == "uploads" for c in yt.calls)  # nem gasta cota medindo histórico
    assert all("aguardando revisão" in x.monitor_reason for x in s.query(Source).all())
    assert topics.update_topics(s, now=NOW, derived=False) == []
    from cortes.trends.discovery import simple_metrics
    v = s.query(Video).filter_by(external_id="a1").one()
    assert simple_metrics(v, NOW)["avg_views_per_hour"] == 30000.0


def test_run_profile_through_real_client_and_quota_does_not_self_lock(s):
    """Regressão do teste real (2026-12-24): YouTubeClient de verdade + cota real em SQLite de arquivo.
    Só o transporte HTTP é simulado (httpx.MockTransport); a reserva de cota abre conexão própria."""
    import httpx
    from cortes import quota
    from cortes.youtube import YouTubeClient
    pub = "2026-12-24T02:00:00Z"

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": "v1"}, "snippet": {
                "channelId": "UC1", "channelTitle": "C1", "title": "Podcast #1", "publishedAt": pub}}]})
        if path.endswith("/videos:batchGetStats"):
            return httpx.Response(200, json={"items": [{"id": "h1", "snippet": {"publishTime": "2026-12-20T00:00:00Z"},
                                                        "statistics": {"viewCount": "100"}, "contentDetails": {"duration": "3000s"}}]})
        if path.endswith("/videos"):
            if req.url.params.get("chart"):
                return httpx.Response(200, json={"items": []})
            return httpx.Response(200, json={"items": [{"id": "v1", "snippet": {"channelId": "UC1", "title": "Podcast #1",
                                   "publishedAt": pub, "categoryId": "22"}, "statistics": {"viewCount": "5000"},
                                   "contentDetails": {"duration": "PT1H"}}]})
        if path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"id": "UC1", "snippet": {"title": "C1"}, "statistics": {
                "subscriberCount": "10", "viewCount": "100", "videoCount": "3"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if path.endswith("/channelSections"):
            return httpx.Response(200, json={"items": [{"snippet": {"type": "multipleChannels"},
                                                        "contentDetails": {"channels": ["UC2", "UC1"]}}]})
        if path.endswith("/playlistItems"):
            return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": "h1", "videoPublishedAt": pub}}]})
        return httpx.Response(404, json={"error": {"code": 404, "message": path}})

    prof = DiscoveryProfile(name="real", keywords=["podcast"], searches_per_run=1, trending_categories=["22"])
    s.add(prof); s.commit()
    yt = YouTubeClient(s, api_key="test", http=httpx.Client(transport=httpx.MockTransport(handler)))
    st = autodiscover.run_profile(s, yt, prof, now=NOW, derived=True)
    assert st["new_videos"] == 1 and st["profiled"] == 1 and st["history"] == 1 and st["scored"] == 1
    assert quota.used(s, "youtube.search") == 1 and quota.used(s, "youtube.stats") == 1
    # mostPopular + videos + channels + playlistItems (+ channelSections se o canal foi promovido)
    expected = 4 + (1 if st.get("related_new") else 0)
    assert quota.used(s, "youtube.data.default") == expected


def test_source_learning_schedule_demotion_and_small_viral(s):
    from cortes.trends import sources as srcmod
    src = Source(platform="youtube", external_id="UCz", monitored=True, discovered_via="search",
                 monitor_reason="promovido automaticamente: x", profile={"subscribers": 8000})
    manual = Source(platform="youtube", external_id="UCm2", monitored=True, discovered_via="manual",
                    monitor_reason="promovido x")
    s.add_all([src, manual]); s.commit()
    assert srcmod.check_interval(src) == timedelta(hours=3)          # sem histórico
    for _ in range(6):
        srcmod.update_quality(src, 10); srcmod.update_quality(manual, 10)
    assert srcmod.check_interval(src) == timedelta(hours=24)         # fraca -> 1x por dia
    assert srcmod.review_sources(s) == [src.id] and not src.monitored and manual.monitored  # manual não cai
    srcmod.on_clip_reviewed(s, src.id, approved=True)
    assert src.quality > 30                                         # aprovação pesa forte
    assert srcmod.is_small_viral(src, 4.0) and not srcmod.is_small_viral(src, 1.5)
    big = Source(platform="youtube", external_id="UCbig", profile={"subscribers": 2_000_000})
    assert not srcmod.is_small_viral(big, 10.0)


def test_channel_history_goes_to_the_video_with_most_traction(s):
    """Revisão: os snapshots recém-criados não apareciam em v.snapshots e a ordem por tração era ignorada."""
    prof = DiscoveryProfile(name="p", keywords=["neymar"], trending_categories=[], searches_per_run=1,
                            max_monitored_sources=5, profile_channels_per_run=1)
    s.add(prof); s.commit()
    yt = FakeYT()
    yt.vids["b1"]["views"] = 50_000_000   # o canal B tem muito mais tração que o A
    autodiscover.run_profile(s, yt, prof, now=NOW)
    uploads = [c for c in yt.calls if c[0] == "uploads"]
    assert uploads and uploads[0][1] == "UUb"
