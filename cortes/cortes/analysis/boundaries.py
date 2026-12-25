"""Bordas do corte (SEL-09): marcador de discurso no começo e busca determinística da melhor borda.

1. Marcador de discurso ("E você...", "Então eu falei...", "Aí eu fui...", "Só que...") não depende do que veio
   antes: é vício de fala. Editor humano corta a palavra e começa na seguinte. Pronome sem referência ("ele",
   "isso") NÃO é marcador: depende de contexto e continua penalizado.
2. A IA aponta unidades; o código procura, perto delas, a versão com melhor sinal determinístico (começo sem
   dependência, fim em final de frase, duração na faixa) sem entrar em trecho proibido: terceiros apontados pelo
   mapa e trechos sem ninguém em cena detectados na imagem (possível inserção de terceiros).

Comparação feita com a palavra crua em minúsculas (com acento): "É" (verbo) não é o conectivo "e".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .units import Unit, Word

_STRIP = re.compile(r"^[\"'“‘(«\[]+|[\"'”’)»\],.;:!?…]+$")
LEAD_ALWAYS = {"e", "então", "entao", "aí", "ai", "daí", "dai", "mas", "and", "but"}
LEAD_IF_COMMA = {"assim", "bom", "olha", "tipo", "né", "well", "so"}   # só quando seguido de vírgula ("Então assim,")
MAX_LEAD_TRIM = 3
MIN_WORDS_LEFT = 3
BLOCK_TOLERANCE_S = 1.0   # sobreposição tolerada com trecho sem ninguém em cena (borda do corte)
MIN_KEEP_RATIO = 0.5      # a versão corrigida mantém ≥ metade do trecho da IA e é ≥ metade dele


def _raw(w: str) -> str:
    return _STRIP.sub("", w.strip().lower())


def lead_trim(words: list[str]) -> int:
    """Quantas palavras iniciais são marcador de discurso (0 a MAX_LEAD_TRIM)."""
    n = 0
    while n < MAX_LEAD_TRIM and len(words) - n > MIN_WORDS_LEFT:
        w = words[n]
        r = _raw(w)
        if r in LEAD_ALWAYS or (r in LEAD_IF_COMMA and w.rstrip().endswith(",")):
            n += 1
        elif (r in {"só", "so"} and _raw(words[n + 1]) == "que"           # "Só que..." = "mas"
              and n + 2 <= MAX_LEAD_TRIM and len(words) - (n + 2) >= MIN_WORDS_LEFT):
            n += 2
        else:
            break
    return n


def trimmed_start(words: list[Word], w0: int, n: int) -> float:
    """Início depois de pular n palavras: perto da palavra que fica, sem pegar o fim da que saiu."""
    if n <= 0:
        return words[w0].s
    k = w0 + n
    return max(words[k - 1].e, words[k].s - 0.12)


@dataclass
class Constraints:
    lo: int                                  # bloco permitido (ids de unidade, inclusive)
    hi: int
    min_s: float                             # faixa de duração aceita na validação (já com folga)
    max_s: float
    third_units: list[tuple[int, int]] = field(default_factory=list)       # terceiros (mapa da IA)
    # trechos vistos na imagem: (início, fim) ou (início, fim, rótulo); rótulo padrão "sem ninguém em cena"
    blocked_spans: list[tuple] = field(default_factory=list)


def blocked_overlap(start: float, end: float, spans: list[tuple[float, float]]) -> tuple[float, tuple | None]:
    """Sobreposição TOTAL (s) do corte com trechos bloqueados e o trecho que mais contribui.
    Total, não por trecho: 0,9 s de dois trechos diferentes somam 1,8 s. Trechos que se sobrepõem entre si (ex.: um
    "sem ninguém em cena" dentro de um "gente de fora do elenco") contam uma vez só (união)."""
    best, which, pieces = 0.0, None, []
    for sp in spans:
        a, b = max(start, sp[0]), min(end, sp[1])
        if b > a:
            pieces.append((a, b))
            if b - a > best:
                best, which = b - a, sp
    total, cur_a, cur_b = 0.0, None, None
    for a, b in sorted(pieces):
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                total += cur_b - cur_a
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    if cur_b is not None:
        total += cur_b - cur_a
    return total, which


def violation(units: list[Unit], f: int, l: int, start: float, end: float, c: Constraints) -> str | None:
    if not (c.lo <= f <= l <= c.hi):
        return "fora do bloco"
    if any(not (l < x or f > y) for x, y in c.third_units):
        return "sobrepõe trecho de terceiros apontado no mapa"
    ov, span = blocked_overlap(start, end, c.blocked_spans)
    if ov >= BLOCK_TOLERANCE_S:
        from .units import fmt_ts
        label = span[2] if len(span) > 2 else "sem ninguém em cena"
        return (f"{ov:.0f}s {label} ({fmt_ts(span[0])}–{fmt_ts(span[1])}): "
                "possível material de terceiros embutido")
    dur = end - start
    if not (c.min_s <= dur <= c.max_s):
        return f"duração {dur:.0f}s fora da faixa"
    return None


def refine_bounds(units: list[Unit], words: list[Word], f: int, l: int, c: Constraints, score, reach: int = 2):
    """Melhor (f', l') perto de (f, l). `score(f, l)` devolve (sinais, ajuste, motivos) da versão.

    Devolve (dict com first/last/signals/adj/adj_why/changed, "") ou (None, motivo da rejeição).
    Regras: a versão da IA fica se for válida e não tiver problema de borda; senão procura até `reach` unidades
    só na borda com problema (e, se o problema for trecho proibido, também versões encurtadas que o evitem),
    mantendo pelo menos MIN_KEEP_RATIO do trecho original. Critério: maior ajuste determinístico; empate -> mais parecida com a
    escolha da IA."""
    sig, adj, why = score(f, l)
    orig_viol = violation(units, f, l, sig["start"], sig["end"], c)
    edge_bad = sig["starts_with_context_word"] or not sig["ends_with_sentence"]
    keep_orig = ({"first": f, "last": l, "signals": sig, "adj": adj, "adj_why": why, "changed": ""}, "")
    if orig_viol is None and not edge_bad:
        return keep_orig
    o_start, o_end = units[f].start, units[l].end
    o_dur = max(1e-6, o_end - o_start)
    # trecho proibido no meio da escolha: vale também encurtar (só de um lado) para fugir dele
    blocked = orig_viol is not None and "terceiros" in orig_viol   # mapa da IA ou imagem
    # só mexe na borda que tem problema: a outra é escolha editorial da IA (ex.: a pergunta que abre o tema).
    # Com violação (trecho proibido, duração), as duas podem mudar.
    move_start = orig_viol is not None or sig["starts_with_context_word"]
    move_end = orig_viol is not None or not sig["ends_with_sentence"]
    fs = (range(max(c.lo, f - reach), (l if blocked else min(l, f + reach)) + 1) if move_start else [f])
    best = None
    for a in fs:
        ls = (range(max(a, f if blocked else l - reach), min(c.hi, l + reach) + 1) if move_end else [l])
        for b in ls:
            if b < a:
                continue
            if (a, b) == (f, l):
                continue
            inter = min(o_end, units[b].end) - max(o_start, units[a].start)
            keep = inter / o_dur
            # mantém o miolo da escolha da IA E não vira outro corte (no máximo metade de material novo)
            if keep < MIN_KEEP_RATIO or inter / max(1e-6, units[b].end - units[a].start) < MIN_KEEP_RATIO:
                continue
            s2, adj2, why2 = score(a, b)
            if violation(units, a, b, s2["start"], s2["end"], c):
                continue
            key = (adj2, keep, -(abs(a - f) + abs(b - l)))
            if best is None or key > best[0]:
                best = (key, a, b, s2, adj2, why2)
    if best is None:
        return (None, orig_viol) if orig_viol else keep_orig
    _, a, b, s2, adj2, why2 = best
    if orig_viol is None and adj2 <= adj:
        return keep_orig   # nada melhor por perto: fica a escolha da IA
    reason = (f"evita {orig_viol}" if orig_viol else "borda melhor") + f" (u{f}-u{l} -> u{a}-u{b})"
    return {"first": a, "last": b, "signals": s2, "adj": adj2, "adj_why": why2, "changed": reason}, ""
