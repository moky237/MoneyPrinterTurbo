"""Filtro de idioma do radar (DISC-15). Títulos reais do radar de 2026-12-24 usados como dados de teste."""
from datetime import datetime, timedelta

import httpx
import pytest

from cortes.models import DiscoveryProfile, Source, Video, VideoSnapshot
from cortes.trends import autodiscover, discovery
from cortes.trends.language import accepted, apply, base, decide, guess_text, in_scope

NOW = datetime(2026, 12, 24, 12, 0)


@pytest.mark.parametrize("declared,title,want", [
    ("pt-PT", "eles se calando com fita KKKKKKK 🤐 #engraçado #humor #clt", "pt"),       # pt-PT de canal brasileiro
    ("en-US", "O Cachorro Voou com os Balões na Hora da Escola! 😂🎈 #cachorros #humor #shorts", "pt"),
    ("ja", "DIA DE PROVA DA MILA, COMPRAS E NOVIDADES DA NOSSA DA NOSSA CASA NOVA NO JAPÃO!", "pt"),
    ("es", "Javier MILEI con Pedro ROSEMBLAT en GELATINA", "es"),
    ("es-419", "¿Cual es el Mejor Meme Mexicano? #shortsvideo #shorts #entrevista #memes", "es"),
    ("hi", "दलाली कर रहे पत्रकार की धुलायी ?? #bjp #debate #rss #godimedia #modi", "hi"),
    ("pt-PT", "TREND BOOM CLAP❤️🌠", "pt"),                       # título sem sinal: vale o declarado
    ("ro", "The Scariest Taser Ever Invented ft. Unsubscribe Podcast", "ro"),   # sinal fraco não contraria
    ("", "Não entendi esse final, você viu?", "pt"),                           # sem declarado: texto claro
    ("", "Curta em Cena – Dileia Frate (entrevista)", ""),                    # sem sinal: desconhecido
])
def test_decide_real_titles(declared, title, want):
    assert decide(declared, title)[0] == want


def test_guess_text_signals():
    assert guess_text("¿Qué pasó con él? Mañana")[0] == "es"
    assert guess_text("Ele não sabia que a mãe estava lá")[0] == "pt"
    assert guess_text("What happened to him after the show")[0] == "en"
    assert guess_text("Neymar Flamengo")[0] == ""                        # nomes próprios não têm idioma
    assert guess_text("Господи, ми дуже хочемо пити")[0] == "ru"         # escrita cirílica (aproximação)


def test_accepted_and_scope():
    assert base("pt-BR") == "pt" and accepted("pt") == {"pt"} and accepted("pt, en-US") == {"pt", "en"}
    assert in_scope("pt", {"pt"}) and not in_scope("es", {"pt"})
    assert in_scope("", {"pt"})            # desconhecido não some no escuro
    assert in_scope("es", set())           # perfil sem idioma: todos


def test_apply_moves_out_of_radar_and_back(s):
    v = Video(external_id="x", title="Javier MILEI con Pedro ROSEMBLAT en GELATINA", status="discovered",
              next_poll_at=NOW)
    s.add(v); s.flush()
    assert apply(v, "es", {"pt"}, NOW) is False
    assert v.status == "off_language" and v.next_poll_at is None and v.language == "es"
    assert apply(v, None, {"pt", "es"}, NOW) is True                     # perfil passou a aceitar espanhol
    assert v.status == "discovered" and v.next_poll_at == NOW and v.declared_language == "es"
    done = Video(external_id="y", title="Javier MILEI con Pedro en GELATINA", status="acquired")
    s.add(done); s.flush()
    apply(done, "es", {"pt"}, NOW)
    assert done.status == "acquired"                                     # vídeo já licenciado nunca muda por idioma


def _transport(calls):
    pub = "2026-12-24T02:00:00Z"
    meta = {"vpt": ("UCpt", "Não entendi esse final, você viu? #entrevista", "pt-BR"),
            "ves": ("UCes", "¿Cual es el Mejor Meme Mexicano? #entrevista", "es-419")}

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        path = req.url.path
        if path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": k}, "snippet": {
                "channelId": c, "channelTitle": c, "title": t, "publishedAt": pub}} for k, (c, t, _) in meta.items()]})
        if path.endswith("/videos"):
            if req.url.params.get("chart"):
                return httpx.Response(200, json={"items": []})
            ids = req.url.params["id"].split(",")
            return httpx.Response(200, json={"items": [{"id": k, "snippet": {
                "channelId": meta[k][0], "title": meta[k][1], "publishedAt": pub, "defaultAudioLanguage": meta[k][2]},
                "statistics": {"viewCount": "5000"}, "contentDetails": {"duration": "PT1H"}} for k in ids]})
        if path.endswith("/channels"):
            ids = req.url.params["id"].split(",")
            return httpx.Response(200, json={"items": [{"id": c, "snippet": {"title": c}, "statistics": {
                "subscriberCount": "10", "viewCount": "100", "videoCount": "3"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU" + c}}} for c in ids]})
        return httpx.Response(404, json={"error": {"code": 404, "message": path}})
    return handler


def test_run_profile_filters_language_and_skips_foreign_channel_profile(s):
    from cortes.youtube import YouTubeClient
    calls: list[httpx.Request] = []
    prof = DiscoveryProfile(name="pt", keywords=["entrevista"], searches_per_run=1, language="pt")
    s.add(prof); s.commit()
    yt = YouTubeClient(s, api_key="test", http=httpx.Client(transport=httpx.MockTransport(_transport(calls))))
    st = autodiscover.run_profile(s, yt, prof, now=NOW, derived=False)
    assert st["new_videos"] == 2 and st["off_language"] == 1 and st["profiled"] == 1
    vpt = s.query(Video).filter_by(external_id="vpt").one()
    ves = s.query(Video).filter_by(external_id="ves").one()
    assert vpt.status == "discovered" and vpt.language == "pt-BR" and len(vpt.snapshots) == 1
    assert ves.status == "off_language" and ves.next_poll_at is None and ves.snapshots == []
    ch = [r for r in calls if r.url.path.endswith("/channels")]
    assert ch and all("UCes" not in r.url.params["id"] for r in ch)       # canal estrangeiro não gastou perfil
    assert s.query(Source).filter_by(external_id="UCes").one().profiled_at is None
    # a chave vai no cabeçalho, nunca na URL (a URL acaba em logs)
    assert all("key" not in r.url.params and r.headers.get("x-goog-api-key") == "test" for r in calls)


def test_poll_due_first_contact_in_other_language_is_not_measured(s):
    from cortes.youtube import YouTubeClient
    s.add(DiscoveryProfile(name="pt", language="pt"))
    src = Source(external_id="UCes", monitored=True, discovered_via="manual")
    s.add(src); s.flush()
    s.add_all([Video(external_id="ves", source_id=src.id, next_poll_at=NOW - timedelta(minutes=1)),
               Video(external_id="vpt", source_id=src.id, next_poll_at=NOW - timedelta(minutes=1))])
    s.commit()
    yt = YouTubeClient(s, api_key="test", http=httpx.Client(transport=httpx.MockTransport(_transport([]))))
    st = discovery.poll_due(s, yt, now=NOW, derived=False)
    assert st["off_language"] == 1 and st["updated"] == 1
    assert s.query(VideoSnapshot).count() == 1
    assert s.query(Video).filter_by(external_id="ves").one().status == "off_language"


def test_reclassify_languages_follows_profile(s):
    prof = DiscoveryProfile(name="pt", language="pt")
    s.add(prof)
    s.add_all([Video(external_id="a", title="Javier MILEI con Pedro ROSEMBLAT en GELATINA", language="es",
                     next_poll_at=NOW),
               Video(external_id="b", title="Não entendi esse final, você viu?", language="pt-PT", next_poll_at=NOW)])
    s.commit()
    out = discovery.reclassify_languages(s, NOW)
    assert out["accepted"] == ["pt"] and out["by_language"]["->off_language"] == 1
    a = s.query(Video).filter_by(external_id="a").one()
    assert a.declared_language == "es" and a.status == "off_language"
    prof.language = "pt,es"; s.commit()
    discovery.reclassify_languages(s, NOW)
    assert a.status == "discovered" and a.next_poll_at == NOW


def test_radar_api_hides_other_languages(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from cortes.api import create_app
    from cortes.clock import utcnow
    from cortes.db import init_db, session_scope
    data = tmp_path / "data"; data.mkdir()
    url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
    monkeypatch.setenv("CORTES_DATA_DIR", str(data)); monkeypatch.setenv("CORTES_DATABASE_URL", url)
    monkeypatch.setenv("CORTES_YT_DERIVED_METRICS", "0")
    init_db(url)
    now = utcnow()
    with session_scope(url) as s:
        s.add(DiscoveryProfile(name="pt", language="pt"))
        for ext, title, lang, status in [("p", "Não entendi esse final", "pt-BR", "discovered"),
                                         ("e", "Javier MILEI con Pedro", "es", "off_language")]:
            v = Video(external_id=ext, title=title, language=lang, status=status, language_check="declarado",
                      published_at=now - timedelta(hours=3))
            s.add(v); s.flush()
            s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=1000))
    from tests.test_api import login_client
    c = login_client(create_app())
    d = c.get("/api/radar").json()
    assert [v["external_id"] for v in d["videos"]] == ["p"] and d["hidden_off_language"] == 1
    assert d["languages"] == ["pt"] and d["videos"][0]["language"] == "pt-BR"
    d = c.get("/api/radar?all_languages=true").json()
    assert {v["external_id"] for v in d["videos"]} == {"p", "e"} and d["hidden_off_language"] == 0
