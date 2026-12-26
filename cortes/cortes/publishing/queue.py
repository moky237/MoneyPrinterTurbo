"""Filas de publicação por rede (PUB-01/02/03/04, CPY-04).

Fluxo: corte APROVADO -> schedule() cria uma Publication por (canal, rede) -> a tarefa publish.platform de CADA
rede pega as vencidas daquela rede (uma rede travada não segura as outras) -> trava de direitos de novo na hora
-> limites (por dia/canal/rede, intervalo mínimo, cota mensal do Upload-Post) -> envio.

Publicação REAL só com as três chaves: CORTES_PUBLISH_ENABLED=1, channel.settings["publish_enabled"]=true e
CORTES_UPLOADPOST_API_KEY. Sem elas o envio é SIMULADO: grava exatamente o que seria enviado, com estado
"simulated", e não faz nenhuma chamada de rede. O painel mostra os dois de forma diferente.

Idempotência: (corte, canal, rede) é único; o request_id é gravado ANTES do envio; estado "sending" gravado antes
do POST vira "uncertain" se o processo cair; incerto nunca é reenviado sem conferir status/histórico.
Direitos: erro com cara de reivindicação/strike pausa o canal na hora (alerta crítico); licença revogada cancela
o que está na fila e lista o que já saiu para remoção manual.
"""
from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..db import audit, session_scope
from ..models import Alert, Channel, ChannelAccount, Clip, License, MediaAsset, Publication, Video
from ..rights import PLATFORMS, check_publication
from .uploadpost import SendResult, UploadPostClient

log = logging.getLogger("cortes.publish")

OPEN = ("scheduled", "failed", "sending", "uncertain", "in_service")
COUNTS_AS_SENT = ("sending", "uncertain", "in_service", "done", "simulated")
MAX_ATTEMPTS = 5
UNCERTAIN_WAIT = timedelta(hours=6)
CLAIM_STALE = timedelta(minutes=15)     # "sending" sem POST (maybe_live falso) há mais que isso: o processo caiu antes


def _local_tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo(os.environ.get("CORTES_TZ", "America/Sao_Paulo"))


def _local_day0(now: datetime) -> datetime:
    """Meia-noite LOCAL (padrão São Paulo) de `now` (UTC naive), devolvida em UTC naive: limites por dia do canal."""
    from datetime import timezone
    loc = now.replace(tzinfo=timezone.utc).astimezone(_local_tz())
    return loc.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).replace(tzinfo=None)


def _local_month0(now: datetime) -> datetime:
    from datetime import timezone
    loc = now.replace(tzinfo=timezone.utc).astimezone(_local_tz())
    return loc.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).replace(tzinfo=None)
COPYRIGHT = re.compile(r"copyright|direitos autorais|content ?id|claim|strike|infring|dmca|reivindica|"
                       r"intellectual property|propriedade intelectual|takedown", re.I)
LIMITS = {"youtube": (100, 5000), "tiktok": (2200, 2200), "instagram": (2200, 2200), "facebook": (255, 5000)}


def real_enabled(channel: Channel | None = None) -> tuple[bool, str]:
    if os.environ.get("CORTES_PUBLISH_ENABLED", "0") != "1":
        return False, "publicação real desligada (CORTES_PUBLISH_ENABLED=0): envio simulado"
    if channel is not None and not (channel.settings or {}).get("publish_enabled"):
        return False, f"canal {channel.slug}: publicação não habilitada nas configurações: envio simulado"
    if not os.environ.get("CORTES_UPLOADPOST_API_KEY"):
        return False, "sem CORTES_UPLOADPOST_API_KEY: envio simulado"
    return True, "publicação real habilitada"


def _hist(p: Publication, event: str, detail: str = "", now: datetime | None = None) -> None:
    p.history = list(p.history or []) + [{"at": (now or utcnow()).isoformat() + "Z", "event": event,
                                          "detail": detail[:400]}]


def compose(clip: Clip, lic: License | None, platform: str) -> dict:
    """PUB-03: título, descrição, hashtags e crédito por rede, dentro dos limites de cada uma."""
    tmax, dmax = LIMITS.get(platform, (100, 2200))
    title = (clip.title or clip.hook or "").strip()
    credit = (lic.attribution_text.strip() if lic and lic.requires_attribution else "")
    tags = [t for t in (clip.hashtags or [])][:15]
    body = (clip.description or clip.hook or "").strip()
    parts = [body] if body else []
    if credit:
        parts.append("Crédito: " + credit)
    if tags and platform != "youtube":
        parts.append(" ".join("#" + t for t in tags))
    desc = "\n\n".join(parts)
    if platform in ("tiktok", "instagram"):   # nessas redes o "título" é a legenda do post
        title = (title + ("\n\n" + desc if desc else ""))[:tmax]
        desc = ""
    return {"title": title[:tmax], "description": desc[:dmax], "hashtags": tags, "credit": credit}


def _asset_video(s: Session, clip: Clip) -> tuple[MediaAsset | None, Video | None]:
    asset = s.get(MediaAsset, clip.media_id) if clip.media_id else None
    video = s.get(Video, asset.video_id) if asset and asset.video_id else None
    return asset, video


def _clip_seconds(clip: Clip) -> float:
    return float((clip.render_info or {}).get("output_duration_s") or (clip.end_s - clip.start_s))


def rights_for(s: Session, pub: Publication, clip: Clip, channel: Channel, now: datetime | None = None):
    _, video = _asset_video(s, clip)
    if video is None:
        from ..rights import RightsDecision
        return RightsDecision(False, ["corte sem vídeo de origem registrado"])
    return check_publication(s, video, channel, pub.platform, monetized=pub.monetized,
                             clip_seconds=_clip_seconds(clip), editorial_value=bool(clip.editorial_value), now=now)


def schedule(s: Session, clip: Clip, channel: Channel, platforms: list[str], when: datetime | None, actor: str,
             monetized: bool = False) -> list[Publication]:
    if clip.status != "approved":
        raise ValueError("só corte APROVADO entra na fila de publicação")
    if (clip.edits or {}).get("dirty"):
        raise ValueError("o corte mudou depois do último render: renderize e aprove de novo")
    if not clip.render_path or not Path(clip.render_path).is_file():
        raise ValueError("corte sem arquivo renderizado")
    asset, _ = _asset_video(s, clip)
    lic = s.get(License, asset.license_id) if asset and asset.license_id else None
    out = []
    for platform in platforms:
        platform = platform.strip().lower()
        if platform not in PLATFORMS:
            raise ValueError(f"rede desconhecida: {platform}")
        p = s.scalar(select(Publication).where(Publication.clip_id == clip.id, Publication.channel_id == channel.id,
                                               Publication.platform == platform))
        if p is not None and p.status not in ("cancelled", "blocked", "gave_up"):
            out.append(p)     # idempotente: já existe na fila ou já saiu
            continue
        if p is not None and p.maybe_live:
            raise ValueError(f"a publicação #{p.id} ({platform}) pode já estar no ar (envio sem resposta definitiva):"
                             " confira na rede e confirme em Publicações antes de reagendar")
        txt = compose(clip, lic, platform)
        if p is None:
            p = Publication(clip_id=clip.id, channel_id=channel.id, platform=platform)
            s.add(p)
        p.status, p.attempts, p.last_error, p.request_id, p.next_attempt_at = "scheduled", 0, "", "", None
        p.scheduled_at = when or utcnow()
        p.title, p.description, p.hashtags, p.credit = txt["title"], txt["description"], txt["hashtags"], txt["credit"]
        p.monetized, p.created_by = monetized, actor
        dec = rights_for(s, p, clip, channel)
        p.rights = {"allowed": dec.allowed, "reasons": dec.reasons, "warnings": dec.warnings,
                    "checked_at": utcnow().isoformat() + "Z"}
        if not dec.allowed:
            p.status = "blocked"
            _hist(p, "bloqueado na fila", "; ".join(dec.reasons))
        else:
            _hist(p, "agendado", f"para {p.scheduled_at.isoformat()}Z por {actor}")
        s.flush()
        audit(s, "publication.scheduled", entity_type="publication", entity_id=p.id, actor=actor,
              clip_id=clip.id, channel=channel.slug, platform=platform, status=p.status, reasons=dec.reasons)
        out.append(p)
    return out


def _limits_problem(s: Session, p: Publication, channel: Channel, now: datetime, real: bool) -> str | None:
    day0 = _local_day0(now)
    sent_today = s.scalar(select(func.count(Publication.id)).where(
        Publication.channel_id == channel.id, Publication.platform == p.platform,
        Publication.status.in_(COUNTS_AS_SENT), Publication.sent_at >= day0, Publication.id != p.id)) or 0
    if sent_today >= max(1, channel.max_publications_per_day):
        return f"limite diário do canal nesta rede ({channel.max_publications_per_day})"
    # variedade (2026-12-25: 8 cortes seguidos da mesma entrevista ficaram repetitivos): poucos por vídeo de origem/dia
    per_src = int((channel.settings or {}).get("max_per_source_video_per_day")
                  or os.environ.get("CORTES_PUB_MAX_PER_VIDEO_DAY", "2"))
    clip = s.get(Clip, p.clip_id)
    if per_src > 0 and clip is not None and clip.media_id is not None:
        same = s.scalar(select(func.count(Publication.id)).join(Clip, Clip.id == Publication.clip_id).where(
            Publication.channel_id == channel.id, Publication.platform == p.platform,
            Publication.status.in_(COUNTS_AS_SENT), Publication.sent_at >= day0, Publication.id != p.id,
            Clip.media_id == clip.media_id)) or 0
        if same >= per_src:
            return f"no máximo {per_src} corte(s) do mesmo vídeo de origem por dia nesta rede (variedade)"
    gap = timedelta(minutes=int(os.environ.get("CORTES_PUB_MIN_GAP_MIN", "90")))
    last = s.scalar(select(func.max(Publication.sent_at)).where(
        Publication.channel_id == channel.id, Publication.platform == p.platform,
        Publication.status.in_(COUNTS_AS_SENT), Publication.id != p.id))
    if last and now - last < gap:
        return f"intervalo mínimo entre posts ({gap.total_seconds() / 60:.0f} min)"
    if real:
        month0 = _local_month0(now)
        cap = int(os.environ.get("CORTES_UPLOADPOST_MONTHLY_CAP", "10"))
        used = s.scalar(select(func.count(Publication.id)).where(
            Publication.maybe_live.is_(True) | (Publication.status == "done"),
            Publication.sent_at >= month0, Publication.id != p.id)) or 0
        if used >= cap:
            return f"cota mensal do Upload-Post configurada ({cap}) atingida"
    return None


def raise_alert(s: Session, kind: str, severity: str, message: str, entity_type: str = "", entity_id: object = "",
                **details) -> Alert:
    a = Alert(kind=kind, severity=severity, message=message[:1000], entity_type=entity_type,
              entity_id=str(entity_id), details=details)
    s.add(a)
    s.flush()
    audit(s, f"alert.{kind}", entity_type="alert", entity_id=a.id, severity=severity, message=message[:300])
    return a


def pause_channel(s: Session, channel: Channel, reason: str, actor: str = "sistema") -> None:
    """PUB-04: pausa o canal inteiro (todas as redes). Só um humano despausa, pelo painel."""
    if not channel.paused:
        channel.paused, channel.paused_reason = True, reason[:500]
        audit(s, "channel.paused", entity_type="channel", entity_id=channel.id, actor=actor, reason=reason)
    for p in s.scalars(select(Publication).where(Publication.channel_id == channel.id,
                                                 Publication.status.in_(("scheduled", "failed")))):
        p.status = "blocked"
        _hist(p, "bloqueado", f"canal pausado: {reason}")


def copyright_event(s: Session, channel: Channel, text: str, pub: Publication | None = None,
                    actor: str = "sistema") -> Alert:
    a = raise_alert(s, "copyright", "crit", f"Possível problema de direitos autorais em {channel.slug}: {text[:300]}",
                    "publication" if pub else "channel", pub.id if pub else channel.id, channel=channel.slug)
    pause_channel(s, channel, f"alerta de direitos #{a.id}", actor)
    return a


def _claim(s: Session, p: Publication) -> str | None:
    """Reivindicação atômica: status anterior -> "sending". Devolve o status anterior ou None (outro worker pegou,
    o painel cancelou ou o canal foi pausado depois que a lista foi montada)."""
    s.commit()                       # encerra a transação aberta: o UPDATE abaixo vê o estado mais recente
    s.refresh(p)
    prev = p.status
    if prev not in ("scheduled", "failed"):
        return None
    r = s.execute(update(Publication).where(Publication.id == p.id, Publication.status == prev)
                  .values(status="sending"))
    if r.rowcount != 1:
        s.rollback()
        return None
    s.commit()
    s.refresh(p)
    return prev


def send_one(s: Session, p: Publication, client: UploadPostClient | None = None, now: datetime | None = None) -> str:
    now = now or utcnow()
    prev = _claim(s, p)
    if prev is None:
        return "skipped"
    clip, channel = s.get(Clip, p.clip_id), s.get(Channel, p.channel_id)
    if clip is None or channel is None:
        p.status = "cancelled"
        _hist(p, "cancelado", "corte ou canal não existe mais", now)
        return p.status
    s.refresh(clip)
    s.refresh(channel)             # pausa/limites mudados pelo painel durante o lote valem já
    # PUB-02: trava de direitos de novo, imediatamente antes do envio (licenças lidas do banco agora)
    dec = rights_for(s, p, clip, channel, now)
    p.rights = {"allowed": dec.allowed, "reasons": dec.reasons, "warnings": dec.warnings,
                "checked_at": now.isoformat() + "Z"}
    if not dec.allowed:
        p.status = "blocked"
        _hist(p, "bloqueado no envio", "; ".join(dec.reasons), now)
        audit(s, "publication.blocked", entity_type="publication", entity_id=p.id, reasons=dec.reasons)
        return p.status
    if clip.status != "approved" or (clip.edits or {}).get("dirty"):
        p.status = "blocked"
        _hist(p, "bloqueado no envio", "o corte não está mais aprovado (re-render ou edição)", now)
        return p.status
    real, why = real_enabled(channel)
    if (prob := _limits_problem(s, p, channel, now, real)):
        p.status, p.next_attempt_at = prev, now + timedelta(minutes=30)
        _hist(p, "adiado", prob, now)
        return "deferred"
    # texto montado AGORA a partir do corte aprovado (editar o texto tira a aprovação; ver edit/manual.set_text)
    asset, _ = _asset_video(s, clip)
    lic = s.get(License, asset.license_id) if asset and asset.license_id else None
    txt = compose(clip, lic, p.platform)
    p.title, p.description, p.hashtags, p.credit = txt["title"], txt["description"], txt["hashtags"], txt["credit"]
    acct = s.scalar(select(ChannelAccount).where(ChannelAccount.channel_id == channel.id,
                                                 ChannelAccount.platform == p.platform,
                                                 ChannelAccount.active.is_(True)))
    p.request_id = p.request_id or uuid.uuid4().hex
    p.attempts += 1
    if not real:
        p.status, p.sent_at = "simulated", now
        _hist(p, "simulado", f"{why}. Seria enviado: perfil={acct.upload_post_profile if acct else '(sem conta)'}, "
                             f"título={p.title[:80]!r}, arquivo={Path(clip.render_path).name}", now)
        audit(s, "publication.simulated", entity_type="publication", entity_id=p.id, platform=p.platform)
        return p.status
    if acct is None or not acct.upload_post_profile:
        p.status, p.last_error = "failed", f"canal sem conta {p.platform} com perfil do Upload-Post"
        p.next_attempt_at = now + timedelta(hours=6)
        _hist(p, "falhou", p.last_error, now)
        return p.status
    # última conferência do canal (pausa por reivindicação pode ter chegado agora)
    s.refresh(channel)
    if channel.paused:
        p.status = "blocked"
        _hist(p, "bloqueado no envio", f"canal pausado: {channel.paused_reason}", now)
        return p.status
    # maybe_live gravado ANTES do POST: se o processo cair aqui, a reconciliação trata como incerto
    p.maybe_live, p.sent_at = True, now
    _hist(p, "enviando", f"request_id={p.request_id}", now)
    s.commit()
    client = client or UploadPostClient()
    res: SendResult = client.upload(video=Path(clip.render_path), profile=acct.upload_post_profile,
                                    platform=p.platform, title=p.title, description=p.description,
                                    tags=p.hashtags or [], request_id=p.request_id,
                                    youtube=(channel.settings or {}).get("youtube") or {})
    _apply(s, p, channel, res, now)
    return p.status


def _apply(s: Session, p: Publication, channel: Channel, res: SendResult, now: datetime) -> None:
    p.last_error = res.error
    if res.state == "done":
        p.status, p.post_url = "done", res.url
        _hist(p, "publicado", res.url, now)
    elif res.state == "in_service":
        p.status, p.next_attempt_at = "in_service", now + timedelta(hours=1)
        _hist(p, "no serviço", res.error or "aceito em segundo plano", now)
    elif res.state == "uncertain":
        p.status, p.next_attempt_at = "uncertain", now + timedelta(minutes=30)
        _hist(p, "incerto", res.error, now)
    else:
        p.maybe_live = False        # recusa definitiva do serviço: não saiu
        if p.attempts >= MAX_ATTEMPTS:
            p.status = "gave_up"
        else:
            p.status, p.next_attempt_at = "failed", now + timedelta(minutes=20 * 2 ** (p.attempts - 1))
        _hist(p, "falhou", res.error, now)
    if res.error and COPYRIGHT.search(res.error):
        p.status = "blocked"        # maybe_live continua verdadeiro se a resposta não foi recusa definitiva
        copyright_event(s, channel, res.error, p)
    audit(s, f"publication.{p.status}", entity_type="publication", entity_id=p.id, platform=p.platform,
          error=res.error[:300], url=p.post_url)


def confirm(s: Session, p: Publication, published: bool, url: str, actor: str, note: str = "") -> None:
    """Conferência humana de um envio sem resposta definitiva."""
    if not (p.maybe_live or p.status in ("uncertain", "in_service", "sending")):
        raise ValueError("esta publicação não está aguardando conferência")
    if published:
        p.status, p.post_url, p.maybe_live = "done", url.strip()[:1000] or p.post_url, True
        _hist(p, "confirmado no ar", f"por {actor}. {note}".strip())
    else:
        p.maybe_live = False
        p.status = "failed" if p.attempts < MAX_ATTEMPTS else "gave_up"
        p.next_attempt_at = utcnow()
        p.request_id = ""
        _hist(p, "confirmado que NÃO saiu", f"por {actor}; liberado para nova tentativa. {note}".strip())
    audit(s, "publication.confirmed", entity_type="publication", entity_id=p.id, actor=actor,
          published=published, url=url[:300])


def due(s: Session, platform: str, now: datetime) -> list[Publication]:
    q = select(Publication).where(Publication.platform == platform, Publication.status.in_(("scheduled", "failed")),
                                  Publication.scheduled_at <= now)
    return [p for p in s.scalars(q.order_by(Publication.scheduled_at))
            if p.next_attempt_at is None or p.next_attempt_at <= now]


def reconcile(s: Session, client: UploadPostClient | None, now: datetime | None = None) -> dict:
    """Confere envios incertos/no serviço pelo request_id e pelo histórico. NUNCA reenvia sozinho o que pode ter
    saído: sem sinal depois da espera, pede conferência humana (alerta) e espera."""
    now = now or utcnow()
    out = {"checked": 0, "done": 0, "retry": 0, "needs_confirmation": 0}
    # reivindicada mas o POST nunca começou (processo caiu entre a reivindicação e o envio): pode voltar à fila
    for p in s.scalars(select(Publication).where(Publication.status == "sending", Publication.maybe_live.is_(False))):
        if now - (p.updated_at or now) >= CLAIM_STALE:
            p.status, p.next_attempt_at = "failed", now
            _hist(p, "reivindicação expirada", "o envio não chegou a começar; volta para a fila", now)
            out["retry"] += 1
    rows = s.scalars(select(Publication).where(Publication.status.in_(("sending", "uncertain", "in_service")),
                                               Publication.maybe_live.is_(True))).all()
    if not rows:
        return out
    client = client or UploadPostClient()
    hist = client.history() if client.key else None
    for p in rows:
        if p.next_attempt_at and p.next_attempt_at > now and p.status != "sending":
            continue
        out["checked"] += 1
        st = client.status(p.request_id) if p.request_id and client.key else None
        items = (st or {}).get("results") or []
        items = list(items.values()) if isinstance(items, dict) else items
        ok = next((i for i in items if isinstance(i, dict) and i.get("success")), None)
        in_hist = next((h for h in hist or [] if isinstance(h, dict) and h.get("success")
                        and h.get("platform") == p.platform and p.request_id
                        and h.get("request_id") == p.request_id), None)
        if ok or in_hist:
            p.status, p.post_url = "done", str((ok or in_hist).get("post_url") or (ok or in_hist).get("url") or "")
            _hist(p, "confirmado", p.post_url, now)
            out["done"] += 1
            continue
        if str((st or {}).get("status", "")).lower() in ("pending", "processing", "in_progress", "queued",
                                                         "retryable", "scheduled"):
            p.status, p.next_attempt_at = "in_service", now + timedelta(hours=1)
            continue
        sent = p.sent_at or p.updated_at or now
        if now - sent >= UNCERTAIN_WAIT:
            # sem confirmação depois da espera: humano confere na rede (pode estar no ar). Alerta uma vez só.
            if p.status != "uncertain" or not any(h.get("event") == "conferência pedida" for h in p.history or []
                                                  if isinstance(h, dict)):
                raise_alert(s, "publication_uncertain", "warn",
                            f"Envio #{p.id} ({p.platform}) sem confirmação há {UNCERTAIN_WAIT}: confira na rede e "
                            "marque em Publicações se saiu ou não (nada será reenviado sem isso)",
                            "publication", p.id)
                _hist(p, "conferência pedida", "sem sinal do serviço; aguardando conferência humana", now)
            p.status, p.next_attempt_at = "uncertain", now + UNCERTAIN_WAIT
            out["needs_confirmation"] += 1
    return out


def on_license_revoked(s: Session, lic: License, actor: str) -> dict:
    """CPY-04: cancela o que está na fila com essa licença e lista o que já saiu (remoção é manual na rede)."""
    assets = s.scalars(select(MediaAsset).where(MediaAsset.source_id == lic.source_id)).all()
    if lic.video_external_id:
        vids = {v.id for v in s.scalars(select(Video).where(Video.external_id == lic.video_external_id))}
        assets = [a for a in assets if a.video_id in vids]
    clip_ids = [c.id for c in s.scalars(select(Clip).where(Clip.media_id.in_([a.id for a in assets])))] if assets else []
    cancelled, published = 0, []
    for p in s.scalars(select(Publication).where(Publication.clip_id.in_(clip_ids))) if clip_ids else []:
        if p.status in ("scheduled", "failed"):
            p.status = "cancelled"
            _hist(p, "cancelado", f"licença #{lic.id} revogada")
            cancelled += 1
        elif p.status in ("done", "uncertain", "in_service", "sending"):
            published.append({"publication": p.id, "platform": p.platform, "url": p.post_url, "status": p.status})
    if published:
        raise_alert(s, "license_revoked", "crit",
                    f"Licença #{lic.id} revogada: {len(published)} publicação(ões) já enviada(s) precisam ser "
                    "avaliadas/removidas manualmente nas redes", "license", lic.id, items=published)
    audit(s, "license.revocation_applied", entity_type="license", entity_id=lic.id, actor=actor,
          cancelled=cancelled, published=len(published))
    return {"cancelled": cancelled, "published": published}


# --------------------------------------------------------------------------- tarefas
def publish_platform(ctx) -> dict:
    """Um lote por rede. Trava de processo (um publicador por vez, mesmo com o worker do painel e o do agendador)
    + reivindicação atômica por linha + sessão nova por publicação (cancelamento/pausa no meio do lote valem)."""
    from ..singleton import SingleInstance
    platform = ctx.payload["platform"]
    out = {"platform": platform, "sent": 0, "simulated": 0, "blocked": 0, "deferred": 0, "skipped": 0}
    with SingleInstance("publisher") as got:
        if not got:
            out["busy"] = "outro publicador está rodando; fica para o próximo ciclo"
            return out
        with session_scope() as s:
            ids = [p.id for p in due(s, platform, utcnow())][:10]
        for pid in ids:
            ctx.check()
            with session_scope() as s:
                p = s.get(Publication, pid)
                if p is None:
                    continue
                r = send_one(s, p, now=utcnow())
            key = {"done": "sent", "simulated": "simulated", "blocked": "blocked", "deferred": "deferred",
                   "skipped": "skipped"}.get(r)
            if key:
                out[key] += 1
    return out


def publish_reconcile(ctx) -> dict:
    with session_scope() as s:
        real, _ = real_enabled()
        return reconcile(s, UploadPostClient() if real else UploadPostClient(key=""))


HANDLERS = {"publish.platform": publish_platform, "publish.reconcile": publish_reconcile}
