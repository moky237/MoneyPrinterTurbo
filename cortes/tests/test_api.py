"""Testes da API do painel (FastAPI TestClient contra SQLite temporário)."""
from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from cortes.api import create_app
from cortes.clock import utcnow
from cortes.db import init_db, session_scope
from cortes.models import AuditEvent, Clip, MediaAsset, Source, TrendScore, Video, VideoSnapshot


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
    monkeypatch.setenv("CORTES_DATA_DIR", str(data))
    monkeypatch.setenv("CORTES_DATABASE_URL", url)
    init_db(url)
    return {"url": url, "data": data, "tmp": tmp_path}


ADMIN = {"username": "admin", "password": "SenhaForte123"}


def setup_code(c: TestClient) -> str:
    """Código de primeiro acesso: gerado ao consultar o estado e gravado em data/setup-token.txt."""
    from cortes.api.auth import setup_token_path
    c.get("/api/auth/state")
    return setup_token_path().read_text(encoding="utf-8").strip()


def login_client(app=None, creds=ADMIN, setup=True) -> TestClient:
    c = TestClient(app or create_app())
    body = dict(creds)
    if setup:
        body["setup_code"] = setup_code(c)
    r = c.post("/api/auth/setup" if setup else "/api/auth/login", json=body)
    assert r.status_code == 200, r.text
    c.headers["X-CSRF-Token"] = r.json()["csrf"]
    return c


@pytest.fixture
def client(env):
    return login_client()


def _seed_videos(url, derived_scores: bool = False):
    now = utcnow()
    with session_scope(url) as s:
        src = Source(external_id="UC1", name="Canal Pequeno", discovered_via="search", monitored=True,
                     candidate_score=71.5, monitor_reason="cresce acima da base")
        s.add(src)
        s.flush()
        a = Video(external_id="aaa", source_id=src.id, title="Vídeo lento <script>alert(1)</script>",
                  published_at=now - timedelta(hours=10), duration_s=1200, discovered_via="search")
        b = Video(external_id="bbb", source_id=src.id, title="Vídeo rápido", published_at=now - timedelta(hours=10),
                  duration_s=900, discovered_via="trending")
        short = Video(external_id="ccc", source_id=src.id, title="Short", published_at=now - timedelta(hours=10),
                      duration_s=40)
        untitled = Video(external_id="ddd", source_id=src.id, title="", published_at=now - timedelta(hours=10))
        s.add_all([a, b, short, untitled])
        s.flush()
        for v, views in ((a, (100, 1000)), (b, (5000, 20000)), (short, (100, 999999))):
            s.add(VideoSnapshot(video_id=v.id, taken_at=now - timedelta(hours=2), views=views[0], likes=1, comments=0))
            s.add(VideoSnapshot(video_id=v.id, taken_at=now - timedelta(hours=1), views=views[1], likes=2, comments=1))
        if derived_scores:
            a.last_trend_score, b.last_trend_score = 90.0, 40.0
            s.add(TrendScore(video_id=a.id, computed_at=now, score=90.0, version="t1",
                             components={"velocity": 0.8, "_confidence": 0.7}))
            s.add(TrendScore(video_id=b.id, computed_at=now, score=40.0, version="t1", components={"velocity": 0.2}))
        return {"a": a.id, "b": b.id, "short": short.id, "source": src.id}


def _seed_clip(url, **kw) -> int:
    with session_scope(url) as s:
        m = s.scalar(select(MediaAsset).limit(1))
        if m is None:
            m = MediaAsset(sha256="f" * 64, path="x.mp4", origin="fixture", title="Mídia")
            s.add(m)
            s.flush()
        c = Clip(media_id=m.id, start_s=10.0, end_s=70.0, title="Corte", hook="Gancho", viral_score=77.0,
                 judge_score=85.0, status=kw.pop("status", "selected"),
                 components={"rubric": {"hook": 3, "clarity": 5}, "adjustment_reasons": [], "signals": {"duration": 60}},
                 judge={"verdict": "manter", "analysis": "ok"}, **kw)
        s.add(c)
        s.flush()
        return c.id


# --------------------------------------------------------------------------- visão geral
def test_overview_responds(client, env):
    _seed_videos(env["url"])
    _seed_clip(env["url"])
    r = client.get("/api/overview")
    assert r.status_code == 200
    d = r.json()
    assert d["counts"]["videos_radar"] == 3 and d["counts"]["sources_monitored"] == 1
    assert d["clips_by_status"] == {"selected": 1}
    assert {q["bucket"] for q in d["quota"]} >= {"youtube.data.default", "youtube.search", "youtube.stats"}
    assert d["llm_24h"]["calls"] == 0
    assert d["resources"]["ram_total"] > 0 and d["resources"]["disks"]
    assert d["publication_enabled"] is False
    assert d["derived_metrics"] is True  # conftest liga por padrão
    assert r.headers["content-security-policy"].startswith("default-src 'self'")


# --------------------------------------------------------------------------- radar
def test_radar_derived_off_uses_simple_metrics(client, env, monkeypatch):
    monkeypatch.setenv("CORTES_YT_DERIVED_METRICS", "0")
    ids = _seed_videos(env["url"], derived_scores=True)
    d = client.get("/api/radar?min_minutes=8").json()
    assert d["derived_metrics"] is False
    assert "Trend Score desligado" in d["note"] and "CORTES_YT_DERIVED_METRICS=0" in d["note"]
    vids = d["videos"]
    assert [v["id"] for v in vids] == [ids["b"], ids["a"]]  # por views/h; Short filtrado pela duração; sem título fora
    assert "trend_score" not in vids[0] and "trend" not in vids[0]
    assert vids[0]["metrics"]["views_gained"] == 15000
    assert vids[0]["metrics"]["avg_views_per_hour"] > vids[1]["metrics"]["avg_views_per_hour"]
    assert vids[0]["url"] == "https://www.youtube.com/watch?v=bbb"
    assert vids[0]["source"]["name"] == "Canal Pequeno" and vids[0]["discovered_via"] == "trending"
    # título é devolvido como texto bruto (o frontend escapa com textContent)
    assert vids[1]["title"].startswith("Vídeo lento <script>")
    # sem filtro de duração o Short entra (e lidera por views/h)
    assert client.get("/api/radar").json()["videos"][0]["id"] == ids["short"]
    # assuntos: desligado devolve lista vazia + flag
    t = client.get("/api/topics").json()
    assert t == {"derived_metrics": False, "note": t["note"], "topics": []}


def test_radar_derived_on_orders_by_trend_score(client, env):
    ids = _seed_videos(env["url"], derived_scores=True)
    d = client.get("/api/radar").json()
    assert d["derived_metrics"] is True and d["note"] is None
    assert d["score_label"] == "métrica própria — não é do YouTube"
    assert [v["id"] for v in d["videos"]] == [ids["a"], ids["b"]]
    assert d["videos"][0]["trend_score"] == 90.0
    assert d["videos"][0]["trend"]["components"]["velocity"] == 0.8


def test_video_snapshots(client, env):
    ids = _seed_videos(env["url"])
    d = client.get(f"/api/videos/{ids['b']}/snapshots").json()
    assert [x["views"] for x in d["snapshots"]] == [5000, 20000]
    assert d["snapshots"][0]["taken_at"].endswith("Z")
    assert client.get("/api/videos/99999/snapshots").status_code == 404


def test_sources_license_flag(client, env):
    from cortes.models import License
    ids = _seed_videos(env["url"])
    with session_scope(env["url"]) as s:
        s.add(Source(external_id="UC2", name="Outro", monitored=False))
        s.add(License(source_id=ids["source"], license_type="cc_by", allow_reuse=True))
    d = client.get("/api/sources").json()["sources"]
    assert d[0]["name"] == "Canal Pequeno" and d[0]["has_license"] is True and d[0]["videos"] == 4
    assert d[1]["has_license"] is False
    only = client.get("/api/sources?monitored=false").json()["sources"]
    assert [x["name"] for x in only] == ["Outro"]


# --------------------------------------------------------------------------- revisão de cortes
def test_approve_reject_flow_with_audit(client, env):
    cid = _seed_clip(env["url"])
    # rejeitar exige motivo
    r = client.post(f"/api/clips/{cid}/reject", json={"reason": "   ", "actor": "helder"})
    assert r.status_code == 422
    with session_scope(env["url"]) as s:
        assert s.get(Clip, cid).status == "selected"

    r = client.post(f"/api/clips/{cid}/reject", json={"reason": "fora de contexto", "actor": "helder"})
    assert r.status_code == 200
    assert r.json()["clip"]["status"] == "rejected" and r.json()["clip"]["reject_reason"] == "fora de contexto"

    r = client.post(f"/api/clips/{cid}/approve", json={"actor": "helder"})
    assert r.status_code == 200
    body = r.json()
    assert body["published"] is False and "desativada" in body["message"]
    assert body["clip"]["status"] == "approved" and body["clip"]["reject_reason"] == ""
    # com login, o autor é o usuário da sessão (o "actor" do corpo não vale: não dá para assinar por outro)
    assert body["clip"]["reviewed_by"] == "admin"

    with session_scope(env["url"]) as s:
        c = s.get(Clip, cid)
        assert c.status == "approved" and c.reviewed_at is not None
        ev = s.scalars(select(AuditEvent).where(AuditEvent.entity_type == "clip", AuditEvent.entity_id == str(cid))
                       .order_by(AuditEvent.id)).all()
    assert [e.action for e in ev] == ["clip.rejected", "clip.approved"]
    assert ev[0].actor == "admin" and ev[0].details["reason"] == "fora de contexto"
    assert ev[1].details["previous_status"] == "rejected" and ev[1].details["published"] is False
    assert len(client.get(f"/api/clips/{cid}/audit").json()["events"]) == 2

    assert client.post("/api/clips/9999/approve", json={}).status_code == 404
    old = _seed_clip(env["url"], status="superseded")
    assert client.post(f"/api/clips/{old}/approve", json={}).status_code == 409
    # lista padrão esconde substituídos
    listed = client.get("/api/clips").json()["clips"]
    assert [c["id"] for c in listed] == [cid]
    assert listed[0]["components"]["rubric"]["clarity"] == 5 and listed[0]["judge"]["verdict"] == "manter"
    assert listed[0]["has_render"] is False


def test_post_requires_json_and_same_origin(client, env):
    cid = _seed_clip(env["url"])
    r = client.post(f"/api/clips/{cid}/approve", content='{"actor":"x"}', headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
    r = client.post(f"/api/clips/{cid}/approve", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    r = client.post(f"/api/clips/{cid}/approve", json={}, headers={"Origin": "http://testserver"})
    assert r.status_code == 200
    with session_scope(env["url"]) as s:
        assert s.get(Clip, cid).status == "approved"


def test_unknown_host_rejected(client):
    assert client.get("/api/overview", headers={"Host": "evil.example"}).status_code == 400


# --------------------------------------------------------------------------- arquivos
def test_path_traversal_blocked(client, env):
    secret = env["tmp"] / "segredo.txt"
    secret.write_text("não pode vazar", encoding="utf-8")
    cid = _seed_clip(env["url"], render_path=str(secret), thumb_path=str(env["data"] / ".." / "segredo.txt"))
    assert client.get(f"/media/clip/{cid}/video").status_code == 404
    assert client.get(f"/media/clip/{cid}/thumb").status_code == 404
    c = client.get("/api/clips").json()["clips"][0]
    assert c["has_render"] is False and c["has_thumb"] is False and c["video_url"] is None
    assert client.get("/media/clip/99999/video").status_code == 404
    # diretório dentro do data_dir também não é servido
    d = _seed_clip(env["url"], render_path=str(env["data"]))
    assert client.get(f"/media/clip/{d}/video").status_code == 404


def test_range_request_inside_data_dir(client, env):
    f = env["data"] / "renders" / "c1.mp4"
    f.parent.mkdir()
    payload = bytes(range(256)) * 4
    f.write_bytes(payload)
    thumb = env["data"] / "renders" / "c1.jpg"
    thumb.write_bytes(b"\xff\xd8\xff fake")
    cid = _seed_clip(env["url"], render_path=str(f), thumb_path=str(thumb), status="rendered")
    r = client.get(f"/media/clip/{cid}/video", headers={"Range": "bytes=100-199"})
    assert r.status_code == 206
    assert r.content == payload[100:200]
    assert r.headers["content-range"] == f"bytes 100-199/{len(payload)}"
    assert r.headers["content-type"] == "video/mp4"
    full = client.get(f"/media/clip/{cid}/video")
    assert full.status_code == 200 and full.content == payload
    t = client.get(f"/media/clip/{cid}/thumb")
    assert t.status_code == 200 and t.headers["content-type"] == "image/jpeg"
    c = client.get("/api/clips").json()["clips"][0]
    assert c["has_render"] and c["video_url"] == f"/media/clip/{cid}/video?v=0"


# --------------------------------------------------------------------------- SPA
def test_index_and_static_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Publicação externa desativada nesta fase" in r.text
    js = client.get("/static/app.js")
    assert js.status_code == 200 and "textContent" in js.text
    assert ".innerHTML" not in js.text  # dado não confiável nunca vai para innerHTML
    assert client.get("/static/style.css").status_code == 200


def test_media_and_jobs_endpoints(client, env):
    cid = _seed_clip(env["url"])
    with session_scope(env["url"]) as s:
        from cortes import jobs as jobq
        jobq.enqueue(s, "noop", {"x": 1})
    m = client.get("/api/media").json()["media"]
    assert m[0]["clips"] == {"selected": 1}
    det = client.get(f"/api/media/{m[0]['id']}").json()
    assert det["clip_list"][0]["id"] == cid and det["analyses"] == []
    assert client.get("/api/media/999").status_code == 404
    j = client.get("/api/jobs").json()
    assert j["jobs"][0]["kind"] == "noop" and j["by_status"] == {"queued": 1}
    assert client.get("/api/jobs?status=done").json()["jobs"] == []


def test_review_feeds_source_quality_once_per_transition(client, env):
    with session_scope(env["url"]) as s:
        src = Source(external_id="UCq", name="Fonte", discovered_via="search", monitored=True)
        s.add(src)
        s.flush()
        s.add(MediaAsset(sha256="e" * 64, path="y.mp4", origin="license", source_id=src.id, title="M"))
        sid = src.id
    cid = _seed_clip(env["url"])
    client.post(f"/api/clips/{cid}/approve", json={"actor": "a"})
    with session_scope(env["url"]) as s:
        q1, n1 = s.get(Source, sid).quality, s.get(Source, sid).quality_n
    assert q1 is not None and q1 >= 99 and n1 >= 1
    client.post(f"/api/clips/{cid}/approve", json={"actor": "a"})       # repetir não conta de novo
    with session_scope(env["url"]) as s:
        assert s.get(Source, sid).quality_n == n1
    client.post(f"/api/clips/{cid}/reject", json={"reason": "ruim", "actor": "a"})
    with session_scope(env["url"]) as s:
        assert s.get(Source, sid).quality < q1
