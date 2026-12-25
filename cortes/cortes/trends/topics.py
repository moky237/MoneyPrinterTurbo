"""Assuntos e personalidades em ascensão, a partir dos títulos/tags do radar (heurístico, sem LLM, sem cota).

Um termo vira "assunto" quando aparece em vídeos de pelo menos 2 canais diferentes na janela: isso separa
tendência de bordão de um canal só. Para cada assunto:
- momentum = soma, nos vídeos que o citam, de peso(Trend Score) x log(1 + views/hora);
- crescimento = momentum atual / momentum no snapshot anterior;
- cobertura = nº de canais; muita cobertura = saturado; pouca cobertura + crescimento = oportunidade cedo.
Entidades (prováveis nomes de pessoas/marcas) são sequências de palavras Capitalizadas no título original.
Hipóteses a calibrar; a nota não é probabilidade (docs/03).
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..models import Topic, TopicSnapshot, TrendScore, Video
from . import signals

ENTITY_RE = re.compile(r"\b([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõçü]{2,}(?:\s+(?:d[aeo]s?\s+)?[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõçü]{2,}){1,2})\b")
MIN_CHANNELS = 2
MOMENTUM_REF = 25.0  # momentum que vale ~63% da nota máxima de "força"


def extract_terms(title: str, tags: list[str] | None) -> dict[str, tuple[str, str]]:
    """key -> (label, kind). Unigramas e bigramas do título; entidades Capitalizadas; tags curtas."""
    out: dict[str, tuple[str, str]] = {}
    toks = signals.tokens(title)
    for w in toks:
        out.setdefault(w, (w, "term"))
    for a, b in zip(toks, toks[1:]):
        out.setdefault(f"{a} {b}", (f"{a} {b}", "term"))
    for m in ENTITY_RE.finditer(title or ""):
        label = m.group(1)
        key = signals.normalize(label)
        if all(p in signals.STOPWORDS for p in key.split()):
            continue
        out[key] = (label, "entity")
    for tag in (tags or [])[:15]:
        key = signals.normalize(tag)
        if 3 <= len(key) <= 40 and key not in signals.STOPWORDS and len(key.split()) <= 3:
            out.setdefault(key, (tag.strip()[:120], "term"))
    return out


def _vph(ts: TrendScore | None) -> float:
    if ts is None:
        return 0.0
    m = (ts.components or {}).get("_metrics", {})
    return float(m.get("current_vph") or m.get("lifetime_vph") or 0.0)


def update_topics(s: Session, now: datetime | None = None, window_h: int = 72, keep: int = 300,
                  derived: bool | None = None) -> list[dict]:
    """Assuntos são dados derivados de títulos/métricas da API: só rodam com a emenda (ver config)."""
    from .discovery import derived_enabled
    if not derived_enabled(derived):
        return []
    now = now or utcnow()
    since = now - timedelta(hours=window_h)
    vids = s.scalars(select(Video).where(Video.published_at.is_not(None), Video.published_at >= since,
                                         Video.title != "", Video.status != "off_language")).all()
    agg: dict[str, dict] = defaultdict(lambda: {"videos": set(), "channels": set(), "momentum": 0.0,
                                                "labels": Counter(), "kind": "term", "lang": Counter()})
    for v in vids:
        ts = s.scalar(select(TrendScore).where(TrendScore.video_id == v.id).order_by(desc(TrendScore.computed_at)).limit(1))
        w = max(0.05, (v.last_trend_score or 0.0) / 100.0)
        contrib = w * math.log1p(_vph(ts))
        for key, (label, kind) in extract_terms(v.title, v.tags).items():
            a = agg[key]
            a["videos"].add(v.id)
            a["channels"].add(v.source_id)
            a["momentum"] += contrib
            a["labels"][label] += 1
            a["lang"][(v.language or "")[:2]] += 1
            if kind == "entity":
                a["kind"] = "entity"

    rows = []
    for key, a in agg.items():
        if len(a["channels"]) < MIN_CHANNELS:
            continue
        rows.append((key, a))
    # remove unigramas que só existem dentro de um bigrama com os mesmos vídeos (redundantes)
    bigram_sets = {k: frozenset(a["videos"]) for k, a in rows if " " in k}
    filtered = []
    for key, a in rows:
        if " " not in key and any(key in b.split() and vs == frozenset(a["videos"]) for b, vs in bigram_sets.items()):
            continue
        filtered.append((key, a))
    filtered.sort(key=lambda r: -r[1]["momentum"])

    out = []
    for key, a in filtered[:keep]:
        lang = a["lang"].most_common(1)[0][0] if a["lang"] else ""
        topic = s.scalar(select(Topic).where(Topic.key == key, Topic.language == lang))
        if topic is None:
            topic = Topic(key=key, label=a["labels"].most_common(1)[0][0], kind=a["kind"], language=lang,
                          first_seen_at=now, last_seen_at=now)
            s.add(topic)
            s.flush()
        prev = s.scalar(select(TopicSnapshot).where(TopicSnapshot.topic_id == topic.id,
                                                    TopicSnapshot.taken_at <= now - timedelta(minutes=30))
                        .order_by(desc(TopicSnapshot.taken_at)).limit(1))
        mom, n_ch = a["momentum"], len(a["channels"])
        growth = (mom / prev.momentum) if prev and prev.momentum > 0 else None
        strength = 1 - math.exp(-mom / MOMENTUM_REF)
        saturation = max(0.0, 1 - math.exp(-(n_ch - MIN_CHANNELS) / 10.0))
        g = 1.0 if growth is None else max(0.4, min(1.6, 1 + 0.6 * math.log2(max(growth, 1e-3))))
        new_bonus = 1.15 if (now - topic.first_seen_at) <= timedelta(hours=24) else 1.0
        score = round(min(100.0, 100 * strength * g * new_bonus * (1 - 0.5 * saturation)), 2)
        early = growth is not None and growth >= 1.2 and n_ch <= 6
        details = {"growth": round(growth, 3) if growth is not None else None, "strength": round(strength, 3),
                   "saturation": round(saturation, 3), "early": early, "kind": a["kind"],
                   "video_ids": sorted(a["videos"])[:30]}
        s.add(TopicSnapshot(topic_id=topic.id, taken_at=now, videos=len(a["videos"]), channels=n_ch,
                            momentum=round(mom, 3), score=score, details=details))
        topic.last_seen_at, topic.last_score = now, score
        topic.label = a["labels"].most_common(1)[0][0]
        if a["kind"] == "entity":
            topic.kind = "entity"
        out.append({"key": key, "label": topic.label, "kind": topic.kind, "score": score, "videos": len(a["videos"]),
                    "channels": n_ch, **{k: details[k] for k in ("growth", "saturation", "early")}})
    s.commit()
    return sorted(out, key=lambda r: -r["score"])
