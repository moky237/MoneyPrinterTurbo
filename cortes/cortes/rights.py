"""Trava de direitos. Fail-closed: o que a licença não permite explicitamente é negado.

Duas perguntas diferentes:
  can_process(video)                 posso obter o arquivo e processar? (precisa de licença de reutilização)
  check_publication(video, canal, rede, ...)   posso publicar ESTE corte NESTE canal NESTA rede agora?

check_publication é chamada de novo imediatamente antes de cada envio (a licença pode ter sido revogada
ou vencido depois que o corte foi aprovado). Uma decisão negativa nunca é contornada pelo modo automático.

Importante (docs/13-COPYRIGHT-COMPLIANCE.md): licença protege contra reivindicação/strike de direitos
autorais, mas NÃO garante monetização: a política de conteúdo reutilizado do YouTube vale "mesmo com
permissão do criador original". Por isso a trava também exige valor editorial próprio quando o canal
é monetizado (ver check_publication: editorial_value).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .clock import utcnow
from .config import get_settings
from .models import Channel, License, Video

VALID_TYPES = {"own", "written_license", "creator_program", "cc_by", "public_domain"}
PLATFORMS = {"youtube", "tiktok", "instagram", "facebook"}
# Short com mais de 1 min e QUALQUER reivindicação ativa do Content ID fica bloqueado no mundo todo
# (oficial: YouTube Help answer/15424877 e 12504220). Exigir allowlist acima de 60 s é regra NOSSA (projeto).
YOUTUBE_SAFE_SECONDS_WITHOUT_ALLOWLIST = 60.0

# Registro das regras: "oficial" = exigência de lei/plataforma (com fonte); "licenca" = termo da própria licença
# (Lei 9.610 art. 4º: interpretação restritiva); "projeto" = regra conservadora NOSSA, configurável por canal em
# channel.settings["rights_policy"] (padrão ligado). Fontes e trechos: docs/research/R5 e docs/13.
RULES: dict[str, dict] = {
    "no_license": {"kind": "oficial", "src": "Lei 9.610/98 art. 29; YouTube answer/2797449"},
    "license_terms": {"kind": "licenca", "src": "Lei 9.610/98 art. 4º"},
    "evidence": {"kind": "projeto", "src": "prova de autorização (boa prática; R5 §10)"},
    "attribution": {"kind": "oficial", "src": "Lei 9.610/98 art. 24 II e 108; CC BY 3(a)(1)"},
    "own_requires_owned": {"kind": "projeto", "src": "coerência interna da trava"},
    "paused": {"kind": "projeto", "src": "canal pausado pelo operador ou por alerta"},
    "consent_commercial": {"kind": "oficial", "src": "Código Civil art. 20; STJ Súmula 403 (uso comercial)"},
    "consent_unmonetized": {"kind": "projeto", "src": "boa prática (R5 §9)", "policy": "require_consent_unmonetized"},
    "yt_short_claim_60s": {"kind": "projeto", "src": "YouTube answer/15424877 (bloqueio > 1 min com reivindicação é "
                           "oficial; exigir allowlist é nosso)", "policy": "youtube_allowlist_over_60s"},
    "editorial_value": {"kind": "projeto", "src": "derivada da política de conteúdo reutilizado do YPP (oficial: "
                        "\"applies even if you have permission\")", "policy": "editorial_value_monetized"},
}
DEFAULT_POLICY = {"require_consent_unmonetized": True, "youtube_allowlist_over_60s": True,
                  "editorial_value_monetized": True}


def channel_policy(channel: Channel | None) -> dict:
    pol = dict(DEFAULT_POLICY)
    if channel is not None:
        pol.update({k: bool(v) for k, v in ((channel.settings or {}).get("rights_policy") or {}).items()
                    if k in DEFAULT_POLICY})
    return pol


def _tag(rule: str, msg: str) -> str:
    return f"[{RULES[rule]['kind']}:{rule}] {msg}"


@dataclass
class RightsDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)       # por que negou; cada motivo começa com [tipo:regra]
    warnings: list[str] = field(default_factory=list)
    license_id: int | None = None
    attribution: str = ""

    def __bool__(self) -> bool:  # permite `if decision:`
        return self.allowed


def _active_licenses(s: Session, video: Video, now: datetime) -> list[License]:
    """Licenças que valem agora para o vídeo.

    Precedência ESTRITA: se existe QUALQUER licença específica do vídeo (mesmo revogada ou vencida), só as
    específicas contam; a licença da fonte inteira não pode ampliar nem ressuscitar o que a específica
    restringiu ou revogou.
    """
    if video.source_id is None:
        return []
    q = select(License).where(
        License.source_id == video.source_id,
        or_(License.video_external_id == "", License.video_external_id == video.external_id),
    )
    every = list(s.scalars(q))
    if any(l.video_external_id == video.external_id for l in every):
        every = [l for l in every if l.video_external_id == video.external_id]
    out = []
    for lic in every:
        if lic.revoked_at is not None:
            continue
        if lic.valid_from is not None and now < lic.valid_from:
            continue
        if lic.valid_until is not None and now > lic.valid_until:
            continue
        out.append(lic)
    out.sort(key=lambda l: l.id)
    return out


def _license_problems(lic: License, video: Video) -> list[str]:
    """Problemas que impedem até o PROCESSAMENTO interno. Consentimento de imagem não entra aqui: a lei protege
    o uso público/comercial da imagem (CC art. 20), não a análise interna; ele é exigido na publicação."""
    p = []
    if lic.license_type not in VALID_TYPES:
        p.append(_tag("license_terms", f"tipo de licença desconhecido: {lic.license_type!r}"))
    if lic.license_type == "own" and not (video.source is not None and video.source.owned):
        p.append(_tag("own_requires_owned", "licença 'own' em fonte que não está marcada como nossa (Source.owned)"))
    if not lic.allow_reuse:
        p.append(_tag("license_terms", "licença não permite reutilização"))
    if lic.license_type != "own":
        if not lic.evidence.strip():
            p.append(_tag("evidence", "licença sem evidência registrada"))
        if lic.license_type == "cc_by" and not lic.evidence_sha256:
            p.append(_tag("evidence", "CC BY sem cópia (hash) da página da licença guardada"))
    if lic.requires_attribution and not lic.attribution_text.strip():
        p.append(_tag("attribution", "licença exige atribuição, mas o texto de crédito está vazio"))
    return p


def can_process(s: Session, video: Video, now: datetime | None = None) -> RightsDecision:
    now = now or utcnow()
    lics = _active_licenses(s, video, now)
    if not lics:
        return RightsDecision(False, [_tag("no_license", "nenhuma licença ativa para este vídeo/fonte")])
    reasons: list[str] = []
    for lic in lics:
        probs = _license_problems(lic, video)
        if not probs:
            return RightsDecision(True, license_id=lic.id, attribution=lic.attribution_text)
        reasons += [f"licença #{lic.id}: {p}" for p in probs]
    return RightsDecision(False, reasons)


class NotAuthorized(PermissionError):
    """Etapa recusada pela trava de direitos (sem licença ativa/compatível)."""


def assert_can_process(s: Session, asset, stage: str, actor: str = "sistema") -> RightsDecision:
    """Rechecagem obrigatória no início de CADA etapa de produção (transcrever, analisar, renderizar).

    A licença pode ser revogada ou vencer depois da ingestão; a etapa para na hora e a recusa fica auditada.
    Mídia sem registro de vídeo é tratada como não autorizada (fail-closed)."""
    from .db import audit
    video = s.get(Video, asset.video_id) if getattr(asset, "video_id", None) else None
    decision = can_process(s, video) if video is not None else RightsDecision(
        False, [_tag("no_license", "mídia sem vídeo associado; impossível verificar a licença")])
    if not decision.allowed:
        s.rollback()
        audit(s, f"{stage}.denied", actor=actor, entity_type="media", entity_id=str(asset.id),
              reasons=decision.reasons)
        s.commit()
        raise NotAuthorized(f"{stage}: " + "; ".join(decision.reasons))
    return decision


def _in(value: object, allowed: list) -> bool:
    return "*" in (allowed or []) or value in (allowed or [])


def check_publication(s: Session, video: Video, channel: Channel, platform: str, *, monetized: bool = True,
                      clip_seconds: float | None = None, editorial_value: bool = False,
                      now: datetime | None = None) -> RightsDecision:
    """Decide se um corte de `video` pode ir para `platform` no `channel`.

    editorial_value: o corte tem contribuição original real (contexto/comentário/análise próprios),
    marcada por um humano na aprovação. Exigida para canal monetizado quando a fonte não é nossa.
    """
    now = now or utcnow()
    platform = (platform or "").strip().lower()
    if platform not in PLATFORMS:
        return RightsDecision(False, [f"rede desconhecida: {platform!r}"])
    if channel.paused:
        return RightsDecision(False, [_tag("paused", f"canal pausado: {channel.paused_reason or 'sem motivo registrado'}")])
    lics = _active_licenses(s, video, now)
    if not lics:
        return RightsDecision(False, [_tag("no_license", "nenhuma licença ativa para este vídeo/fonte")])
    pol = channel_policy(channel)

    all_reasons: list[str] = []
    for lic in lics:
        r = [f"licença #{lic.id}: {p}" for p in _license_problems(lic, video)]
        warnings: list[str] = []
        L = f"licença #{lic.id}"
        if not _in(platform, lic.allowed_platforms):
            r.append(_tag("license_terms", f"{L}: rede {platform!r} não autorizada"))
        if not _in(channel.id, lic.allowed_channel_ids):
            r.append(_tag("license_terms", f"{L}: canal {channel.slug!r} não autorizado"))
        if monetized and not lic.allow_monetization:
            r.append(_tag("license_terms", f"{L}: monetização não autorizada"))
        if lic.max_clip_seconds is not None:
            if clip_seconds is None:
                r.append(_tag("license_terms", f"{L}: limita a duração, mas a duração do corte não foi informada"))
            elif clip_seconds > lic.max_clip_seconds:
                r.append(_tag("license_terms", f"{L}: corte de {clip_seconds:.0f}s excede o máximo de {lic.max_clip_seconds:.0f}s"))
        third_party = lic.license_type != "own"
        if third_party and not lic.people_consent:
            if monetized:
                r.append(_tag("consent_commercial", f"{L}: uso comercial da imagem/voz de quem aparece exige consentimento"))
            elif pol["require_consent_unmonetized"]:
                r.append(_tag("consent_unmonetized", f"{L}: sem confirmação de consentimento de imagem/voz (política do canal)"))
            else:
                warnings.append(f"{L}: sem consentimento de imagem/voz registrado (política desligada neste canal)")
        yt_risk = platform == "youtube" and third_party and not lic.content_id_allowlisted
        if yt_risk and (clip_seconds is None or clip_seconds > YOUTUBE_SAFE_SECONDS_WITHOUT_ALLOWLIST):
            msg = (f"{L}: Short > 60s com qualquer reivindicação do Content ID é bloqueado no mundo todo; sem allowlist "
                   + ("informe a duração do corte" if clip_seconds is None else "corte para ≤ 60s ou registre a allowlist"))
            if pol["youtube_allowlist_over_60s"] or clip_seconds is None:
                r.append(_tag("yt_short_claim_60s", msg))
            else:
                warnings.append(msg + " (política desligada neste canal: risco de bloqueio)")
        if monetized and third_party and not editorial_value:
            msg = ("canal monetizado: falta valor editorial próprio (contexto/comentário/análise) marcado na aprovação; "
                   "permissão não basta para a política de conteúdo reutilizado do YouTube")
            if pol["editorial_value_monetized"]:
                r.append(_tag("editorial_value", msg))
            else:
                warnings.append(msg + " (política desligada neste canal)")
        if third_party and platform in {"facebook", "instagram"}:
            warnings.append("Meta: legenda/borda/crédito não tornam o conteúdo original (distribuição/monetização "
                            "podem cair; oficial, Instagram 30/04/2026)")
        if third_party and platform == "tiktok":
            warnings.append("TikTok: conteúdo reutilizado sem nada novo fica fora do For You (oficial)")
        if lic.edit_restrictions.strip():
            warnings.append(f"restrições de edição: {lic.edit_restrictions.strip()}")
        if not r:
            return RightsDecision(True, warnings=warnings, license_id=lic.id, attribution=lic.attribution_text)
        all_reasons += r
    # deduplica mantendo a ordem
    return RightsDecision(False, list(dict.fromkeys(all_reasons)))


def effective_mode(channel: Channel) -> str:
    """Modo que realmente vale. 'auto' exige CORTES_ALLOW_AUTO=1; senão cai para 'semi'."""
    if channel.mode == "auto" and not get_settings().allow_auto_mode:
        return "semi"
    return channel.mode if channel.mode in {"manual", "semi", "auto"} else "manual"
