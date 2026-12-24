"""Unidades de fala (frases) a partir das palavras com timestamp (SEL-02).

Regra central: um corte SEMPRE começa e termina numa fronteira de unidade, logo nunca corta uma frase ao meio.
A IA escolhe unidades por id; o código converte em segundos usando os timestamps das palavras.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

END_PUNCT = re.compile(r"[.!?…]+[\"'”»)]*$")
PAUSE_SPLIT_S = 0.85      # pausa que fecha uma unidade mesmo sem pontuação
MAX_UNIT_S = 22.0         # unidade muito longa é quebrada na maior pausa/vírgula interna
MAX_UNIT_WORDS = 60


@dataclass
class Word:
    i: int
    w: str
    s: float
    e: float
    p: float


@dataclass
class Unit:
    id: int
    start: float
    end: float
    text: str
    w0: int          # índice da 1ª palavra
    w1: int          # índice da última palavra (inclusive)
    pause_before: float
    pause_after: float

    @property
    def duration(self) -> float:
        return self.end - self.start

    def as_dict(self) -> dict:
        return asdict(self)


def flatten_words(transcript: dict) -> list[Word]:
    out: list[Word] = []
    for seg in transcript.get("segments", []):
        for w in seg.get("words", []):
            txt = (w.get("w") or "").strip()
            if not txt:
                continue
            s, e = float(w["s"]), float(w["e"])
            if out and s < out[-1].s:  # proteção contra timestamps fora de ordem
                s = out[-1].e
            out.append(Word(len(out), txt, s, max(e, s + 0.01), float(w.get("p", 1.0))))
    return out


def _split_long(words: list[Word]) -> list[list[Word]]:
    """Quebra um bloco longo na maior pausa (ou vírgula) perto do meio, recursivamente."""
    dur = words[-1].e - words[0].s
    if (dur <= MAX_UNIT_S and len(words) <= MAX_UNIT_WORDS) or len(words) < 6:
        return [words]
    best, best_score = None, -1.0
    for k in range(2, len(words) - 2):
        gap = words[k + 1].s - words[k].e
        comma = 0.25 if words[k].w.endswith((",", ";", ":")) else 0.0
        balance = 1 - abs((k + 1) / len(words) - 0.5)  # prefere o meio
        sc = gap + comma + 0.2 * balance
        if sc > best_score:
            best, best_score = k, sc
    return _split_long(words[:best + 1]) + _split_long(words[best + 1:])


def build_units(words: list[Word]) -> list[Unit]:
    blocks: list[list[Word]] = []
    cur: list[Word] = []
    for idx, w in enumerate(words):
        cur.append(w)
        nxt = words[idx + 1] if idx + 1 < len(words) else None
        gap = (nxt.s - w.e) if nxt else 99.0
        if END_PUNCT.search(w.w) or gap >= PAUSE_SPLIT_S or nxt is None:
            blocks.append(cur)
            cur = []
    units: list[Unit] = []
    for blk in blocks:
        for part in _split_long(blk):
            units.append(Unit(id=len(units), start=part[0].s, end=part[-1].e,
                              text=" ".join(x.w for x in part).strip(), w0=part[0].i, w1=part[-1].i,
                              pause_before=0.0, pause_after=0.0))
    for a, b in zip(units, units[1:]):
        gap = max(0.0, b.start - a.end)
        a.pause_after = b.pause_before = round(gap, 3)
    if units:
        units[0].pause_before = round(units[0].start, 3)
    return units


def fmt_ts(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def compact_text(units: list[Unit], first: int = 0, last: int | None = None) -> str:
    """Formato enviado à IA: uma unidade por linha com id e tempo ([u12 03:21] texto)."""
    last = len(units) - 1 if last is None else last
    return "\n".join(f"[u{u.id} {fmt_ts(u.start)}] {u.text}" for u in units[first:last + 1])
