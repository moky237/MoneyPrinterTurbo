"""Controle de qualidade automático do corte renderizado (QA-01) -> Quality Score 0-100 + lista de problemas.

Medido de verdade no arquivo final (ffmpeg): formato, duração, loudness (EBU R128), quadros pretos, silêncios
longos. Do pipeline: cobertura de rosto, começo/fim em fronteira de frase, legendas dentro da área segura.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..media.probe import probe, run_ffmpeg
from .audio import TARGET_I
from .captions import caption_positions_ok


def measure(path: Path) -> dict:
    r = run_ffmpeg(["-i", str(path), "-filter_complex",
                    "[0:a]ebur128=peak=true[a];[0:v]blackdetect=d=0.4:pix_th=0.10[v]",
                    "-map", "[a]", "-map", "[v]", "-f", "null", "-"])
    txt = r.stderr.decode("utf-8", "replace")
    summ = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", summ)
    tp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summ)
    blacks = len(re.findall(r"black_start", txt))
    r2 = run_ffmpeg(["-i", str(path), "-af", "silencedetect=n=-40dB:d=1.2", "-vn", "-f", "null", "-"])
    sil = len(re.findall(r"silence_start", r2.stderr.decode("utf-8", "replace")))
    return {"lufs": float(i.group(1)) if i else None,
            "true_peak": (float(tp.group(1)) if tp and tp.group(1) != "-inf" else None),
            "black_segments": blacks, "long_silences": sil}


FACELESS_INSERT_S = 3.0


def checklist(info_duration: float, m: dict, signals: dict, ctx: dict) -> list[dict]:
    """Critérios mensuráveis do checklist de referência (docs/research/R8: OpusClip/Captions/Submagic). Não muda o
    Quality Score (que já foi calibrado); é um relatório objetivo por critério. [OBS] = observado no mercado, [DOC] =
    documentado por alguma ferramenta, [NOSSO] = limite proposto por nós, ainda sem calibração."""
    words = ctx.get("out_words") or []
    st = ctx.get("style")
    out = []

    def add(cid, crit, value, ok, src):
        out.append({"id": cid, "criterion": crit, "value": value, "ok": ok, "source": src})
    first = words[0]["s"] if words else None
    add("C1", "primeira palavra até 0,5 s (máx. 1,0 s)", None if first is None else round(first, 2),
        first is not None and first <= 1.0, "NOSSO")
    add("C2", "começa no início de frase", not signals.get("starts_with_context_word", False),
        not signals.get("starts_with_context_word", False), "OBS")
    add("C3", "termina no fim de frase", bool(signals.get("ends_with_sentence", True)),
        bool(signals.get("ends_with_sentence", True)), "OBS")
    add("C6", "duração 30–90 s (aceita 15–120)", round(info_duration, 1), 15 <= info_duration <= 120, "DOC")
    if st is not None:
        add("C11", "≤ 4 palavras por página de legenda, ≤ 2 linhas", st.max_words, st.max_words <= 4, "OBS")
        add("C14", "letra ≥ 60 px de altura de maiúscula e contorno ≥ 4 px",
            f"{round(st.size * 0.72)} px / {st.outline_w:g} px", st.size * 0.72 >= 60 and st.outline_w >= 4, "NOSSO")
    gaps = [b["s"] - a["e"] for a, b in zip(words, words[1:])]
    worst = round(max(gaps), 2) if gaps else 0.0
    add("C17", "nenhuma pausa > 0,5 s entre palavras", worst, worst <= 0.5, "DOC")
    lufs, tp = m.get("lufs"), m.get("true_peak")
    add("C19", "-14 LUFS ± 1 e pico ≤ -1 dBTP", f"{lufs} LUFS / {tp} dBTP",
        lufs is not None and abs(lufs + 14) <= 1 and (tp is None or tp <= -1.0), "OBS")
    add("C13", "legenda dentro da área segura", caption_positions_ok(st), caption_positions_ok(st), "OBS")
    add("C21", "título e crédito da fonte presentes", bool(ctx.get("title")) and (bool(ctx.get("credit")) or
                                                                              not ctx.get("credit_required")),
        bool(ctx.get("title")) and (bool(ctx.get("credit")) or not ctx.get("credit_required")), "OBS")
    hook = (ctx.get("hook") or "").split()
    add("C22", "gancho na tela com ≤ 8 palavras e ≤ 3,2 s", len(hook), 0 < len(hook) <= 8, "OBS")
    return out


def check(path: Path, expected_s: float, vision: dict, signals: dict, captions_count: int,
          ctx: dict | None = None) -> dict:
    info = probe(path)
    m = measure(path)
    issues, score = [], 100.0

    def pen(points: float, msg: str):
        nonlocal score
        score -= points
        issues.append(msg)
    if (info.width, info.height) != (1080, 1920):
        pen(40, f"resolução {info.width}x{info.height} (esperado 1080x1920)")
    if not info.has_audio:
        pen(50, "sem áudio")
    if abs(info.duration_s - expected_s) > 0.6:
        pen(10, f"duração {info.duration_s:.1f}s difere do esperado {expected_s:.1f}s")
    if not (12 <= info.duration_s <= 180):
        pen(15, f"duração {info.duration_s:.0f}s fora da faixa de Shorts")
    if m["lufs"] is None or abs(m["lufs"] - TARGET_I) > 1.5:
        pen(10, f"loudness {m['lufs']} LUFS (alvo {TARGET_I})")
    if m["true_peak"] is not None and m["true_peak"] > -0.5:
        pen(5, f"pico {m['true_peak']} dBFS (risco de distorção)")
    if m["black_segments"]:
        pen(10 * min(3, m["black_segments"]), f"{m['black_segments']} trecho(s) preto(s)")
    if m["long_silences"]:
        pen(5 * min(3, m["long_silences"]), f"{m['long_silences']} silêncio(s) > 1,2 s")
    cov = vision.get("face_coverage", 0)
    if cov < 0.5:
        pen(8, f"rosto visível em só {cov:.0%} do trecho (enquadramento por fundo desfocado)")
    # trecho longo sem nenhum rosto numa conversa costuma ser inserção (filme, trailer, reportagem, clipe):
    # pode ser material de TERCEIROS que a licença da fonte não cobre. A IA só lê a transcrição e não vê isso.
    warnings: list[str] = []
    run = longest = 0.0
    step = 1.0 / float(vision.get("fps") or 8.0)
    for smp in vision.get("samples") or []:
        has_people = bool(smp.faces) or getattr(smp, "tiny_faces", 0) > 0   # plano aberto tem gente, só pequena
        run = 0.0 if has_people else run + step
        longest = max(longest, run)
    brun = blongest = 0.0
    for smp in vision.get("samples") or []:
        brun = brun + step if getattr(smp, "boxed", False) else 0.0
        blongest = max(blongest, brun)
    if blongest >= FACELESS_INSERT_S:
        warnings.append(f"trecho de {blongest:.1f}s em outro formato (barras pretas): possível imagem de arquivo "
                        "ou de outro programa; conferir a licença antes de publicar")
        pen(5, f"trecho de {blongest:.1f}s com barras pretas (conferir direitos)")
    tp = vision.get("third_party") or {}
    tlongest = max((y - x for x, y in tp.get("spans") or []), default=0.0)
    if tlongest >= FACELESS_INSERT_S:
        warnings.append(f"trecho de {tlongest:.1f}s com gente de fora do elenco num cenário onde o elenco não aparece: "
                        "possível vídeo de outro canal, reportagem ou filme; conferir a licença antes de publicar")
        pen(5, f"trecho de {tlongest:.1f}s com gente de fora do elenco (conferir direitos)")
    if longest >= FACELESS_INSERT_S:
        warnings.append(f"trecho de {longest:.1f}s sem rosto: possível material de terceiros embutido "
                        "(filme, trailer, reportagem); conferir a licença antes de publicar")
        pen(5, f"trecho de {longest:.1f}s sem rosto (conferir direitos)")
    if signals.get("starts_with_context_word"):
        pen(8, "começa com palavra que depende de contexto anterior")
    if not signals.get("ends_with_sentence", True):
        pen(8, "não termina em final de frase")
    if not caption_positions_ok():
        pen(10, "legenda fora da área segura")
    if captions_count == 0:
        pen(20, "sem legendas")
    cl = checklist(info.duration_s, m, signals, ctx or {})
    return {"quality_score": round(max(0.0, score), 1), "issues": issues, "warnings": warnings,
            "checklist": cl, "checklist_ok": sum(1 for c in cl if c["ok"]), "checklist_total": len(cl),
            "longest_faceless_s": round(longest, 2), "longest_boxed_s": round(blongest, 2),
            "longest_third_party_s": round(tlongest, 2), "third_party_check": tp.get("status", "não rodou"),
            "measured": m,
            "file": {"width": info.width, "height": info.height, "duration_s": info.duration_s, "fps": info.fps,
                     "vcodec": info.vcodec, "acodec": info.acodec, "size_mb": round(path.stat().st_size / 2**20, 2)}}
