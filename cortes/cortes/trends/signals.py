"""Sinais heurísticos baratos (sem LLM, sem cota) para o Trend Score e para a promoção de canais.

São HEURÍSTICAS declaradas, não medições: servem para ordenar candidatos até haver dados de resultado para
calibrar (docs/03, docs/09). Títulos e tags são dados não confiáveis: aqui só são tokenizados, nunca executados.
"""
from __future__ import annotations

import re
import unicodedata

STOPWORDS = set("""
a o os as um uma uns umas de do da dos das no na nos nas em por para pra pro com sem sobre entre ate até que
e ou mas se como mais menos muito muita muitos muitas ja já nao não sim eu tu ele ela nos nós vos eles elas me te
lhe isso isto esse essa este esta aquele aquela meu minha seu sua nosso nossa voce você vocês voces foi era é
ser ter tem tinha vai vou fazer feito ao aos à às pelo pela pelos pelas quando onde porque qual quem tudo todo toda
todos todas aqui ali la lá so só ainda depois antes agora hoje ontem amanha amanhã cada outro outra dia vez
the a an of to in on for with and or but is are was were be been it this that these those you your we our they
their he she his her at by from as about into over after before how what why who when where vs x ep episodio
episódio parte part video vídeo videos vídeos oficial official full completo live ao vivo new novo nova
""".split())

# termos que sugerem conversa longa (podcast, entrevista, debate): bons para cortes
TALK_HINTS = ("podcast", "entrevista", "interview", "debate", "conversa", "papo", "bate-papo", "mesa", "talk",
              "flow", "inteligencia ltda", "ep.", "ep ", "#", "programa", "react", "live", "ao vivo", "cortes")
# categorias YouTube com mais conversa (22 Pessoas e blogs, 23 Comédia, 24 Entretenimento, 25 Notícias,
# 26 Estilo, 27 Educação, 28 C&T, 17 Esportes); 10 Música e 20 Games rendem pouco corte falado.
TALK_CATEGORIES = {"22": 1.0, "24": 0.9, "23": 0.9, "25": 0.8, "27": 0.8, "28": 0.7, "17": 0.6, "26": 0.6,
                   "20": 0.3, "10": 0.1, "1": 0.4, "15": 0.3, "19": 0.4, "2": 0.4, "29": 0.6}


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9#]+", " ", t).strip()


def tokens(text: str) -> list[str]:
    return [w for w in normalize(text).split() if len(w) >= 3 and w not in STOPWORDS and not w.isdigit()]


def niche_relevance(title: str, tags: list[str] | None, keywords: list[str],
                    negative: list[str] | None = None) -> float | None:
    """Fração (0-1) de correspondência com as palavras-chave do perfil. None se o perfil não tem palavras."""
    if not keywords:
        return None
    hay = " " + normalize(" ".join([title or "", " ".join(tags or [])])) + " "
    if any((" " + normalize(n) + " ") in hay for n in (negative or []) if n.strip()):
        return 0.0
    hits = 0.0
    for kw in keywords:
        k = normalize(kw)
        if not k:
            continue
        if f" {k} " in hay:
            hits += 1.0
        else:
            parts = [p for p in k.split() if p not in STOPWORDS]
            if parts and all(f" {p} " in hay for p in parts):
                hits += 0.7
    # 1 acerto exato já indica relevância razoável; 2+ = alta
    return round(min(1.0, 0.55 * hits), 3) if hits else 0.0


def reuse_potential(duration_s: float | None, category_id: str = "", title: str = "",
                    channel_long_share: float | None = None) -> float | None:
    """Quão provável é haver trechos falados que funcionem como corte (vídeo longo de conversa = alto)."""
    if duration_s is None and not category_id and not title:
        return None
    parts, weights = [], []
    if duration_s is not None:
        m = duration_s / 60.0
        dur = 0.05 if m <= 3 else 0.35 if m < 8 else 0.7 if m < 20 else 1.0 if m < 180 else 0.8
        parts.append(dur); weights.append(0.5)
    if category_id:
        parts.append(TALK_CATEGORIES.get(category_id, 0.5)); weights.append(0.25)
    if title:
        t = " " + normalize(title) + " "
        parts.append(1.0 if any(h.strip() in t for h in TALK_HINTS) else 0.5); weights.append(0.15)
    if channel_long_share is not None:
        parts.append(channel_long_share); weights.append(0.10)
    return round(sum(p * w for p, w in zip(parts, weights)) / sum(weights), 3)


def title_similarity(a: str, b: str) -> float:
    """Jaccard de tokens (0-1): base barata para saturação e duplicidade de assunto."""
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def same_subject(a: str, b: str, min_shared: int = 2, min_overlap: float = 0.5) -> bool:
    """Mesmo assunto: >= 2 termos de conteúdo em comum cobrindo >= metade do título menor.
    (Jaccard puro subestima títulos de tamanhos muito diferentes, ex.: título longo de podcast x manchete.)"""
    ta, tb = set(tokens(a)), set(tokens(b))
    shared = len(ta & tb)
    return shared >= min_shared and shared / max(1, min(len(ta), len(tb))) >= min_overlap
