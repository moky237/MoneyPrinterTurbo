"""Rotas de OPERAÇÃO do painel: login, fontes e licenças, mídia, edição de cortes, render, publicação (fila),
alertas, parceiros, tendências externas, tarefas e disco. Objetivo: operar tudo sem terminal.

Toda escrita passa pelo middleware de app.py (sessão, CSRF, papel) e grava auditoria com o usuário da sessão.
Dado vindo de fora (títulos, transcrições, nomes de canal) volta como texto; o frontend usa textContent.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select, update

from .. import jobs
from ..clock import utcnow
from ..config import get_settings
from ..db import audit, session_scope
from ..models import (Alert, AuditEvent, Channel, ChannelAccount, Clip, Job, License, MediaAsset, PartnerLead,
                      Publication, Source, Transcript, User, Video)
from ..logsafe import redact
from . import auth

router = APIRouter()


def _actor(request: Request) -> str:
    u = getattr(request.state, "user", None)
    return (u or {}).get("username") or "painel"


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def _is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    if host in ("testclient", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


# =========================================================================== login
class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class NewUser(Credentials):
    role: str = "reviewer"


class SetupIn(Credentials):
    setup_code: str = Field(default="", max_length=64)


class UserPatch(BaseModel):
    role: str | None = None
    disabled: bool | None = None
    password: str | None = Field(default=None, max_length=200)


def _set_cookie(resp: JSONResponse, token: str, request: Request) -> None:
    resp.set_cookie(auth.COOKIE, token, httponly=True, samesite="strict", secure=request.url.scheme == "https",
                    max_age=int(auth.SESSION_TTL.total_seconds()), path="/")


@router.get("/api/auth/state")
def auth_state(request: Request) -> dict:
    from .app import auth_required
    with session_scope() as s:
        found = auth.resolve(s, request.cookies.get(auth.COOKIE))
        can_setup = not auth.has_users(s) and _is_loopback(request)
        if can_setup:
            auth.ensure_setup_token(s)
        return {"auth_required": auth_required(), "has_users": auth.has_users(s),
                "user": {"username": found[0].username, "role": found[0].role} if found else None,
                "csrf": found[1].csrf if found else None, "can_setup": can_setup,
                "setup_code_file": str(auth.setup_token_path()) if can_setup else None}


@router.post("/api/auth/setup")
def auth_setup(request: Request, body: SetupIn) -> JSONResponse:
    """Primeiro administrador. Só sem nenhum usuário, do próprio computador e com o código de uso único do arquivo."""
    if not _is_loopback(request):
        raise HTTPException(403, "o primeiro acesso só pode ser feito no próprio computador")
    with session_scope() as s:
        if auth.has_users(s):
            raise HTTPException(409, "já existe administrador; faça login")
        if not auth.check_setup_token(body.setup_code):
            audit(s, "auth.setup_bad_code", entity_type="user", entity_id=body.username[:64])
            s.commit()
            raise HTTPException(403, f"código de primeiro acesso incorreto (veja {auth.setup_token_path()})")
        try:
            u = auth.create_user(s, body.username, body.password, "admin")
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        audit(s, "user.created", entity_type="user", entity_id=u.id, actor=u.username, role="admin", via="setup")
        token, sess = auth.login(s, body.username, body.password, request.client.host if request.client else "")
        auth.setup_token_path().unlink(missing_ok=True)
        resp = JSONResponse({"ok": True, "user": {"username": u.username, "role": u.role}, "csrf": sess.csrf})
    _set_cookie(resp, token, request)
    return resp


@router.post("/api/auth/login")
def auth_login(request: Request, body: Credentials) -> JSONResponse:
    ip = request.client.host if request.client else ""
    with session_scope() as s:
        if auth.locked(body.username, ip):
            audit(s, "auth.locked", entity_type="user", entity_id=body.username[:64], actor=body.username[:64], ip=ip)
            raise HTTPException(429, "muitas tentativas; espere 5 minutos")
        got = auth.login(s, body.username, body.password, ip)
        if got is None:
            audit(s, "auth.failed", entity_type="user", entity_id=body.username[:64], actor=body.username[:64], ip=ip)
            s.commit()
            raise HTTPException(401, "usuário ou senha incorretos")
        token, sess = got
        u = s.get(User, sess.user_id)
        audit(s, "auth.login", entity_type="user", entity_id=u.id, actor=u.username, ip=ip)
        resp = JSONResponse({"ok": True, "user": {"username": u.username, "role": u.role}, "csrf": sess.csrf})
    _set_cookie(resp, token, request)
    return resp


@router.post("/api/auth/logout")
def auth_logout(request: Request) -> JSONResponse:
    with session_scope() as s:
        auth.logout(s, request.cookies.get(auth.COOKIE))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@router.get("/api/users")
def users_list() -> dict:
    with session_scope() as s:
        return {"users": [{"id": u.id, "username": u.username, "role": u.role, "disabled": u.disabled,
                           "last_login_at": _iso(u.last_login_at)} for u in s.scalars(select(User))]}


@router.post("/api/users")
def users_create(request: Request, body: NewUser) -> dict:
    with session_scope() as s:
        try:
            u = auth.create_user(s, body.username, body.password, body.role)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        audit(s, "user.created", entity_type="user", entity_id=u.id, actor=_actor(request), role=u.role)
        return {"ok": True, "id": u.id}


@router.patch("/api/users/{user_id}")
def users_patch(request: Request, user_id: int, body: UserPatch) -> dict:
    """Desativar, trocar papel ou redefinir a senha; derruba as sessões do usuário na hora."""
    me = (getattr(request.state, "user", None) or {}).get("username")
    with session_scope() as s:
        u = s.get(User, user_id)
        if u is None:
            raise HTTPException(404, "usuário não encontrado")
        if u.username == me and (body.disabled or (body.role and body.role != "admin")):
            raise HTTPException(422, "não dá para desativar nem rebaixar o próprio usuário")
        if (body.disabled or (body.role and body.role != "admin")) and u.role == "admin":
            admins = s.scalar(select(func.count(User.id)).where(User.role == "admin", User.disabled.is_(False))) or 0
            if admins <= 1:
                raise HTTPException(422, "precisa sobrar pelo menos um administrador ativo")
        try:
            changed = auth.update_user(s, u, role=body.role, disabled=body.disabled, password=body.password)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        audit(s, "user.updated", entity_type="user", entity_id=u.id, actor=_actor(request),
              **{k: v for k, v in changed.items() if k != "password"}, password_reset="password" in changed)
        return {"ok": True, "changed": {k: v for k, v in changed.items()}}


# =========================================================================== canais
class ChannelIn(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(min_length=1, max_length=200)
    niche: str = Field(default="", max_length=100)
    max_publications_per_day: int = Field(default=2, ge=1, le=20)


class ChannelPatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    niche: str | None = Field(default=None, max_length=100)
    caption_preset: str | None = None
    caption: dict | None = None
    publish_enabled: bool | None = None
    max_publications_per_day: int | None = Field(default=None, ge=1, le=20)
    unpause_reason: str | None = Field(default=None, max_length=500)
    youtube_privacy: str | None = Field(default=None, pattern=r"^(private|unlisted|public)$")


class AccountIn(BaseModel):
    platform: str = Field(pattern=r"^(youtube|tiktok|instagram|facebook)$")
    handle: str = Field(default="", max_length=200)
    upload_post_profile: str = Field(default="", max_length=200)
    active: bool = True


def _channel_dict(c: Channel) -> dict:
    st = c.settings or {}
    return {"id": c.id, "slug": c.slug, "name": c.name, "niche": c.niche, "mode": c.mode, "paused": c.paused,
            "paused_reason": c.paused_reason, "max_publications_per_day": c.max_publications_per_day,
            "caption": st.get("caption") or {}, "publish_enabled": bool(st.get("publish_enabled")),
            "youtube": st.get("youtube") or {},
            "accounts": [{"id": a.id, "platform": a.platform, "handle": a.handle,
                          "upload_post_profile": a.upload_post_profile, "active": a.active} for a in c.accounts]}


@router.get("/api/channels")
def channels_list() -> dict:
    from ..edit.captions import PRESETS
    with session_scope() as s:
        return {"channels": [_channel_dict(c) for c in s.scalars(select(Channel).order_by(Channel.id))],
                "caption_presets": {k: v["label"] for k, v in PRESETS.items()}}


@router.post("/api/channels")
def channels_create(request: Request, body: ChannelIn) -> dict:
    with session_scope() as s:
        if s.scalar(select(Channel).where(Channel.slug == body.slug)):
            raise HTTPException(409, "já existe canal com esse identificador")
        c = Channel(slug=body.slug, name=body.name, niche=body.niche,
                    max_publications_per_day=body.max_publications_per_day, settings={})
        s.add(c)
        s.flush()
        audit(s, "channel.created", entity_type="channel", entity_id=c.id, actor=_actor(request), slug=c.slug)
        return _channel_dict(c)


@router.patch("/api/channels/{channel_id}")
def channels_patch(request: Request, channel_id: int, body: ChannelPatch) -> dict:
    from ..edit.captions import EDITABLE, PRESETS
    with session_scope() as s:
        c = s.get(Channel, channel_id)
        if c is None:
            raise HTTPException(404, "canal não encontrado")
        st = dict(c.settings or {})
        changes = body.model_dump(exclude_none=True)
        if body.name is not None:
            c.name = body.name
        if body.niche is not None:
            c.niche = body.niche
        if body.max_publications_per_day is not None:
            c.max_publications_per_day = body.max_publications_per_day
        cap = dict(st.get("caption") or {})
        if body.caption_preset is not None:
            if body.caption_preset not in PRESETS:
                raise HTTPException(422, "estilo de legenda desconhecido")
            cap["preset"] = body.caption_preset
        if body.caption is not None:
            cap.update({k: v for k, v in body.caption.items() if k in EDITABLE})
        st["caption"] = cap
        if body.publish_enabled is not None:
            st["publish_enabled"] = body.publish_enabled
        if body.youtube_privacy is not None:
            st["youtube"] = {**(st.get("youtube") or {}), "privacy": body.youtube_privacy}
        if body.unpause_reason is not None:
            if not body.unpause_reason.strip():
                raise HTTPException(422, "informe por que o canal pode voltar a publicar")
            c.paused, c.paused_reason = False, ""
        c.settings = st
        audit(s, "channel.updated", entity_type="channel", entity_id=c.id, actor=_actor(request), changes=changes)
        s.flush()
        return _channel_dict(c)


@router.post("/api/channels/{channel_id}/accounts")
def channels_account(request: Request, channel_id: int, body: AccountIn) -> dict:
    with session_scope() as s:
        c = s.get(Channel, channel_id)
        if c is None:
            raise HTTPException(404, "canal não encontrado")
        a = s.scalar(select(ChannelAccount).where(ChannelAccount.channel_id == c.id,
                                                  ChannelAccount.platform == body.platform))
        if a is None:
            a = ChannelAccount(channel_id=c.id, platform=body.platform)
            s.add(a)
        a.handle, a.upload_post_profile, a.active = body.handle, body.upload_post_profile, body.active
        audit(s, "channel.account_set", entity_type="channel", entity_id=c.id, actor=_actor(request),
              platform=body.platform, profile=body.upload_post_profile)
        s.flush()
        s.refresh(c)
        return _channel_dict(c)


class ClaimIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


@router.post("/api/channels/{channel_id}/copyright")
def channels_copyright(request: Request, channel_id: int, body: ClaimIn) -> dict:
    """Registro manual de reivindicação/strike recebido numa rede: pausa o canal inteiro (PUB-04)."""
    from ..publishing.queue import copyright_event
    with session_scope() as s:
        c = s.get(Channel, channel_id)
        if c is None:
            raise HTTPException(404, "canal não encontrado")
        a = copyright_event(s, c, body.text, actor=_actor(request))
        return {"ok": True, "alert_id": a.id, "paused": True}


# =========================================================================== fontes e licenças
class SourceIn(BaseModel):
    platform: str = Field(default="youtube", pattern=r"^(youtube|tiktok|instagram|facebook|commons|file|other)$")
    external_id: str = Field(min_length=1, max_length=128)
    name: str = Field(default="", max_length=300)
    creator: str = Field(default="", max_length=300)
    url: str = Field(default="", max_length=1000)
    niche: str = Field(default="", max_length=100)
    language: str = Field(default="pt", max_length=16)
    owned: bool = False
    monitored: bool = False


class LicenseIn(BaseModel):
    source_id: int
    video_external_id: str = Field(default="", max_length=128)
    license_type: str = Field(pattern=r"^(own|written_license|creator_program|cc_by|public_domain)$")
    allow_reuse: bool = True
    allow_monetization: bool = False
    allowed_platforms: list[str] = Field(default_factory=list)
    allowed_channel_ids: list = Field(default_factory=list)
    edit_restrictions: str = Field(default="", max_length=2000)
    max_clip_seconds: float | None = Field(default=None, ge=5, le=3600)
    requires_attribution: bool = True
    attribution_text: str = Field(default="", max_length=1000)
    evidence: str = Field(default="", max_length=4000)        # descrição/URL da evidência
    evidence_file_name: str = Field(default="", max_length=200)
    evidence_file_b64: str = Field(default="", max_length=8_000_000)   # arquivo da evidência (≤ ~6 MB)
    media_origin: str = Field(default="", max_length=1000)
    content_id_allowlisted: bool = False
    people_consent: bool = False
    # Padrão NÃO: a IA gratuita externa pode usar o conteúdo enviado (termos do provedor); marcar só quando a
    # licença/fonte permite (ex.: CC BY pública). Sem isso, a análise usa apenas modelos locais.
    allow_external_ai: bool = False
    valid_until: str = Field(default="", max_length=10)       # AAAA-MM-DD (fuso de São Paulo, fim do dia)
    notes: str = Field(default="", max_length=4000)


class RevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


def _license_dict(l: License) -> dict:
    return {"id": l.id, "source_id": l.source_id, "video_external_id": l.video_external_id,
            "license_type": l.license_type, "allow_reuse": l.allow_reuse, "allow_monetization": l.allow_monetization,
            "allowed_platforms": l.allowed_platforms or [], "allowed_channel_ids": l.allowed_channel_ids or [],
            "edit_restrictions": l.edit_restrictions, "max_clip_seconds": l.max_clip_seconds,
            "requires_attribution": l.requires_attribution, "attribution_text": l.attribution_text,
            "evidence": l.evidence, "evidence_sha256": l.evidence_sha256, "media_origin": l.media_origin,
            "content_id_allowlisted": l.content_id_allowlisted, "people_consent": l.people_consent,
            "valid_from": _iso(l.valid_from), "valid_until": _iso(l.valid_until), "revoked_at": _iso(l.revoked_at),
            "revoked_reason": l.revoked_reason, "notes": l.notes, "created_by": l.created_by,
            "created_at": _iso(l.created_at)}


@router.post("/api/sources")
def sources_create(request: Request, body: SourceIn) -> dict:
    with session_scope() as s:
        if s.scalar(select(Source).where(Source.platform == body.platform, Source.external_id == body.external_id)):
            raise HTTPException(409, "fonte já cadastrada")
        src = Source(**body.model_dump(), discovered_via="manual")
        s.add(src)
        s.flush()
        audit(s, "source.created", entity_type="source", entity_id=src.id, actor=_actor(request),
              platform=src.platform, external_id=src.external_id)
        return {"ok": True, "id": src.id}


@router.get("/api/licenses")
def licenses_list(source_id: int | None = None) -> dict:
    with session_scope() as s:
        q = select(License).order_by(desc(License.id))
        if source_id is not None:
            q = q.where(License.source_id == source_id)
        rows = s.scalars(q.limit(500)).all()
        names = {x.id: x.name for x in s.scalars(select(Source).where(Source.id.in_({r.source_id for r in rows})))}
        return {"licenses": [{**_license_dict(l), "source_name": names.get(l.source_id, "")} for l in rows]}


@router.post("/api/licenses")
def licenses_create(request: Request, body: LicenseIn) -> dict:
    from ..cli import parse_valid_until
    from ..rights import VALID_TYPES
    with session_scope() as s:
        src = s.get(Source, body.source_id)
        if src is None:
            raise HTTPException(404, "fonte não encontrada")
        if body.license_type not in VALID_TYPES:
            raise HTTPException(422, "tipo de licença inválido")
        if body.license_type == "own" and not src.owned:
            raise HTTPException(422, "licença 'própria' só para fonte marcada como nossa")
        data = body.model_dump(exclude={"evidence_file_b64", "evidence_file_name", "valid_until"})
        lic = License(**data, created_by=_actor(request))
        if body.valid_until:
            try:
                lic.valid_until = parse_valid_until(body.valid_until)
            except ValueError as e:
                raise HTTPException(422, f"validade inválida: {e}") from e
        if body.evidence_file_b64:
            try:
                raw = base64.b64decode(body.evidence_file_b64, validate=True)
            except ValueError:
                raise HTTPException(422, "arquivo de evidência inválido") from None
            digest = hashlib.sha256(raw).hexdigest()
            ext = Path(body.evidence_file_name).suffix.lower()
            if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".html", ".htm", ".txt", ".eml", ".webp"):
                raise HTTPException(422, "evidência: use PDF, imagem, HTML, TXT ou EML")
            dest = get_settings().data_dir / "evidence" / f"{digest}{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(raw)
            lic.evidence_sha256 = digest
            lic.evidence = (lic.evidence + "\n" if lic.evidence else "") + f"arquivo: {dest.name}"
        s.add(lic)
        s.flush()
        audit(s, "license.created", entity_type="license", entity_id=lic.id, actor=_actor(request),
              source_id=src.id, type=lic.license_type, evidence_sha256=lic.evidence_sha256)
        return _license_dict(lic)


@router.post("/api/licenses/{license_id}/revoke")
def licenses_revoke(request: Request, license_id: int, body: RevokeIn) -> dict:
    from ..publishing.queue import on_license_revoked
    with session_scope() as s:
        lic = s.get(License, license_id)
        if lic is None:
            raise HTTPException(404, "licença não encontrada")
        if lic.revoked_at:
            raise HTTPException(409, "licença já revogada")
        lic.revoked_at, lic.revoked_reason = utcnow(), body.reason
        audit(s, "license.revoked", entity_type="license", entity_id=lic.id, actor=_actor(request), reason=body.reason)
        res = on_license_revoked(s, lic, _actor(request))
        return {"ok": True, **res}


@router.get("/api/rights-check")
def rights_check(clip_id: int, channel_id: int, platform: str, monetized: bool = False) -> dict:
    from ..publishing.queue import rights_for
    with session_scope() as s:
        c, ch = s.get(Clip, clip_id), s.get(Channel, channel_id)
        if c is None or ch is None:
            raise HTTPException(404, "corte ou canal não encontrado")
        p = Publication(clip_id=c.id, channel_id=ch.id, platform=platform, monetized=monetized)
        d = rights_for(s, p, c, ch)
        return {"allowed": d.allowed, "reasons": d.reasons, "warnings": d.warnings, "license_id": d.license_id}


# =========================================================================== mídia
class IngestIn(BaseModel):
    path: str = Field(min_length=1, max_length=1000)    # relativo a <data>/incoming
    source_id: int
    title: str = Field(default="", max_length=300)
    language: str = Field(default="pt", max_length=16)
    video_external_id: str = Field(default="", max_length=128)
    in_place: bool = True


class AnalyzeIn(BaseModel):
    min_s: float = Field(default=30, ge=10, le=120)
    max_s: float = Field(default=75, ge=20, le=180)


def _incoming_root() -> Path:
    return (get_settings().data_dir / "incoming").resolve()


@router.get("/api/incoming")
def incoming_list() -> dict:
    from ..media.ingest import ALLOWED_EXT
    root = _incoming_root()
    root.mkdir(parents=True, exist_ok=True)
    with session_scope() as s:
        known = {Path(p).resolve() for (p,) in s.execute(select(MediaAsset.path))}
    files = []
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.suffix.lower() in ALLOWED_EXT:
            files.append({"path": f.relative_to(root).as_posix(), "size": f.stat().st_size,
                          "ingested": f.resolve() in known})
    return {"root": str(root), "files": files[:500],
            "note": "Coloque nesta pasta só arquivos obtidos por meio autorizado (do criador, licença CC BY/domínio "
                    "público com a página da licença guardada, ou gravação própria). A entrada passa pela trava de "
                    "direitos."}


@router.post("/api/media/ingest")
def media_ingest(request: Request, body: IngestIn) -> dict:
    from ..media.ingest import ingest_file
    from ..rights import NotAuthorized
    root = _incoming_root()
    raw = body.path.replace("\\", "/")
    # recusa ANTES de resolver: caminho absoluto, unidade (C:), UNC (\\servidor\pasta — resolver contataria o
    # servidor e vazaria o hash NTLM do Windows) e "..". Só nomes relativos dentro da pasta de entrada.
    if (not raw or raw.startswith("/") or ":" in raw or any(part in ("..", "") for part in raw.split("/"))):
        raise HTTPException(422, "caminho inválido: use o nome do arquivo dentro da pasta de entrada")
    p = (root / raw).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise HTTPException(404, "arquivo não encontrado na pasta de entrada")
    with session_scope() as s:
        try:
            m = ingest_file(s, p, source_id=body.source_id, video_external_id=body.video_external_id,
                            title=body.title, language=body.language, in_place=body.in_place, actor=_actor(request))
        except NotAuthorized as e:
            raise HTTPException(403, f"trava de direitos: {e}") from e
        except (ValueError, FileNotFoundError) as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True, "media_id": m.id, "duration_s": m.duration_s}


@router.post("/api/media/{media_id}/transcribe")
def media_transcribe(request: Request, media_id: int) -> dict:
    from ..production import request as req
    with session_scope() as s:
        if s.get(MediaAsset, media_id) is None:
            raise HTTPException(404, "mídia não encontrada")
        j, new = req(s, "media.transcribe", f"media:{media_id}", {"media_id": media_id}, _actor(request))
        return {"ok": True, "job_id": j.id, "created": new}


@router.post("/api/media/{media_id}/analyze")
def media_analyze(request: Request, media_id: int, body: AnalyzeIn) -> dict:
    from ..production import request as req
    with session_scope() as s:
        if s.get(MediaAsset, media_id) is None:
            raise HTTPException(404, "mídia não encontrada")
        if s.scalar(select(Transcript.id).where(Transcript.media_id == media_id)) is None:
            raise HTTPException(409, "transcreva antes de analisar")
        j, new = req(s, "media.analyze", f"media:{media_id}", {"media_id": media_id, **body.model_dump()},
                     _actor(request))
        return {"ok": True, "job_id": j.id, "created": new}


@router.get("/media/asset/{media_id}")
def media_file(media_id: int) -> FileResponse:
    """Vídeo de origem (para conferir bordas no editor). Só se estiver dentro da pasta de dados."""
    from .app import safe_media_path
    with session_scope() as s:
        m = s.get(MediaAsset, media_id)
        raw = m.path if m else ""
    p = safe_media_path(raw)
    if p is None:
        raise HTTPException(404, "arquivo não encontrado")
    mt = {".webm": "video/webm", ".mkv": "video/x-matroska", ".mov": "video/quicktime"}.get(p.suffix.lower(),
                                                                                         "video/mp4")
    return FileResponse(p, media_type=mt, headers={"Cache-Control": "private, max-age=60"})


# =========================================================================== cortes
class BoundsIn(BaseModel):
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)


class TextIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    hook: str | None = Field(default=None, max_length=90)
    description: str | None = Field(default=None, max_length=4000)
    hashtags: list[str] | None = Field(default=None, max_length=30)


class CaptionsIn(BaseModel):
    fixes: list[dict] = Field(default_factory=list, max_length=500)
    style: str | None = None


class RenderIn(BaseModel):
    layout: str = Field(default="auto", pattern=r"^(auto|single|split|fit)$")
    refine: str | None = Field(default="medium", pattern=r"^(small|medium)$")


class ChannelPick(BaseModel):
    channel_id: int | None = None


@router.get("/api/clips/search")
def clips_search(status: str = "", niche: str = "", topic: str = "", source_id: int | None = None,
                 media_id: int | None = None, min_quality: float | None = None, q: str = "",
                 sort: str = "viral", limit: int = Query(200, ge=1, le=1000)) -> dict:
    """Filtros por nicho (da fonte), assunto, fonte, mídia, qualidade e texto."""
    from .app import clip_dict
    with session_scope() as s:
        qy = select(Clip, MediaAsset, Source).join(MediaAsset, MediaAsset.id == Clip.media_id) \
            .join(Source, Source.id == MediaAsset.source_id, isouter=True)
        wanted = [x.strip() for x in status.split(",") if x.strip()]
        qy = qy.where(Clip.status.in_(wanted)) if wanted else qy.where(Clip.status != "superseded")
        if niche:
            qy = qy.where(func.lower(Source.niche) == niche.lower())
        if source_id is not None:
            qy = qy.where(Source.id == source_id)
        if media_id is not None:
            qy = qy.where(Clip.media_id == media_id)
        if min_quality is not None:
            qy = qy.where(Clip.quality_score >= min_quality)
        if topic:
            qy = qy.where(Clip.topic.ilike(f"%{topic}%"))
        if q:
            qy = qy.where(Clip.title.ilike(f"%{q}%") | Clip.hook.ilike(f"%{q}%") | Clip.rationale.ilike(f"%{q}%"))
        order = {"quality": desc(Clip.quality_score), "recent": desc(Clip.id)}.get(sort, desc(Clip.viral_score))
        rows = s.execute(qy.order_by(order, desc(Clip.id)).limit(limit)).all()
        niches = sorted({n for (n,) in s.execute(select(Source.niche).where(Source.niche != "")).all()})
        sources = [{"id": i, "name": n} for i, n in s.execute(
            select(Source.id, Source.name).join(MediaAsset, MediaAsset.source_id == Source.id).distinct())]
        return {"clips": [{**clip_dict(c), "media_title": m.title, "source_name": src.name if src else None,
                           "niche": src.niche if src else None} for c, m, src in rows],
                "facets": {"niches": niches, "sources": sources}}


@router.get("/api/clips/{clip_id}")
def clip_detail(clip_id: int) -> dict:
    from ..analysis.units import flatten_words
    from ..transcribe.whisper import load_transcript
    from .app import clip_dict, safe_media_path
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        m = s.get(MediaAsset, c.media_id)
        ri = c.render_info or {}
        words = ri.get("caption_words")
        transcript = ""
        tr = s.query(Transcript).filter_by(media_id=m.id).order_by(Transcript.id).first() if m else None
        if tr is not None:
            fl = flatten_words(load_transcript(tr))
            ctx_words = [w for w in fl if c.start_s - 15 <= w.s <= c.end_s + 15]
            transcript = [{"w": w.w, "s": round(w.s, 2), "e": round(w.e, 2),
                           "inside": c.start_s <= (w.s + w.e) / 2 <= c.end_s} for w in ctx_words]
            if not words:
                words = [{"w": w.w, "s": round(w.s, 2)} for w in fl if c.start_s <= (w.s + w.e) / 2 <= c.end_s]
        pubs = s.scalars(select(Publication).where(Publication.clip_id == c.id)).all()
        return {**clip_dict(c), "media": {"id": m.id, "title": m.title, "duration_s": m.duration_s,
                                          "source_url": f"/media/asset/{m.id}" if safe_media_path(m.path) else None}
                if m else None,
                "caption_words": words or [], "caption_fixes": (c.edits or {}).get("caption_fixes") or [],
                "context_words": transcript or [], "qa": c.qa or {}, "render_info_full": {
                    k: v for k, v in ri.items() if k not in ("caption_words",)},
                "publications": [_pub_dict(p) for p in pubs]}


@router.patch("/api/clips/{clip_id}/bounds")
def clip_bounds(request: Request, clip_id: int, body: BoundsIn) -> dict:
    from ..edit.manual import EditError, set_bounds
    from ..rights import NotAuthorized
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        try:
            out = set_bounds(s, c, body.start_s, body.end_s, _actor(request))
        except EditError as e:
            raise HTTPException(422, str(e)) from e
        except NotAuthorized as e:
            raise HTTPException(403, str(e)) from e
        return {"ok": True, **out}


@router.patch("/api/clips/{clip_id}/text")
def clip_text(request: Request, clip_id: int, body: TextIn) -> dict:
    from ..edit.manual import EditError, set_text
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        try:
            changed = set_text(s, c, _actor(request), **body.model_dump())
        except EditError as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True, "changed": sorted(changed)}


@router.put("/api/clips/{clip_id}/captions")
def clip_captions(request: Request, clip_id: int, body: CaptionsIn) -> dict:
    from ..edit.manual import EditError, set_captions
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        try:
            out = set_captions(s, c, body.fixes, _actor(request), body.style)
        except EditError as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True, **out}


@router.post("/api/clips/{clip_id}/channel")
def clip_channel(request: Request, clip_id: int, body: ChannelPick) -> dict:
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        if body.channel_id is not None and s.get(Channel, body.channel_id) is None:
            raise HTTPException(404, "canal não encontrado")
        prev, c.channel_id = c.channel_id, body.channel_id
        c.edits = {**(c.edits or {}), "dirty": True}   # o estilo de legenda pode mudar com o canal
        audit(s, "clip.channel_set", entity_type="clip", entity_id=c.id, actor=_actor(request), before=prev,
              after=body.channel_id)
        return {"ok": True}


@router.post("/api/clips/{clip_id}/render")
def clip_render(request: Request, clip_id: int, body: RenderIn) -> dict:
    from ..production import request as req
    with session_scope() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise HTTPException(404, "corte não encontrado")
        if c.status in ("superseded", "candidate"):
            raise HTTPException(409, f"corte '{c.status}' não pode ser renderizado")
        if c.status == "rejected":   # pedir render de um rejeitado = reabrir para revisão
            c.status = "selected"
        j, new = req(s, "clip.render", f"clip:{clip_id}", {"clip_id": clip_id, "layout": body.layout,
                                                          "refine": body.refine}, _actor(request), priority=30)
        return {"ok": True, "job_id": j.id, "created": new,
                "message": "Render na fila. A aprovação anterior deixa de valer quando o novo arquivo sair."}


# =========================================================================== publicação
class PublishIn(BaseModel):
    channel_id: int
    platforms: list[str] = Field(min_length=1, max_length=4)
    when: str = Field(default="", max_length=40)   # ISO com fuso; vazio = assim que a fila permitir
    monetized: bool = False


def _pub_dict(p: Publication) -> dict:
    return {"id": p.id, "clip_id": p.clip_id, "channel_id": p.channel_id, "platform": p.platform, "status": p.status,
            "scheduled_at": _iso(p.scheduled_at), "title": p.title, "description": p.description,
            "hashtags": p.hashtags or [], "credit": p.credit, "monetized": p.monetized, "attempts": p.attempts,
            "next_attempt_at": _iso(p.next_attempt_at), "last_error": redact(p.last_error or ""),
            "post_url": p.post_url, "rights": p.rights or {},
            "history": [{**h, "detail": redact(str(h.get("detail", "")))} if isinstance(h, dict) else h
                        for h in (p.history or [])[-20:]], "created_by": p.created_by,
            "updated_at": _iso(p.updated_at), "simulated": p.status == "simulated",
            "sent_at": _iso(p.sent_at), "maybe_live": bool(p.maybe_live),
            "needs_confirmation": p.status == "uncertain" or (p.maybe_live and p.status in ("blocked", "gave_up"))}


@router.get("/api/publishing/state")
def publishing_state() -> dict:
    import os
    from ..publishing.queue import real_enabled
    real, why = real_enabled()
    with session_scope() as s:
        month0 = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        used = s.scalar(select(func.count(Publication.id)).where(
            Publication.status.in_(("sending", "uncertain", "in_service", "done")),
            Publication.updated_at >= month0)) or 0
        by = dict(s.execute(select(Publication.status, func.count(Publication.id)).group_by(Publication.status)).all())
    return {"real_enabled": real, "reason": why, "monthly_used": used,
            "monthly_cap": int(os.environ.get("CORTES_UPLOADPOST_MONTHLY_CAP", "10")), "by_status": by}


@router.post("/api/clips/{clip_id}/publish")
def clip_publish(request: Request, clip_id: int, body: PublishIn) -> dict:
    from ..publishing.queue import schedule
    when = None
    if body.when:
        try:
            dt = datetime.fromisoformat(body.when.replace("Z", "+00:00"))
            when = (dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt)
        except ValueError:
            raise HTTPException(422, "data/hora inválida") from None
    with session_scope() as s:
        c, ch = s.get(Clip, clip_id), s.get(Channel, body.channel_id)
        if c is None or ch is None:
            raise HTTPException(404, "corte ou canal não encontrado")
        try:
            pubs = schedule(s, c, ch, body.platforms, when, _actor(request), body.monetized)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True, "publications": [_pub_dict(p) for p in pubs]}


@router.get("/api/publications")
def publications_list(status: str = "", platform: str = "", limit: int = Query(200, ge=1, le=1000)) -> dict:
    with session_scope() as s:
        q = select(Publication)
        if status:
            q = q.where(Publication.status.in_([x.strip() for x in status.split(",") if x.strip()]))
        if platform:
            q = q.where(Publication.platform == platform)
        rows = s.scalars(q.order_by(desc(Publication.id)).limit(limit)).all()
        titles = {c.id: c.title for c in s.scalars(select(Clip).where(Clip.id.in_({r.clip_id for r in rows})))}
        chans = {c.id: c.slug for c in s.scalars(select(Channel))}
        return {"publications": [{**_pub_dict(p), "clip_title": titles.get(p.clip_id, ""),
                                  "channel": chans.get(p.channel_id, "")} for p in rows]}


@router.post("/api/publications/{pub_id}/cancel")
def publications_cancel(request: Request, pub_id: int) -> dict:
    from ..publishing.queue import _hist
    with session_scope() as s:
        p = s.get(Publication, pub_id)
        if p is None:
            raise HTTPException(404, "publicação não encontrada")
        # atômico: se o worker acabou de reivindicar (status "sending"), o cancelamento não sobrescreve
        r = s.execute(update(Publication).where(Publication.id == pub_id,
                                                Publication.status.in_(("scheduled", "failed", "blocked")))
                      .values(status="cancelled"))
        if r.rowcount != 1:
            raise HTTPException(409, f"não dá para cancelar no estado '{p.status}' (pode estar sendo enviada)")
        s.refresh(p)
        _hist(p, "cancelado", f"por {_actor(request)}")
        audit(s, "publication.cancelled", entity_type="publication", entity_id=p.id, actor=_actor(request))
        return {"ok": True}


class ConfirmIn(BaseModel):
    published: bool
    url: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=500)


@router.post("/api/publications/{pub_id}/confirm")
def publications_confirm(request: Request, pub_id: int, body: ConfirmIn) -> dict:
    """Um humano confere na rede se o envio incerto saiu. Só depois disso a linha pode ser reenviada/reagendada."""
    from ..publishing.queue import confirm
    with session_scope() as s:
        p = s.get(Publication, pub_id)
        if p is None:
            raise HTTPException(404, "publicação não encontrada")
        try:
            confirm(s, p, body.published, body.url, _actor(request), body.note)
        except ValueError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True, "status": p.status}


# =========================================================================== alertas
@router.get("/api/alerts")
def alerts_list(open_only: bool = True) -> dict:
    with session_scope() as s:
        q = select(Alert)
        if open_only:
            q = q.where(Alert.resolved_at.is_(None))
        rows = s.scalars(q.order_by(desc(Alert.id)).limit(200)).all()
        return {"alerts": [{"id": a.id, "kind": a.kind, "severity": a.severity, "message": a.message,
                            "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details or {},
                            "created_at": _iso(a.created_at), "resolved_at": _iso(a.resolved_at),
                            "resolved_by": a.resolved_by} for a in rows]}


@router.post("/api/alerts/{alert_id}/resolve")
def alerts_resolve(request: Request, alert_id: int, body: RevokeIn) -> dict:
    with session_scope() as s:
        a = s.get(Alert, alert_id)
        if a is None:
            raise HTTPException(404, "alerta não encontrado")
        a.resolved_at, a.resolved_by = utcnow(), _actor(request)
        audit(s, "alert.resolved", entity_type="alert", entity_id=a.id, actor=_actor(request), note=body.reason)
        return {"ok": True, "note": "Resolver o alerta não despausa o canal: isso é feito no canal, com motivo."}


# =========================================================================== parceiros
class LeadPatch(BaseModel):
    status: str | None = Field(default=None, pattern=r"^(new|shortlisted|contacted|dismissed)$")
    notes: str | None = Field(default=None, max_length=4000)


@router.get("/api/partners")
def partners_list(flags: str = "", status: str = "", sort: str = "long_30d") -> dict:
    from ..partners import CRITERIA, SORTABLE, listing
    with session_scope() as s:
        rows = listing(s, flags=[f for f in flags.split(",") if f], status=status, sort=sort)
    return {"partners": rows, "criteria": CRITERIA, "sortable": sorted(SORTABLE),
            "note": "Fatos públicos da YouTube API (até 30 dias) e critérios atendidos; sem nota por canal (exige a "
                    "emenda de métricas derivadas). O sistema não contata ninguém."}


@router.patch("/api/partners/{lead_id}")
def partners_patch(request: Request, lead_id: int, body: LeadPatch) -> dict:
    with session_scope() as s:
        lead = s.get(PartnerLead, lead_id)
        if lead is None:
            raise HTTPException(404, "não encontrado")
        if body.status is not None:
            lead.status = body.status
        if body.notes is not None:
            lead.notes = body.notes
        audit(s, "partner.updated", entity_type="partner", entity_id=lead.id, actor=_actor(request),
              **body.model_dump(exclude_none=True))
        return {"ok": True}


class EnrichIn(BaseModel):
    enrich: bool = False
    limit: int = Field(default=20, ge=1, le=100)


@router.post("/api/partners/refresh")
def partners_refresh(request: Request, body: EnrichIn | None = None) -> dict:
    """refresh: só dados já coletados (sem cota). enrich: lista de uploads de cada canal (~2 unidades por canal)."""
    from ..production import request as req
    body = body or EnrichIn()
    with session_scope() as s:
        kind = "partners.enrich" if body.enrich else "partners.refresh"
        j, new = req(s, kind, "all", {"limit": body.limit}, _actor(request), priority=60)
        return {"ok": True, "job_id": j.id, "created": new,
                "note": f"gasta ~{2 * body.limit} unidades do balde geral da YouTube API" if body.enrich else
                "sem gasto de cota"}


# =========================================================================== tendências externas
@router.get("/api/trends/external")
def trends_external(limit: int = Query(40, ge=1, le=200), kind: str = "") -> dict:
    from ..trends import external
    with session_scope() as s:
        rows = external.rising(s, limit=limit, kind=kind or "topic")
        pods = external.rising(s, limit=20, kind="podcast")
        last = external.last_collected(s)
    for r in rows + pods:
        r["taken_at"] = _iso(r["taken_at"])
    return {"items": rows, "podcasts": pods, "last_collected": _iso(last),
            "label": "Métrica própria com fontes externas (Wikipedia, Google Trends RSS, top de podcasts da Apple). "
                     "Não é do YouTube e não usa nenhum dado do YouTube.",
            "wikipedia_ready": bool(__import__("os").environ.get("CORTES_HTTP_CONTACT"))}


@router.post("/api/trends/external/collect")
def trends_collect(request: Request) -> dict:
    from ..production import request as req
    with session_scope() as s:
        j, new = req(s, "external.collect", "all", {}, _actor(request), priority=50)
        return {"ok": True, "job_id": j.id, "created": new}


# =========================================================================== tarefas, descoberta e disco
class DiscoverIn(BaseModel):
    kind: str = Field(pattern=r"^(discover\.(auto|due|sources|topics|purge))$")


@router.post("/api/discover/run")
def discover_run(request: Request, body: DiscoverIn) -> dict:
    from ..production import request as req
    with session_scope() as s:
        j, new = req(s, body.kind, "manual", {}, _actor(request), priority=45)
        return {"ok": True, "job_id": j.id, "created": new,
                "note": "Gasta cota da YouTube Data API (exceto purge e topics)."}


@router.post("/api/jobs/{job_id}/cancel")
def jobs_cancel(request: Request, job_id: int) -> dict:
    with session_scope() as s:
        if not jobs.cancel(s, job_id):
            raise HTTPException(409, "só tarefa na fila ou aguardando nova tentativa pode ser cancelada")
        audit(s, "job.cancelled", entity_type="job", entity_id=job_id, actor=_actor(request))
        return {"ok": True}


@router.post("/api/jobs/{job_id}/retry")
def jobs_retry(request: Request, job_id: int) -> dict:
    with session_scope() as s:
        j = s.get(Job, job_id)
        if j is None:
            raise HTTPException(404, "tarefa não encontrada")
        if j.status not in ("dead", "cancelled"):
            raise HTTPException(409, "só tarefa morta ou cancelada pode ser reenfileirada")
        j.status, j.attempts, j.run_after, j.last_error = "queued", 0, utcnow(), ""
        audit(s, "job.requeued", entity_type="job", entity_id=job_id, actor=_actor(request))
        return {"ok": True}


@router.get("/api/storage")
def storage_state() -> dict:
    from ..maintenance import usage
    return usage()


class CleanupIn(BaseModel):
    dry_run: bool = True


@router.post("/api/storage/cleanup")
def storage_cleanup(request: Request, body: CleanupIn) -> dict:
    from ..maintenance import cleanup
    with session_scope() as s:
        out = cleanup(s, dry_run=body.dry_run)
        audit(s, "storage.cleanup_requested", entity_type="storage", actor=_actor(request), dry_run=body.dry_run)
        return out


@router.get("/api/audit")
def audit_list(entity_type: str = "", limit: int = Query(200, ge=1, le=1000)) -> dict:
    with session_scope() as s:
        q = select(AuditEvent)
        if entity_type:
            q = q.where(AuditEvent.entity_type == entity_type)
        rows = s.scalars(q.order_by(desc(AuditEvent.id)).limit(limit)).all()
        return {"events": [{"at": _iso(e.at), "actor": e.actor, "action": e.action, "entity_type": e.entity_type,
                            "entity_id": e.entity_id, "details": e.details or {}} for e in rows]}


@router.get("/api/videos/{video_id}/license-status")
def video_license_status(video_id: int) -> dict:
    """Radar -> autorização: mostra se há licença para o vídeo descoberto (descoberta ≠ autorização)."""
    from ..rights import can_process
    with session_scope() as s:
        v = s.get(Video, video_id)
        if v is None:
            raise HTTPException(404, "vídeo não encontrado")
        d = can_process(s, v)
        return {"allowed": d.allowed, "reasons": d.reasons, "source_id": v.source_id}
