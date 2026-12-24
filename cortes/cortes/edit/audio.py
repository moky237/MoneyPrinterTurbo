"""Áudio do corte (EDT-04): aplica a EDL com microfades, filtro leve e loudnorm em 2 passos (-14 LUFS, -1,5 dBTP).

-14 LUFS: alvo usual de plataformas de streaming (oficial no Spotify; para YouTube/TikTok é prática comum
citada por fontes secundárias, R4). Configurável por canal.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..media.probe import run_ffmpeg
from .edl import EDL

TARGET_I, TARGET_TP, TARGET_LRA = -14.0, -1.5, 11.0
FADE = 0.012


def _graph(edl: EDL, pre: str = "highpass=f=70") -> str:
    parts, labels = [], []
    for k, (a, b) in enumerate(edl.segments):
        d = b - a
        parts.append(f"[0:a]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={FADE},afade=t=out:st={max(0.0, d - FADE):.4f}:d={FADE}[a{k}]")
        labels.append(f"[a{k}]")
    parts.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1,{pre}[cat]")
    return ";".join(parts)


def render_audio(src: str, clip_start: float, clip_dur: float, edl: EDL, out_wav: Path) -> dict:
    base = ["-ss", f"{clip_start:.3f}", "-t", f"{clip_dur:.3f}", "-i", str(src)]
    g = _graph(edl)
    # passo 1: medir
    r = run_ffmpeg(base + ["-filter_complex", g + f";[cat]loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={TARGET_LRA}:"
                                                  "print_format=json[out]", "-map", "[out]", "-f", "null", "-"])
    txt = r.stderr.decode("utf-8", "replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", txt, re.S)
    meas = json.loads(m.group(0)) if m else None
    if meas:
        ln = (f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={TARGET_LRA}:measured_I={meas['input_i']}:"
              f"measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
              f"offset={meas['target_offset']}:linear=true")
    else:
        ln = f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={TARGET_LRA}"
    run_ffmpeg(["-y"] + base + ["-filter_complex", g + f";[cat]{ln},aresample=48000[out]", "-map", "[out]",
                                "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)])
    return {"measured": meas, "segments": len(edl.segments)}
