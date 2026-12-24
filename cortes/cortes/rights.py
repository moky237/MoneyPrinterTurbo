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
# Sem allowlist no Content ID do licenciante, qualquer reivindicação bloqueia no mundo todo um Short
# com mais de 60 s (YouTube Help, answer/6070344; ver research/R3). Até haver allowlist, limite de 60 s.
YOUTUBE_SAFE_SECONDS_WITHOUT_ALLOWLIST = 60.0


@dataclass
class RightsDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)       # por que negou (vazio se permitiu)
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
    p = []
    if lic.license_type not in VALID_TYPES:
        p.append(f"tipo de licença desconhecido: {lic.license_type!r}")
    if lic.license_type == "own" and not (video.source is not None and video.source.owned):
        p.append("licença 'own' em fonte que não está marcada como nossa (Source.owned)")
    if not lic.allow_reuse:
        p.append("licença não permite reutilização")
    if lic.license_type != "own":
        if not lic.evidence.strip():
            p.append("licença sem evidência registrada")
        if lic.license_type == "cc_by" and not lic.evidence_sha256:
            p.append("CC BY sem cópia (hash) da página da licença guardada")
        if not lic.people_consent:
            p.append("sem confirmação de consentimento de imagem/voz das pessoas no vídeo")
    if lic.requires_attribution and not lic.attribution_text.strip():
        p.append("licença exige atribuição, mas o texto de crédito está vazio")
    return p


def can_process(s: Session, video: Video, now: datetime | None = None) -> RightsDecision:
    now = now or utcnow()
    lics = _active_licenses(s, video, now)
    if not lics:
        return RightsDecision(False, ["nenhuma licença ativa para este vídeo/fonte"])
    reasons: list[str] = []
    for lic in lics:
        probs = _license_problems(lic, video)
        if not probs:
            return RightsDecision(True, license_id=lic.id, attribution=lic.attribution_text)
        reasons += [f"licença #{lic.id}: {p}" for p in probs]
    return RightsDecision(False, reasons)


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
        return RightsDecision(False, [f"canal pausado: {channel.paused_reason or 'sem motivo registrado'}"])
    lics = _active_licenses(s, video, now)
    if not lics:
        return RightsDecision(False, ["nenhuma licença ativa para este vídeo/fonte"])

    all_reasons: list[str] = []
    for lic in lics:
        r = [f"licença #{lic.id}: {p}" for p in _license_problems(lic, video)]
        warnings: list[str] = []
        if not _in(platform, lic.allowed_platforms):
            r.append(f"licença #{lic.id}: rede {platform!r} não autorizada")
        if not _in(channel.id, lic.allowed_channel_ids):
            r.append(f"licença #{lic.id}: canal {channel.slug!r} não autorizado")
        if monetized and not lic.allow_monetization:
            r.append(f"licença #{lic.id}: monetização não autorizada")
        if lic.max_clip_seconds is not None:
            if clip_seconds is None:
                r.append(f"licença #{lic.id}: limita a duração, mas a duração do corte não foi informada")
            elif clip_seconds > lic.max_clip_seconds:
                r.append(f"licença #{lic.id}: corte de {clip_seconds:.0f}s excede o máximo de {lic.max_clip_seconds:.0f}s")
        if platform == "youtube" and lic.license_type != "own" and not lic.content_id_allowlisted and clip_seconds is None:
            r.append(f"licença #{lic.id}: sem allowlist no Content ID a duração do corte é obrigatória (limite de 60s)")
        if (platform == "youtube" and lic.license_type != "own" and not lic.content_id_allowlisted
                and clip_seconds is not None and clip_seconds > YOUTUBE_SAFE_SECONDS_WITHOUT_ALLOWLIST):
            r.append(f"licença #{lic.id}: sem allowlist no Content ID, Shorts > 60s ficam bloqueados por qualquer "
                     "reivindicação; corte para ≤ 60s ou registre a allowlist")
        if monetized and lic.license_type != "own" and not editorial_value:
            r.append("canal monetizado exige valor editorial próprio (contexto/comentário/análise) "
                     "marcado na aprovação: permissão não basta para a política de conteúdo reutilizado")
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
