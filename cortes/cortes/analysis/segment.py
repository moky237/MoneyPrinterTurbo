"""Mudança de assunto (TRX-07) e sinais determinísticos de qualidade de um trecho.

Segmentação por coesão lexical (TextTiling, Hearst 1997): compara o vocabulário de janelas vizinhas de ~45 s;
vales fundos de similaridade indicam troca de assunto. Não usa IA nem modelo: é barato, explicável e serve de
"esqueleto" para a IA (que recebe as fronteiras como dica) e de verificação independente dela.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from statistics import mean, pstdev

from ..trends.signals import normalize, tokens
from .units import Unit

WINDOW_S = 45.0
MIN_SEGMENT_S = 60.0


def _vec(units: list[Unit]) -> Counter:
    c: Counter = Counter()
    for u in units:
        c.update(tokens(u.text))
    return c


def _cos(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b[k] for k in a.keys() & b.keys())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())))


def topic_boundaries(units: list[Unit], window_s: float = WINDOW_S, min_segment_s: float = MIN_SEGMENT_S) -> list[dict]:
    """Devolve segmentos [{first, last, start, end, keywords, depth}] cobrindo todas as unidades."""
    if not units:
        return []
    gaps = []  # (índice da unidade após o gap, similaridade)
    for k in range(1, len(units)):
        left = [u for u in units[:k] if u.end >= units[k].start - window_s]
        right = [u for u in units[k:] if u.start <= units[k].start + window_s]
        gaps.append((k, _cos(_vec(left), _vec(right))))
    if not gaps:
        return [_seg(units, 0, len(units) - 1, 0.0)]
    sims = [g[1] for g in gaps]
    depths = []
    for j, (k, sim) in enumerate(gaps):
        lmax = max(sims[max(0, j - 8):j + 1])
        rmax = max(sims[j:j + 9])
        depths.append((k, (lmax - sim) + (rmax - sim)))
    dvals = [d for _, d in depths]
    cutoff = mean(dvals) + 0.5 * pstdev(dvals) if len(dvals) > 1 else 1.0
    cands = sorted((d, k) for k, d in depths if d > cutoff)[::-1]
    chosen: list[int] = []
    for d, k in cands:  # mais fundos primeiro, respeitando a duração mínima entre fronteiras
        t = units[k].start
        if t - units[0].start < min_segment_s or units[-1].end - t < min_segment_s:
            continue
        if all(abs(t - units[c].start) >= min_segment_s for c in chosen):
            chosen.append(k)
    chosen.sort()
    segs, first = [], 0
    dmap = dict(depths)
    for k in chosen:
        segs.append(_seg(units, first, k - 1, dmap.get(first, 0.0)))
        first = k
    segs.append(_seg(units, first, len(units) - 1, dmap.get(first, 0.0)))
    return segs


def _seg(units: list[Unit], a: int, b: int, depth: float) -> dict:
    kw = [w for w, _ in _vec(units[a:b + 1]).most_common(6)]
    return {"first": a, "last": b, "start": units[a].start, "end": units[b].end, "keywords": kw,
            "depth": round(depth, 3)}


# --------------------------------------------------------------------------- sinais de um trecho candidato
CONTEXT_STARTERS = {"e", "mas", "entao", "porque", "pois", "dai", "ai", "isso", "ele", "ela", "eles", "elas", "esse",
                    "essa", "aquilo", "tambem", "so", "and", "but", "so", "because", "he", "she", "they", "that", "it",
                    "this"}
HOOK_HINTS = ("voce sabia", "o segredo", "ninguem", "nunca", "a verdade", "o problema", "o maior", "o pior", "o melhor",
              "por que", "como eu", "a primeira vez", "imagina", "olha so", "deixa eu te contar", "sabe o que",
              "the truth", "nobody", "never", "the secret", "why", "imagine")
LAUGH = re.compile(r"\b(risos|risadas|haha+|kkk+|rs+)\b|\[(risos|laughs?)\]", re.I)


END_SENTENCE = re.compile(r"[.!?…][\"'”»)]*$")


def starts_with_context_word(text: str) -> bool:
    raw = text.strip().split()[:1]
    if not raw:
        return False
    if raw[0].strip("\"'“‘(«,.;:!?…").lower() == "é":   # verbo "é", não o conectivo "e" (o acento conta)
        return False
    first = normalize(raw[0]).split()[:1]
    return bool(first) and first[0] in CONTEXT_STARTERS


def ends_with_sentence(text: str) -> bool:
    return bool(END_SENTENCE.search(text.strip()))


def clip_signals(units: list[Unit], first: int, last: int, words: list | None = None) -> dict:
    """Sinais do trecho. Com `words` (palavras com tempo), pula o marcador de discurso inicial (SEL-09):
    o corte passa a começar na palavra seguinte, e início/duração/texto refletem isso."""
    from .boundaries import lead_trim, trimmed_start
    sel = units[first:last + 1]
    text = " ".join(u.text for u in sel)
    tokens_ = text.split()
    lead = 0
    start, end = sel[0].start, sel[-1].end
    if words is not None:
        # só dentro da 1ª unidade: o corte continua começando nela (first_unit) e o texto do juiz fica coerente
        lead = lead_trim([w.w for w in words[sel[0].w0:sel[0].w1 + 1]])
        if lead:
            start = trimmed_start(words, sel[0].w0, lead)
            tokens_ = [w.w for w in words[sel[0].w0 + lead:sel[-1].w1 + 1]]
            text = " ".join(tokens_)
    dur = max(0.01, end - start)
    speech = sum(u.duration for u in sel) - (start - sel[0].start)
    head = normalize(" ".join(" ".join(u.text for u in sel[:2]).split()[lead:]))
    return {
        "start": round(start, 3),
        "end": round(end, 3),
        "lead_trim_words": lead,
        "text": text,
        "duration": round(dur, 2),
        "words_per_s": round(len(tokens_) / dur, 2),
        "speech_ratio": round(min(1.0, max(0.0, speech) / dur), 3),
        "starts_with_context_word": starts_with_context_word(text),
        "ends_with_sentence": ends_with_sentence(sel[-1].text),
        "hook_words": sum(1 for h in HOOK_HINTS if h in head),
        "questions": text.count("?"),
        "exclamations": text.count("!"),
        "laughter": len(LAUGH.findall(text)),
        "pause_after_end": sel[-1].pause_after,
    }


def deterministic_adjustment(sig: dict, min_s: float, max_s: float) -> tuple[float, list[str]]:
    """Ajuste (-15..+5 pontos) sobre a nota da IA e os motivos. Também ajuda a detectar nota inflada."""
    adj, why = 0.0, []
    if sig["starts_with_context_word"]:
        adj -= 6; why.append("começa com palavra que depende de contexto anterior")
    if not sig["ends_with_sentence"]:
        adj -= 5; why.append("não termina em final de frase")
    if sig["words_per_s"] < 1.6:
        adj -= 4; why.append("fala lenta/pausada demais para Shorts")
    if sig["speech_ratio"] < 0.75:
        adj -= 3; why.append("muito silêncio no trecho")
    if not (min_s <= sig["duration"] <= max_s):
        adj -= 8; why.append("duração fora da faixa do canal")
    if sig["hook_words"]:
        adj += 2; why.append("abertura com marcador de gancho")
    if sig["laughter"]:
        adj += 1; why.append("tem reação/risada")
    return max(-15.0, min(5.0, adj)), why
