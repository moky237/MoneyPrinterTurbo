"""Testes da operação pelo painel: login, licenças, edição de corte, fila de publicação, alertas, revogação,
parceiros, indicador externo, limpeza e proteção de logs. Rede externa: só httpx.MockTransport (dublê de teste,
nunca apresentado como integração real)."""
from __future__ import annotations

import base64
import json
import logging
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from cortes.api import create_app
from cortes.clock import utcnow
from cortes.db import session_scope
from cortes.models import (Alert, AuditEvent, Channel, ChannelAccount, Clip, ExternalSignal, License, MediaAsset,
                           PartnerLead, Publication, Source, Transcript, Video, VideoSnapshot)
from tests.test_api import ADMIN, env, login_client, setup_code  # noqa: F401  (fixture env)


@pytest.fixture
def admin(env):  # noqa: F811
    return login_client()


def _world(env, *, consent=True, monetization=False, rendered=True, status="approved"):
    """Fonte CC BY com licença completa, mídia com transcrição, um corte renderizado e um canal."""
    data = env["data"]
    words = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in
             enumerate("Olá pessoal. Hoje eu vou contar uma história incrível. Foi assim que tudo começou.".split())]
    words += [{"w": "fim.", "s": 40.0, "e": 40.4}]
    tpath = data / "t.json"
    tpath.write_text(json.dumps({"segments": [{"words": words}]}), encoding="utf-8")
    render = data / "renders" / "c.mp4"
    render.parent.mkdir(parents=True, exist_ok=True)
    render.write_bytes(b"\x00" * 100)
    with session_scope(env["url"]) as s:
        src = Source(platform="commons", external_id="tvbrasil", name="TV Brasil", niche="educação")
        s.add(src); s.flush()
        lic = License(source_id=src.id, license_type="cc_by", allow_reuse=True, allow_monetization=monetization,
                      allowed_platforms=["*"], allowed_channel_ids=["*"], attribution_text="TV Brasil/EBC, CC BY 3.0",
                      evidence="página", evidence_sha256="a" * 64, people_consent=consent)
        s.add(lic); s.flush()
        v = Video(platform="commons", external_id="file:1", source_id=src.id, title="Entrevista", status="acquired")
        s.add(v); s.flush()
        m = MediaAsset(sha256="b" * 64, path=str(data / "m.mp4"), origin="license", source_id=src.id,
                       license_id=lic.id, video_id=v.id, title="Entrevista", duration_s=60.0)
        s.add(m); s.flush()
        s.add(Transcript(media_id=m.id, model="fake", path=str(tpath), words=len(words)))
        ch = Channel(slug="canal-a", name="Canal A", settings={}, max_publications_per_day=3)
        s.add(ch); s.flush()
        s.add(ChannelAccount(channel_id=ch.id, platform="tiktok", upload_post_profile="perfil_a"))
        c = Clip(media_id=m.id, start_s=0.0, end_s=7.4, title="Uma história incrível", hook="Começou assim",
                 status=status, channel_id=ch.id, render_path=str(render) if rendered else "",
                 render_info={"output_duration_s": 7.0, "version": 1}, description="Descrição", hashtags=["historia"])
        s.add(c); s.flush()
        return {"src": src.id, "lic": lic.id, "media": m.id, "clip": c.id, "channel": ch.id}


# --------------------------------------------------------------------------- login
def test_auth_required_setup_login_and_csrf(env):  # noqa: F811
    c = TestClient(create_app())
    assert c.get("/api/overview").status_code == 401
    st = c.get("/api/auth/state").json()
    assert st["has_users"] is False and st["can_setup"] is True
    code = setup_code(c)
    assert c.post("/api/auth/setup", json={**ADMIN, "setup_code": "errado"}).status_code == 403   # sem o código
    assert c.post("/api/auth/setup", json={"username": "admin", "password": "fraca", "setup_code": code}
                  ).status_code == 422
    r = c.post("/api/auth/setup", json={**ADMIN, "setup_code": code})
    assert r.status_code == 200
    csrf = r.json()["csrf"]
    assert c.get("/api/overview").status_code == 200
    assert c.post("/api/auth/setup", json={**ADMIN, "setup_code": code}).status_code == 409   # só uma vez
    from cortes.api.auth import setup_token_path
    assert not setup_token_path().exists()                                   # código de uso único apagado
    cid = _seed_one_clip(env)
    assert c.post(f"/api/clips/{cid}/approve", json={}).status_code == 403   # sem token CSRF
    assert c.post(f"/api/clips/{cid}/approve", json={}, headers={"X-CSRF-Token": csrf}).status_code == 200
    c.post("/api/auth/logout", json={}, headers={"X-CSRF-Token": csrf})
    assert c.get("/api/overview").status_code == 401


def _seed_one_clip(env) -> int:  # noqa: F811
    from tests.test_api import _seed_clip
    return _seed_clip(env["url"])


def test_login_lockout_and_roles(env, admin):  # noqa: F811
    assert admin.post("/api/users", json={"username": "rev", "password": "Revisor12345", "role": "reviewer"}
                      ).status_code == 200
    c = TestClient(create_app())
    for _ in range(5):
        assert c.post("/api/auth/login", json={"username": "rev", "password": "errada"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "rev", "password": "Revisor12345"}).status_code == 429
    from cortes.api import auth
    auth._fails.clear()
    rev = login_client(creds={"username": "rev", "password": "Revisor12345"}, setup=False)
    # revisor aprova corte, mas não cadastra licença nem canal
    assert rev.post("/api/channels", json={"slug": "x", "name": "X"}).status_code == 403
    cid = _seed_one_clip(env)
    assert rev.post(f"/api/clips/{cid}/approve", json={}).status_code == 200
    with session_scope(env["url"]) as s:
        assert s.get(Clip, cid).reviewed_by == "rev"


# --------------------------------------------------------------------------- fontes e licenças
def test_license_with_evidence_file_and_revocation(env, admin):  # noqa: F811
    sid = admin.post("/api/sources", json={"platform": "commons", "external_id": "x1", "name": "Fonte"}).json()["id"]
    ev = base64.b64encode(b"<html>CC BY 3.0</html>").decode()
    r = admin.post("/api/licenses", json={"source_id": sid, "license_type": "cc_by", "allowed_platforms": ["*"],
                                          "allowed_channel_ids": ["*"], "attribution_text": "Autor, CC BY",
                                          "evidence_file_name": "pagina.html", "evidence_file_b64": ev,
                                          "valid_until": "2030-01-31"})
    assert r.status_code == 200, r.text
    lic = r.json()
    assert len(lic["evidence_sha256"]) == 64 and (env["data"] / "evidence" / f"{lic['evidence_sha256']}.html").exists()
    bad = admin.post("/api/licenses", json={"source_id": sid, "license_type": "cc_by", "evidence_file_name": "x.exe",
                                            "evidence_file_b64": ev})
    assert bad.status_code == 422
    assert admin.post(f"/api/licenses/{lic['id']}/revoke", json={"reason": "pedido do autor"}).status_code == 200
    assert admin.post(f"/api/licenses/{lic['id']}/revoke", json={"reason": "de novo"}).status_code == 409


# --------------------------------------------------------------------------- edição
def test_edit_bounds_snap_text_captions(env, admin):  # noqa: F811
    w = _world(env, status="rendered")
    r = admin.patch(f"/api/clips/{w['clip']}/bounds", json={"start_s": 0.2, "end_s": 3.3})
    assert r.status_code == 422          # menos de 5 s
    r = admin.patch(f"/api/clips/{w['clip']}/bounds", json={"start_s": 0.7, "end_s": 6.6})
    assert r.status_code == 200, r.text
    b = r.json()
    # encosta nas palavras: entra a palavra cujo MEIO está dentro ("pessoal." 0,5–0,9 tem meio 0,7)
    assert b["start_s"] == 0.5 and b["end_s"] == 6.4 and b["snapped"]
    det = admin.get(f"/api/clips/{w['clip']}").json()
    assert det["edits"]["dirty"] and det["edits"]["manual_bounds"]
    assert admin.post(f"/api/clips/{w['clip']}/approve", json={}).status_code == 409  # mudou: renderizar antes
    r = admin.patch(f"/api/clips/{w['clip']}/text", json={"title": "Novo título", "hashtags": ["#Cortes", "cortes",
                                                                                               "a b!"]})
    assert r.json()["changed"] == ["hashtags", "title"]
    with session_scope(env["url"]) as s:
        assert s.get(Clip, w["clip"]).hashtags == ["Cortes", "ab"]
    r = admin.put(f"/api/clips/{w['clip']}/captions", json={"fixes": [{"s": 1.0, "from": "pessoal.", "to": "galera."}],
                                                            "style": "verde-forte"})
    assert r.status_code == 200 and r.json()["style"] == "verde-forte"
    assert admin.put(f"/api/clips/{w['clip']}/captions", json={"fixes": [], "style": "inexistente"}).status_code == 422
    with session_scope(env["url"]) as s:
        acts = [e.action for e in s.scalars(select(AuditEvent).where(AuditEvent.entity_id == str(w["clip"])))]
    assert {"clip.bounds_edited", "clip.text_edited", "clip.captions_edited"} <= set(acts)


def test_caption_fixes_and_styles_unit():
    from cortes.edit.captions import PRESETS, apply_fixes, build_ass, style_for
    words = [{"w": "mae", "s": 10.0, "e": 10.3}, {"w": "chegou", "s": 10.4, "e": 10.8}]
    out, n = apply_fixes(words, [{"s": 10.05, "from": "mãe", "to": "Mãe"}, {"s": 10.4, "from": "chegou", "to": ""}])
    assert n == 2 and [w["w"] for w in out] == ["Mãe"]
    st, name = style_for({"caption": {"preset": "caixa-preta", "y": 5000}}, {"style": None})
    assert name == "caixa-preta" and st.box and st.y <= 1920 - 672 - 100   # y preso na área segura
    assert ",3," in build_ass(out, 2.0, st=st).split("Style: Cap,")[1].split("\n")[0]
    st2, name2 = style_for({"caption": {"preset": "caixa-preta"}}, {"style": "verde-forte"})
    assert name2 == "verde-forte" and set(PRESETS) >= {"destaque-amarelo", "branco-limpo"}


def test_render_request_is_idempotent(env, admin):  # noqa: F811
    w = _world(env, status="rendered")
    a = admin.post(f"/api/clips/{w['clip']}/render", json={}).json()
    b = admin.post(f"/api/clips/{w['clip']}/render", json={}).json()
    assert a["created"] and not b["created"] and a["job_id"] == b["job_id"]


# --------------------------------------------------------------------------- publicação
def test_publish_simulated_by_default(env, admin, monkeypatch):  # noqa: F811
    monkeypatch.delenv("CORTES_PUBLISH_ENABLED", raising=False)
    w = _world(env)
    r = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    assert r.status_code == 200, r.text
    p = r.json()["publications"][0]
    assert p["status"] == "scheduled" and "Crédito: TV Brasil/EBC, CC BY 3.0" in p["title"] and "#historia" in p["title"]
    # idempotente: pedir de novo não cria outra
    again = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    assert again.json()["publications"][0]["id"] == p["id"]
    from cortes.publishing.queue import send_one

    class Boom:   # nenhuma chamada de rede pode acontecer no modo simulado
        key = "x"
        def upload(self, **kw):
            raise AssertionError("não deveria enviar")
    with session_scope(env["url"]) as s:
        pub = s.get(Publication, p["id"])
        assert send_one(s, pub, client=Boom()) == "simulated"
        assert "Seria enviado" in pub.history[-1]["detail"] and pub.request_id


def test_publish_real_path_with_mock_transport(env, admin, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORTES_PUBLISH_ENABLED", "1")
    monkeypatch.setenv("CORTES_UPLOADPOST_API_KEY", "chave-de-teste-123456")
    w = _world(env)
    with session_scope(env["url"]) as s:
        ch = s.get(Channel, w["channel"]); ch.settings = {"publish_enabled": True}
    admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"] = req.headers.get("authorization")
        seen["url"] = str(req.url)
        seen["body"] = req.content
        return httpx.Response(200, json={"success": True, "results": {"tiktok": {"success": True,
                                                                                "url": "https://t/1"}}})
    from cortes.publishing.queue import send_one
    from cortes.publishing.uploadpost import UploadPostClient
    with session_scope(env["url"]) as s:
        pub = s.scalar(select(Publication))
        st = send_one(s, pub, client=UploadPostClient(http=httpx.Client(transport=httpx.MockTransport(handler))))
        assert st == "done" and pub.post_url == "https://t/1"
        assert b"request_id" in seen["body"] and pub.request_id.encode() in seen["body"]
    assert seen["auth"] == "Apikey chave-de-teste-123456" and "chave" not in seen["url"]


def test_publish_rights_blocked_and_uncertain_never_resent(env, admin, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORTES_PUBLISH_ENABLED", "1")
    monkeypatch.setenv("CORTES_UPLOADPOST_API_KEY", "k" * 20)
    w = _world(env, consent=False)
    with session_scope(env["url"]) as s:
        s.get(Channel, w["channel"]).settings = {"publish_enabled": True}
    p = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]}
                   ).json()["publications"][0]
    assert p["status"] == "blocked" and any("consentimento" in r for r in p["rights"]["reasons"])
    # com consentimento: resposta perdida -> incerto; reconcile sem sinal não reenvia antes da espera
    with session_scope(env["url"]) as s:
        s.get(License, w["lic"]).people_consent = True
    p = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]}
                   ).json()["publications"][0]
    assert p["status"] == "scheduled"
    from cortes.publishing.queue import reconcile, send_one
    from cortes.publishing.uploadpost import UploadPostClient

    def timeout(req):
        raise httpx.ReadTimeout("t", request=req)
    with session_scope(env["url"]) as s:
        pub = s.get(Publication, p["id"])
        assert send_one(s, pub, client=UploadPostClient(http=httpx.Client(transport=httpx.MockTransport(timeout)))
                        ) == "uncertain"
    calls = []

    def status_empty(req):
        calls.append(req.url.path)
        if req.url.path.endswith("/history"):
            return httpx.Response(200, json={"history": []})
        return httpx.Response(200, json={"status": "unknown", "results": []})
    cl = UploadPostClient(http=httpx.Client(transport=httpx.MockTransport(status_empty)))
    with session_scope(env["url"]) as s:
        out = reconcile(s, cl, now=utcnow() + timedelta(hours=1))
        assert s.get(Publication, p["id"]).status == "uncertain" and out["retry"] == 0
        out = reconcile(s, cl, now=utcnow() + timedelta(hours=7))
        # sem sinal depois da espera: NÃO volta para a fila sozinho; pede conferência humana (alerta)
        assert s.get(Publication, p["id"]).status == "uncertain" and out["needs_confirmation"] == 1
        assert out["retry"] == 0 and s.scalar(select(Alert).where(Alert.kind == "publication_uncertain"))
        reconcile(s, cl, now=utcnow() + timedelta(hours=14))
        assert len(s.scalars(select(Alert).where(Alert.kind == "publication_uncertain")).all()) == 1   # 1 alerta
    assert not any(c.endswith("/api/upload") for c in calls)   # a conferência nunca reenvia
    # reagendar sem conferir é recusado; o humano confirma que não saiu -> volta para a fila
    with session_scope(env["url"]) as s:
        s.get(Publication, p["id"]).status = "gave_up"
    r = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    assert r.status_code in (409, 422) and "confirme" in r.text
    r = admin.post(f"/api/publications/{p['id']}/confirm", json={"published": False, "note": "conferido no app"})
    assert r.status_code == 200 and r.json()["status"] == "failed"
    with session_scope(env["url"]) as s:
        pub = s.get(Publication, p["id"])
        assert not pub.maybe_live and pub.request_id == ""


def test_copyright_error_pauses_channel(env, admin, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORTES_PUBLISH_ENABLED", "1")
    monkeypatch.setenv("CORTES_UPLOADPOST_API_KEY", "k" * 20)
    w = _world(env)
    with session_scope(env["url"]) as s:
        s.get(Channel, w["channel"]).settings = {"publish_enabled": True}
    admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    from cortes.publishing.queue import send_one
    from cortes.publishing.uploadpost import UploadPostClient

    def claim(req):
        return httpx.Response(200, json={"success": False, "results": {"tiktok": {
            "success": False, "error": "Video removed: copyright infringement"}}})
    with session_scope(env["url"]) as s:
        pub = s.scalar(select(Publication))
        send_one(s, pub, client=UploadPostClient(http=httpx.Client(transport=httpx.MockTransport(claim))))
        ch = s.get(Channel, w["channel"])
        assert pub.status == "blocked" and ch.paused
        assert s.scalar(select(Alert).where(Alert.kind == "copyright")).severity == "crit"
    # despausar exige motivo
    assert admin.patch(f"/api/channels/{w['channel']}", json={"unpause_reason": " "}).status_code == 422
    assert admin.patch(f"/api/channels/{w['channel']}", json={"unpause_reason": "contestação aceita"}
                       ).json()["paused"] is False


def test_revocation_cancels_queue_and_alerts_published(env, admin, monkeypatch):  # noqa: F811
    monkeypatch.delenv("CORTES_PUBLISH_ENABLED", raising=False)
    w = _world(env)
    admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok",
                                                                                                "instagram"]})
    with session_scope(env["url"]) as s:
        s.scalar(select(Publication).where(Publication.platform == "instagram")).status = "done"
    r = admin.post(f"/api/licenses/{w['lic']}/revoke", json={"reason": "autor pediu"}).json()
    assert r["cancelled"] == 1 and len(r["published"]) == 1
    al = admin.get("/api/alerts").json()["alerts"]
    assert al[0]["kind"] == "license_revoked" and al[0]["severity"] == "crit"


def test_publication_limits(env, monkeypatch):  # noqa: F811
    monkeypatch.delenv("CORTES_PUBLISH_ENABLED", raising=False)
    from cortes.publishing.queue import _limits_problem
    w = _world(env)
    with session_scope(env["url"]) as s:
        ch = s.get(Channel, w["channel"])
        ch.max_publications_per_day = 1
        s.add(Publication(clip_id=w["clip"], channel_id=ch.id, platform="youtube", status="simulated",
                          sent_at=utcnow()))
        p = Publication(clip_id=w["clip"], channel_id=ch.id, platform="tiktok", status="scheduled")
        s.add(p); s.flush()
        assert _limits_problem(s, p, ch, utcnow(), real=False) is None      # outra rede não conta
        p2 = Publication(clip_id=w["clip"] + 0, channel_id=ch.id, platform="youtube", status="scheduled")
        assert "limite diário" in _limits_problem(s, p2, ch, utcnow(), real=False)


# --------------------------------------------------------------------------- parceiros e indicador externo
def test_partners_facts_without_score(env, admin):  # noqa: F811
    now = utcnow()
    with session_scope(env["url"]) as s:
        src = Source(external_id="UCp", name="Papo Reto Podcast", profiled_at=now,
                     profile={"subscribers": 42000, "video_count": 300})
        s.add(src); s.flush()
        for i in range(5):
            v = Video(external_id=f"p{i}", source_id=src.id, title=f"Papo Reto #{i} entrevista", duration_s=3600,
                      published_at=now - timedelta(days=i + 1))
            s.add(v); s.flush()
            s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=1000, likes=50, comments=7))
    from cortes.partners import refresh
    with session_scope(env["url"]) as s:
        assert refresh(s)["new"] == 1
    d = admin.get("/api/partners?flags=podcast,longos_frequentes").json()
    p = d["partners"][0]
    assert {"podcast", "longos_frequentes", "pequeno_medio", "ativo", "sem_cortes"} <= set(p["flags"])
    assert "score" not in p and p["facts"]["long_30d"] == 5 and p["facts"]["comments_recent_total"] == 35
    assert admin.patch(f"/api/partners/{p['id']}", json={"status": "shortlisted", "notes": "boa"}).status_code == 200
    # fatos expiram em 30 dias; status fica
    from cortes.partners import purge_facts
    with session_scope(env["url"]) as s:
        assert purge_facts(s, now=now + timedelta(days=31)) == 1
        lead = s.scalar(select(PartnerLead))
        assert lead.facts == {} and lead.status == "shortlisted"


def test_external_indicator_rising_and_separate_from_youtube(env, admin):  # noqa: F811
    from cortes.trends import external
    rss = ('<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss"><channel>'
           '<item><title>carnaval 2027</title><ht:approx_traffic>1000+</ht:approx_traffic></item>'
           '<item><title>gol linhas aereas</title><ht:approx_traffic>200+</ht:approx_traffic></item>'
           '</channel></rss>')

    def handler(req):
        assert "youtube" not in str(req.url)
        if "trends.google" in str(req.url):
            return httpx.Response(200, text=rss)
        if "marketingtools" in str(req.url):
            return httpx.Response(200, json={"feed": {"results": [{"name": "NerdCast", "url": "https://p/1"}]}})
        return httpx.Response(403, text="robot policy")
    http = httpx.Client(transport=httpx.MockTransport(handler))
    with session_scope(env["url"]) as s:
        old = utcnow() - timedelta(days=2)
        s.add(ExternalSignal(source="gtrends", key="carnaval 2027", label="carnaval 2027", value=100, taken_at=old))
        out = external.collect(s, http)
        assert out["gtrends"] == 2 and out["apple_podcasts"] == 1 and out["wikipedia"].startswith("erro")
        top = external.rising(s)
    carn = next(t for t in top if t["key"] == "carnaval 2027")
    assert carn["momentum"] == 10.0 and not carn["new"]
    d = admin.get("/api/trends/external").json()
    assert "Não é do YouTube" in d["label"] and d["items"]


# --------------------------------------------------------------------------- disco e logs
def test_cleanup_only_inside_data_dir(env, admin):  # noqa: F811
    w = _world(env, status="rejected")
    outside = env["tmp"] / "fora.mp4"
    outside.write_bytes(b"x")
    with session_scope(env["url"]) as s:
        c = s.get(Clip, w["clip"])
        c.reviewed_at = utcnow() - timedelta(days=30)
        c.thumb_path = str(outside)
    dry = admin.post("/api/storage/cleanup", json={"dry_run": True}).json()
    assert dry["rejected_renders"] == 1 and outside.exists()
    real = admin.post("/api/storage/cleanup", json={"dry_run": False}).json()
    assert real["rejected_renders"] == 1 and outside.exists()    # fora do data_dir nunca é apagado
    assert not (env["data"] / "renders" / "c.mp4").exists()


def test_log_redaction(caplog, monkeypatch):
    from cortes.logsafe import RedactFilter, redact
    monkeypatch.setenv("CORTES_YOUTUBE_API_KEY", "segredo-muito-especifico-123")
    s = redact("GET https://x/v3/videos?id=1&key=AIzaSyA1234567890abcdefghijklmnop Authorization: Apikey abc123456 "
               "rtsp://cam:senha123@10.0.0.1 valor segredo-muito-especifico-123 token=xyz987654")
    assert "AIza" not in s and "abc123456" not in s and "senha123" not in s and "segredo-muito" not in s
    assert "xyz987654" not in s
    log = logging.getLogger("t.redact")
    h = logging.StreamHandler()
    h.addFilter(RedactFilter())
    log.addHandler(h)
    rec = log.makeRecord("t", logging.INFO, __file__, 1, "chave %s", ("sk-abcdefghijklmnop1234",), None)
    RedactFilter().filter(rec)
    assert "sk-abc" not in rec.getMessage()


def test_router_skips_missing_keys_blocks_production_model_and_caps(env, monkeypatch):  # noqa: F811
    from cortes.llm.base import LLMError, LLMRequest
    from cortes.llm.router import LLMRouter
    monkeypatch.delenv("CORTES_GROQ_API_KEY", raising=False)
    monkeypatch.setenv("CORTES_LLM_MAIN", "gemini:gemini-3.5-flash,groq:openai/gpt-oss-120b,gemini:gemini-3.1-flash-lite")
    with session_scope(env["url"]) as s:
        r = LLMRouter(s)
        names = [(p.name, p.model) for p in r.providers("main")]
        assert names == [("gemini", "gemini-3.1-flash-lite")]   # 3.5-flash bloqueado; groq sem chave
        r.local_only = True
        with pytest.raises(LLMError):
            r.providers("main")

    class P:
        name, model, max_in, day_cap = "groq", "m", 100, 0
    with session_scope(env["url"]) as s:
        with pytest.raises(LLMError) as e:
            LLMRouter(s)._provider_limits(P(), LLMRequest(system="", prompt="x" * 1000))
        assert e.value.status == 413


def test_singleton_lock(env):  # noqa: F811
    from cortes.singleton import SingleInstance
    with SingleInstance("t", env["data"]) as a:
        assert a
        with SingleInstance("t", env["data"]) as b:
            assert not b


# --------------------------------------------------------------------------- revisão de segurança (sessão 4)
class _Ctx:
    def __init__(self, payload):
        self.payload = payload

    def check(self):
        pass


def _two_tiktok_pubs(env, admin, monkeypatch):
    """Duas publicações tiktok vencidas (canais diferentes, mesmo corte), publicação real ligada (dublê HTTP)."""
    monkeypatch.setenv("CORTES_PUBLISH_ENABLED", "1")
    monkeypatch.setenv("CORTES_UPLOADPOST_API_KEY", "k" * 20)
    w = _world(env)
    with session_scope(env["url"]) as s:
        s.get(Channel, w["channel"]).settings = {"publish_enabled": True}
        ch2 = Channel(slug="canal-b", name="Canal B", settings={"publish_enabled": True}, max_publications_per_day=3)
        s.add(ch2); s.flush()
        s.add(ChannelAccount(channel_id=ch2.id, platform="tiktok", upload_post_profile="perfil_b"))
        w["channel2"] = ch2.id
    ids = []
    for ch in (w["channel"], w["channel2"]):
        r = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": ch, "platforms": ["tiktok"]})
        ids.append(r.json()["publications"][0]["id"])
    return w, ids


def _patch_client(monkeypatch, handler):
    from cortes.publishing import queue
    from cortes.publishing.uploadpost import UploadPostClient
    monkeypatch.setattr(queue, "UploadPostClient",
                        lambda *a, **k: UploadPostClient(http=httpx.Client(transport=httpx.MockTransport(handler))))


@pytest.mark.parametrize("action", ["cancel", "copyright"])
def test_cancel_or_pause_during_batch_stops_next_send(env, admin, monkeypatch, action):  # noqa: F811
    """Achado 1: cancelar/pausar enquanto o lote envia o 1º item impede o 2º (antes: o 2º saía mesmo assim)."""
    from cortes.publishing.queue import publish_platform
    w, (p1, p2) = _two_tiktok_pubs(env, admin, monkeypatch)
    uploads = []

    def handler(req):
        uploads.append(req.content)
        if len(uploads) == 1:      # o painel age enquanto o 1º upload está em andamento
            if action == "cancel":
                assert admin.post(f"/api/publications/{p2}/cancel", json={}).status_code == 200
            else:
                assert admin.post(f"/api/channels/{w['channel2']}/copyright",
                                  json={"text": "reivindicação recebida"}).status_code == 200
        return httpx.Response(200, json={"success": True, "results": {"tiktok": {"success": True, "url": "u"}}})
    _patch_client(monkeypatch, handler)
    out = publish_platform(_Ctx({"platform": "tiktok"}))
    assert len(uploads) == 1 and out["sent"] == 1
    with session_scope(env["url"]) as s:
        assert s.get(Publication, p2).status == ("cancelled" if action == "cancel" else "blocked")


def test_claim_is_atomic_and_publisher_lock(env, admin, monkeypatch):  # noqa: F811
    """Achado 2: duas sessões (dois workers) não reivindicam a mesma linha; e um publicador por vez."""
    from cortes.publishing.queue import _claim, publish_platform
    from cortes.singleton import SingleInstance
    w, (p1, _) = _two_tiktok_pubs(env, admin, monkeypatch)
    with session_scope(env["url"]) as a, session_scope(env["url"]) as b:
        pa, pb = a.get(Publication, p1), b.get(Publication, p1)
        assert _claim(a, pa) == "scheduled"
        assert _claim(b, pb) is None
    _patch_client(monkeypatch, lambda req: (_ for _ in ()).throw(AssertionError("não deveria enviar")))
    with SingleInstance("publisher") as got:
        assert got
        assert publish_platform(_Ctx({"platform": "tiktok"}))["busy"]


def test_status_errors_are_no_signal(env):  # noqa: F811
    """Achado 3: 5xx/429/401 na consulta de status não é "não saiu"."""
    from cortes.publishing.uploadpost import UploadPostClient
    for code, expect in ((500, None), (429, None), (401, None), (404, {"not_found": True})):
        cl = UploadPostClient(key="k" * 20, http=httpx.Client(transport=httpx.MockTransport(
            lambda req, c=code: httpx.Response(c, json={}))))
        assert cl.status("abc") == expect


def test_claim_never_reached_post_returns_to_queue(env, admin, monkeypatch):  # noqa: F811
    from cortes.publishing.queue import _claim, reconcile
    from cortes.publishing.uploadpost import UploadPostClient
    w, (p1, _) = _two_tiktok_pubs(env, admin, monkeypatch)
    with session_scope(env["url"]) as s:
        assert _claim(s, s.get(Publication, p1)) == "scheduled"     # processo "cai" aqui
    with session_scope(env["url"]) as s:
        out = reconcile(s, UploadPostClient(key=""), now=utcnow() + timedelta(minutes=20))
        assert out["retry"] == 1 and s.get(Publication, p1).status == "failed"


def test_limit_per_source_video_per_day(env, monkeypatch):  # noqa: F811
    """2026-12-25: 8 cortes seguidos da mesma entrevista no canal ficaram repetitivos."""
    from cortes.publishing.queue import _limits_problem
    monkeypatch.setenv("CORTES_PUB_MAX_PER_VIDEO_DAY", "1")
    w = _world(env)
    with session_scope(env["url"]) as s:
        ch = s.get(Channel, w["channel"]); ch.max_publications_per_day = 30
        c1 = s.get(Clip, w["clip"])
        c2 = Clip(media_id=c1.media_id, start_s=100, end_s=130, title="outro corte do mesmo vídeo")
        s.add(c2); s.flush()
        s.add(Publication(clip_id=c1.id, channel_id=ch.id, platform="youtube", status="done", sent_at=utcnow()))
        s.flush()
        p2 = Publication(clip_id=c2.id, channel_id=ch.id, platform="youtube", status="scheduled")
        assert "mesmo vídeo de origem" in _limits_problem(s, p2, ch, utcnow(), real=False)
        p3 = Publication(clip_id=c2.id, channel_id=ch.id, platform="tiktok", status="scheduled")
        assert _limits_problem(s, p3, ch, utcnow(), real=False) is None     # outra rede não conta


def test_limits_count_sent_at_not_updated_at(env, monkeypatch):  # noqa: F811
    """Achado 10: mexer numa publicação antiga (conferência, histórico) não a conta como envio de hoje."""
    from cortes.publishing.queue import _limits_problem
    w = _world(env)
    with session_scope(env["url"]) as s:
        ch = s.get(Channel, w["channel"]); ch.max_publications_per_day = 1
        old = Publication(clip_id=w["clip"], channel_id=ch.id, platform="tiktok", status="done",
                          sent_at=utcnow() - timedelta(days=3))
        s.add(old); s.flush()
        old.history = [{"event": "tocado hoje"}]          # updated_at = agora
        new = Publication(clip_id=w["clip"], channel_id=ch.id, platform="tiktok", status="scheduled")
        assert _limits_problem(s, new, ch, utcnow(), real=False) is None


def test_reviewer_cannot_retry_jobs_or_analyze(env, admin):  # noqa: F811
    """Achado 4."""
    assert admin.post("/api/users", json={"username": "rev", "password": "Revisor12345", "role": "reviewer"}
                      ).status_code == 200
    rev = login_client(creds={"username": "rev", "password": "Revisor12345"}, setup=False)
    assert rev.post("/api/jobs/1/retry", json={}).status_code == 403
    assert rev.post("/api/jobs/1/cancel", json={}).status_code == 403
    assert rev.post("/api/media/1/analyze", json={}).status_code == 403
    assert rev.post("/api/media/1/analyze/", json={}).status_code in (403, 307, 404)


def test_panel_license_defaults_to_no_external_ai(env, admin):  # noqa: F811
    """Achado 5: pelo painel, a licença só libera IA externa se marcada."""
    with session_scope(env["url"]) as s:
        src = Source(platform="commons", external_id="x", name="X"); s.add(src)
        s.flush(); sid = src.id
    ev = base64.b64encode(b"<html>CC BY</html>").decode()
    r = admin.post("/api/licenses", json={"source_id": sid, "license_type": "cc_by", "evidence_file_name": "p.html",
                                          "evidence_file_b64": ev}).json()
    with session_scope(env["url"]) as s:
        assert s.get(License, r["id"]).allow_external_ai is False


def test_dummy_hash_same_cost_and_user_disable_drops_sessions(env, admin):  # noqa: F811
    """Achados 6 e 8."""
    from cortes.api import auth
    assert auth._dummy_hash().split("$")[1] == str(auth.ITERATIONS)
    admin.post("/api/users", json={"username": "rev2", "password": "Revisor12345", "role": "reviewer"})
    rev = login_client(creds={"username": "rev2", "password": "Revisor12345"}, setup=False)
    assert rev.get("/api/overview").status_code == 200
    uid = next(u["id"] for u in admin.get("/api/users").json()["users"] if u["username"] == "rev2")
    r = admin.patch(f"/api/users/{uid}", json={"disabled": True})
    assert r.status_code == 200 and r.json()["changed"]["sessions_dropped"] == 1
    assert rev.get("/api/overview").status_code == 401
    me = next(u["id"] for u in admin.get("/api/users").json()["users"] if u["username"] == ADMIN["username"])
    assert admin.patch(f"/api/users/{me}", json={"disabled": True}).status_code == 422   # não se desativa


def test_user_lockout_across_ips(env):  # noqa: F811
    """Achado 7: trocar de IP não dá tentativas infinitas ao mesmo usuário."""
    from cortes.api import auth
    auth._fails.clear()
    for i in range(auth.MAX_USER_FAILS):
        auth._fail("vitima", f"10.0.0.{i}")
    assert auth.locked("vitima", "10.9.9.9")
    auth._fails.clear()


def test_ingest_rejects_unc_and_absolute_paths(env, admin):  # noqa: F811
    """Achado 12: recusa antes de resolver (UNC contataria o servidor remoto)."""
    for bad in ("\\\\servidor\\pasta\\x.mp4", "//servidor/pasta/x.mp4", "C:/x.mp4", "../x.mp4", "/etc/passwd"):
        r = admin.post("/api/media/ingest", json={"path": bad, "source_id": 1})
        assert r.status_code == 422, (bad, r.text)


def test_text_edit_after_approval_requires_new_approval(env, admin):  # noqa: F811
    """Achado 9."""
    w = _world(env)
    r = admin.patch(f"/api/clips/{w['clip']}/text", json={"description": "outra descrição"})
    assert r.status_code == 200
    with session_scope(env["url"]) as s:
        assert s.get(Clip, w["clip"]).status == "rendered"
    r = admin.post(f"/api/clips/{w['clip']}/publish", json={"channel_id": w["channel"], "platforms": ["tiktok"]})
    assert r.status_code == 422      # só aprovado entra na fila


def test_job_and_publication_errors_are_redacted(env, admin, monkeypatch):  # noqa: F811
    """Achado 13."""
    w = _world(env)
    with session_scope(env["url"]) as s:
        s.add(Publication(clip_id=w["clip"], channel_id=w["channel"], platform="tiktok", status="failed",
                          last_error="falhou com Authorization: Apikey AIzaSyD-chave-secreta-123456789012345"))
    pubs = admin.get("/api/publications").json()
    txt = json.dumps(pubs)
    assert "AIzaSyD-chave-secreta" not in txt
