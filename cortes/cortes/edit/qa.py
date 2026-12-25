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


def check(path: Path, expected_s: float, vision: dict, signals: dict, captions_count: int) -> dict:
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
    return {"quality_score": round(max(0.0, score), 1), "issues": issues, "warnings": warnings,
            "longest_faceless_s": round(longest, 2), "longest_boxed_s": round(blongest, 2),
            "longest_third_party_s": round(tlongest, 2), "third_party_check": tp.get("status", "não rodou"),
            "measured": m,
            "file": {"width": info.width, "height": info.height, "duration_s": info.duration_s, "fps": info.fps,
                     "vcodec": info.vcodec, "acodec": info.acodec, "size_mb": round(path.stat().st_size / 2**20, 2)}}
