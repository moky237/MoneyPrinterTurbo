"""Edição manual de um corte pelo painel: bordas, texto da publicação, correções de legenda e estilo.

Regras:
- as bordas encostam na palavra mais próxima (nunca corta uma palavra ao meio) e viram unidades de fala de novo
  (o QA usa as unidades para checar começo/fim de frase);
- a trava de direitos é conferida antes de aceitar a edição; trechos proibidos (sem gente, barras, terceiros)
  conhecidos da varredura viram AVISO na resposta e o QA do render alerta de novo;
- qualquer mudança que afeta o vídeo marca edits.dirty: o arquivo atual não reflete mais o corte até renderizar;
- tudo fica na auditoria com o valor anterior.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..analysis.boundaries import blocked_overlap
from ..analysis.units import build_units, flatten_words
from ..db import audit
from ..models import Clip, License, MediaAsset, Transcript
from ..rights import assert_can_process
from ..transcribe.whisper import load_transcript
from .captions import PRESETS

MIN_S, MAX_S = 5.0, 180.0
LOCKED = {"superseded"}


class EditError(ValueError):
    pass


def _words(s: Session, asset: MediaAsset) -> list:
    tr = s.query(Transcript).filter_by(media_id=asset.id).order_by(Transcript.id).first()
    if tr is None:
        raise EditError("mídia sem transcrição")
    return flatten_words(load_transcript(tr))


def _blocked(asset: MediaAsset) -> list[tuple[float, float, str]]:
    """Trechos proibidos já medidos (só lê o cache da varredura; não roda visão aqui)."""
    from ..config import get_settings
    from . import vision
    from .qa import FACELESS_INSERT_S
    try:
        scan = vision.load_cached_scan(asset.path, float(asset.duration_s or 0),
                                       get_settings().data_dir / "vision", asset.sha256)
    except Exception:  # noqa: BLE001
        scan = None
    if scan is None:
        return []
    smp = scan.samples
    out = [(a, b, "sem ninguém em cena") for a, b in vision.faceless_spans(smp, FACELESS_INSERT_S)]
    if vision.boxed_share(smp) < 0.5:
        out += [(a, b, "em outro formato (barras pretas)") for a, b in vision.boxed_spans(smp, FACELESS_INSERT_S)]
    try:
        out += [(a, b, "gente de fora do elenco") for a, b in
                vision.third_party_faces(scan, float(asset.duration_s or 0), FACELESS_INSERT_S)["spans"]]
    except Exception:  # noqa: BLE001
        pass
    return out


def set_bounds(s: Session, clip: Clip, start: float, end: float, actor: str) -> dict:
    if clip.status in LOCKED:
        raise EditError("corte substituído; edite a versão atual")
    asset = s.get(MediaAsset, clip.media_id)
    assert_can_process(s, asset, "edit", actor=actor)
    words = _words(s, asset)
    if not words:
        raise EditError("transcrição sem palavras")
    dur_total = float(asset.duration_s or words[-1].e)
    start, end = max(0.0, float(start)), min(dur_total, float(end))
    if end - start < MIN_S or end - start > MAX_S:
        raise EditError(f"duração precisa ficar entre {MIN_S:.0f} e {MAX_S:.0f} s")
    # encosta na palavra: começo = início da 1ª palavra cujo meio está depois de start; fim = fim da última antes
    inside = [w for w in words if start <= (w.s + w.e) / 2 <= end]
    if not inside:
        raise EditError("nenhuma palavra falada nesse intervalo")
    new_s, new_e = round(inside[0].s, 2), round(inside[-1].e, 2)
    units = build_units(words)
    f = next((u.id for u in units if u.w1 >= inside[0].i), units[0].id)
    l = next((u.id for u in reversed(units) if u.w0 <= inside[-1].i), units[-1].id)
    warnings = []
    lic = s.get(License, asset.license_id) if asset.license_id else None
    if lic and lic.max_clip_seconds and new_e - new_s > lic.max_clip_seconds:
        warnings.append(f"a licença limita a {lic.max_clip_seconds:.0f} s; a publicação será bloqueada")
    blocked = _blocked(asset)
    ov, span = blocked_overlap(new_s, new_e, [(a, b) for a, b, _ in blocked])
    if ov > 0:
        why = next((r for a, b, r in blocked if span and a == span[0] and b == span[1]), "trecho proibido")
        warnings.append(f"{ov:.1f} s em trecho proibido ({why}); o QA vai alertar e a aprovação fica com você")
    if not inside[-1].w.rstrip().endswith((".", "!", "?", "…")):
        warnings.append("o fim não cai em fim de frase")
    prev = {"start_s": clip.start_s, "end_s": clip.end_s, "first_unit": clip.first_unit, "last_unit": clip.last_unit}
    clip.start_s, clip.end_s, clip.first_unit, clip.last_unit = new_s, new_e, f, l
    edits = dict(clip.edits or {})
    edits.update(manual_bounds=True, dirty=True)
    clip.edits = edits
    audit(s, "clip.bounds_edited", entity_type="clip", entity_id=clip.id, actor=actor, before=prev,
          after={"start_s": new_s, "end_s": new_e, "first_unit": f, "last_unit": l}, warnings=warnings)
    return {"start_s": new_s, "end_s": new_e, "first_unit": f, "last_unit": l, "warnings": warnings,
            "snapped": abs(new_s - start) > 0.01 or abs(new_e - end) > 0.01}


def set_text(s: Session, clip: Clip, actor: str, *, title: str | None = None, hook: str | None = None,
             description: str | None = None, hashtags: list[str] | None = None) -> dict:
    if clip.status in LOCKED:
        raise EditError("corte substituído; edite a versão atual")
    before, changed = {}, {}
    for name, val, lim in (("title", title, 200), ("hook", hook, 90), ("description", description, 4000)):
        if val is None:
            continue
        val = val.strip()[:lim]
        if val != getattr(clip, name):
            before[name], changed[name] = getattr(clip, name), val
            setattr(clip, name, val)
    if hashtags is not None:
        tags = []
        for t in hashtags:
            t = "".join(ch for ch in str(t).strip().lstrip("#") if ch.isalnum() or ch == "_")[:40]
            if t and t.lower() not in [x.lower() for x in tags]:
                tags.append(t)
        tags = tags[:15]
        if tags != (clip.hashtags or []):
            before["hashtags"], changed["hashtags"] = clip.hashtags, tags
            clip.hashtags = tags
    if "hook" in changed:   # o gancho aparece no vídeo
        clip.edits = {**(clip.edits or {}), "dirty": True}
    if changed and clip.status == "approved":
        # o texto que vai para as redes mudou depois da aprovação: precisa de nova aprovação
        clip.status = "rendered"
        changed["approval_revoked"] = True
    if changed:
        audit(s, "clip.text_edited", entity_type="clip", entity_id=clip.id, actor=actor, before=before,
              after=changed)
    return changed


def set_captions(s: Session, clip: Clip, fixes: list[dict], actor: str, style: str | None = None) -> dict:
    if clip.status in LOCKED:
        raise EditError("corte substituído; edite a versão atual")
    clean = []
    for f in fixes[:500]:
        try:
            sec = round(float(f["s"]), 2)
        except (KeyError, TypeError, ValueError):
            raise EditError("cada correção precisa do tempo da palavra (s)") from None
        frm, to = str(f.get("from", "")).strip()[:40], str(f.get("to", "")).strip()[:40]
        if not frm or frm == to:
            continue
        clean.append({"s": sec, "from": frm, "to": to})
    if style is not None and style and style not in PRESETS:
        raise EditError("estilo desconhecido")
    edits = dict(clip.edits or {})
    before = {"caption_fixes": edits.get("caption_fixes") or [], "style": edits.get("style")}
    edits["caption_fixes"] = clean
    if style is not None:
        edits["style"] = style or None
    edits["dirty"] = True
    clip.edits = edits
    audit(s, "clip.captions_edited", entity_type="clip", entity_id=clip.id, actor=actor, before=before,
          after={"caption_fixes": clean, "style": edits.get("style")})
    return {"caption_fixes": clean, "style": edits.get("style")}
