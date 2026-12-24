"""Produção de um corte, de ponta a ponta: refinamento da transcrição -> EDL -> visão -> câmera -> áudio ->
legendas -> render NVENC -> QA. Mede o tempo de cada etapa (render_info.timings) — números reais, sem estimativa.
"""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from sqlalchemy.orm import Session

from ..analysis.segment import clip_signals
from ..analysis.units import build_units, flatten_words
from ..clock import utcnow
from ..config import get_settings
from ..db import audit
from ..models import Clip, License, MediaAsset, Transcript
from ..media.probe import nvenc_status
from ..rights import assert_can_process
from ..storage import require_free_space
from ..transcribe.whisper import load_transcript, transcribe_window
from . import audio as audio_mod
from . import camera, captions, qa, vision
from .edl import build_edl
from .render import render

log = logging.getLogger("cortes.produce")


def _words_in(transcript: dict, a: float, b: float) -> list[dict]:
    return [w for sg in transcript["segments"] for w in sg["words"] if w["e"] > a and w["s"] < b]


def _speech_intervals(words: list[dict], join_gap: float = 0.35) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for w in words:
        if out and w["s"] - out[-1][1] <= join_gap:
            out[-1][1] = w["e"]
        else:
            out.append([w["s"], w["e"]])
    return [(a, b) for a, b in out]


RENDERABLE = {"selected", "approved", "rendered", "failed"}


def short_credit(lic: License | None) -> str:
    if lic is None or not lic.requires_attribution:
        return ""
    txt = lic.attribution_text
    # crédito na tela: autor + licença (o texto completo vai na descrição da publicação)
    if "TV Brasil" in txt and "CC BY" in txt:
        return "Fonte: TV Brasil (EBC) · CC BY 3.0 · editado"
    return txt[:80]


def produce_clip(s: Session, clip: Clip, refine_model: str | None = "medium", remove_pauses: bool = True,
                 layout_mode: str = "auto", progress=None) -> Clip:
    timings: dict[str, float] = {}
    t_all = time.perf_counter()

    def step(name: str, t0: float):
        timings[name] = round(time.perf_counter() - t0, 2)
        if progress:
            progress(len(timings) / 8, name)

    if clip.status not in RENDERABLE:
        raise ValueError(f"corte #{clip.id} está '{clip.status}'; só se renderiza corte selecionado ou aprovado")
    asset = s.get(MediaAsset, clip.media_id)
    decision = assert_can_process(s, asset, "render")
    tr = s.query(Transcript).filter_by(media_id=asset.id).order_by(Transcript.id).first()
    data = load_transcript(tr)
    units = build_units(flatten_words(data))
    start, end = clip.start_s, clip.end_s
    settings = get_settings()
    out_dir = settings.data_dir / "renders" / f"media-{asset.id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    require_free_space(out_dir, needed_gb=0.3)
    work = settings.data_dir / "tmp" / f"clip-{clip.id}"
    work.mkdir(parents=True, exist_ok=True)

    # 1) 2º passo da transcrição na janela do corte (legenda mais fiel); cai para o small se falhar
    t0 = time.perf_counter()
    words, refine_used = _words_in(data, start - 0.05, end + 0.05), "small"
    if refine_model:
        try:
            ref = transcribe_window(asset.path, max(0.0, start - 0.4), end + 0.4, (asset.language or "")[:2] or None,
                                    size=refine_model, cache_key=asset.sha256)
            rw = [w for sg in ref["segments"] for w in sg["words"] if w["e"] > start - 0.05 and w["s"] < end + 0.05]
            if rw and 0.6 <= len(rw) / max(1, len(words)) <= 1.5:  # proteção contra alucinação/perda grande
                words, refine_used = rw, refine_model
        except Exception as e:  # modelo ausente/erro: segue com a transcrição do 1º passo
            log.warning("refinamento falhou: %s", e)
    step("transcricao_refino", t0)

    # 2) EDL (remoção de pausas)
    t0 = time.perf_counter()
    edl = build_edl(words, start, end, asset.fps or 30.0, remove_pauses=remove_pauses)
    step("edl", t0)

    # 3) visão + câmera
    t0 = time.perf_counter()
    vis = vision.analyze(asset.path, start, end, _speech_intervals(words))
    keys = camera.plan(vis["samples"], asset.width, asset.height, mode=layout_mode)
    step("visao_camera", t0)

    # 4) áudio
    t0 = time.perf_counter()
    wav = work / "audio.wav"
    aud = audio_mod.render_audio(asset.path, start, end - start + 0.1, edl, wav)
    step("audio", t0)

    # 5) legendas no tempo de saída
    t0 = time.perf_counter()
    out_words = []
    for w in words:
        a, b = edl.map_clamped(w["s"] - start), edl.map_clamped(w["e"] - start)
        if b - a >= 0.03:
            out_words.append({"w": w["w"], "s": a, "e": b})
    # crédito da licença que vale AGORA (a da ingestão pode ter sido substituída)
    lic = s.get(License, decision.license_id) if decision.license_id else None
    ass = captions.build_ass(out_words, edl.duration, hook=clip.hook, credit=short_credit(lic))
    step("legendas", t0)

    # 6) render
    t0 = time.perf_counter()
    out = out_dir / f"clip-{clip.id}.mp4"
    res = render(asset.path, start, asset.width, asset.height, asset.fps or 30.0, keys, edl, wav, ass, out, work)
    step("render", t0)

    # 7) QA
    t0 = time.perf_counter()
    sig = clip_signals(units, clip.first_unit, clip.last_unit)
    report = qa.check(out, edl.duration, vis, sig, ass.count("Dialogue: 1,"))
    step("qa", t0)

    layouts: dict[str, int] = {}
    for k in keys:
        layouts[k.layout] = layouts.get(k.layout, 0) + 1
    clip.render_path, clip.thumb_path = str(out), str(res.thumb)
    report = _jsonable(report)
    clip.quality_score, clip.qa = report["quality_score"], report
    clip.render_info = _jsonable({
        "timings_s": timings, "total_s": round(time.perf_counter() - t_all, 2), "encoder": res.encoder,
        "frames": res.frames,
        "encoder_fallback_reason": "" if "nvenc" in res.encoder else nvenc_status()[1], "source_duration_s": round(end - start, 2), "output_duration_s": round(edl.duration, 2),
        "pauses_removed_s": round((end - start) - edl.duration, 2), "edl_segments": len(edl.segments),
        "refine_model": refine_used, "words": len(out_words), "vision": {k: v for k, v in vis.items() if k != "samples"},
        "layouts": layouts, "audio": aud, "rendered_at": utcnow().isoformat()})
    clip.status = "rendered"
    audit(s, "clip.rendered", entity_type="clip", entity_id=str(clip.id), quality=report["quality_score"])
    s.commit()
    shutil.rmtree(work, ignore_errors=True)
    return clip


def _jsonable(obj):
    """Converte tipos numpy (float32, int64, arrays) para tipos nativos antes de gravar em coluna JSON."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "tolist"):  # numpy escalar ou array
        return _jsonable(obj.tolist())
    if isinstance(obj, float) and obj != obj:  # NaN não é JSON válido
        return None
    return obj

