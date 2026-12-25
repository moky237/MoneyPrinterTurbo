"""Produção de um corte, de ponta a ponta: refinamento da transcrição -> EDL -> visão -> câmera -> áudio ->
legendas -> render NVENC -> QA. Mede o tempo de cada etapa (render_info.timings) — números reais, sem estimativa.
"""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from sqlalchemy.orm import Session

from ..analysis.segment import clip_signals, ends_with_sentence, starts_with_context_word
from ..analysis.units import build_units, flatten_words
from ..clock import utcnow
from ..config import get_settings
from ..db import audit
from ..models import Channel, Clip, License, MediaAsset, Transcript
from ..media.probe import nvenc_status
from ..rights import assert_can_process
from ..storage import require_free_space
from ..transcribe.whisper import load_transcript, transcribe_window
from . import audio as audio_mod
from . import camera, captions, qa, vision
from .edl import build_edl
from .render import render

log = logging.getLogger("cortes.produce")


def _inside(w: dict, a: float, b: float) -> bool:
    """Palavra pertence ao corte se o MEIO dela está dentro: o marcador cortado do começo ("E", "Então") não volta
    pela margem, e a palavra de borda não entra pela metade."""
    return a <= (w["s"] + w["e"]) / 2 <= b


def _words_in(transcript: dict, a: float, b: float) -> list[dict]:
    return [w for sg in transcript["segments"] for w in sg["words"] if _inside(w, a, b)]


ANCHOR_TOL_S = 0.5


def anchor_refined(ref: list[dict], first_pass: list[dict], a: float, b: float) -> list[dict]:
    """Palavras do 2º passo que correspondem ao corte, ancoradas pelo TEXTO da 1ª e da última palavra do 1º passo.

    Os tempos do modelo maior diferem dos do 1º passo em até alguns décimos: filtrar só por tempo tirava a 1ª/última
    palavra real (e o áudio dela, porque a EDL segue as palavras) ou trazia de volta o marcador cortado."""
    from ..trends.signals import normalize
    inside = [i for i, w in enumerate(ref) if _inside(w, a, b)]
    if not first_pass:
        return [ref[i] for i in inside]
    f0, l0 = first_pass[0], first_pass[-1]
    nf, nl = normalize(f0["w"]), normalize(l0["w"])
    ci = [i for i, w in enumerate(ref) if normalize(w["w"]) == nf and abs(w["s"] - f0["s"]) <= ANCHOR_TOL_S]
    cj = [j for j, w in enumerate(ref) if normalize(w["w"]) == nl and abs(w["e"] - l0["e"]) <= ANCHOR_TOL_S]
    i = min(ci, key=lambda k: abs(ref[k]["s"] - f0["s"])) if ci else (inside[0] if inside else None)
    j = min(cj, key=lambda k: abs(ref[k]["e"] - l0["e"])) if cj else (inside[-1] if inside else None)
    if i is None or j is None or j < i:
        return [ref[k] for k in inside]
    return ref[i:j + 1]


def _speech_intervals(words: list[dict], join_gap: float = 0.35) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for w in words:
        if out and w["s"] - out[-1][1] <= join_gap:
            out[-1][1] = w["e"]
        else:
            out.append([w["s"], w["e"]])
    return [(a, b) for a, b in out]


HEAD_S, TAIL_S = 0.05, 0.30   # respiro antes da 1ª e depois da última palavra
GUARD_S = 0.02                # distância mínima da palavra vizinha que ficou fora do corte


def render_window(clip_words: list[dict], all_words: list[dict], start: float, end: float) -> tuple[float, float]:
    """Janela da fonte a decodificar: o corte [start, end] com respiro nas bordas.

    `end` vem do fim da última palavra do 1º passo, que às vezes tem duração ~0 (whisper): cortar ali engolia a
    última palavra (medido: "mar." ficava com 0,018 s). O respiro nunca entra na palavra vizinha que ficou de fora
    (o marcador "E"/"Então" cortado do começo não volta)."""
    before = [w["e"] for w in all_words if w["e"] <= start + 1e-6 and not _inside(w, start, end)]
    after = [w["s"] for w in all_words if w["s"] >= end - 1e-6 and not _inside(w, start, end)]
    lo = max(before) + GUARD_S if before else 0.0
    hi = min(after) - GUARD_S if after else end + 1.0
    first_s = min([start] + [w["s"] for w in clip_words[:1]])
    last_e = max([end] + [w["e"] for w in clip_words[-1:]])
    r0 = max(lo, first_s - HEAD_S) if lo < start else start
    r1 = min(hi, last_e + TAIL_S) if hi > end else end
    return min(r0, start), max(r1, end)


RENDERABLE = {"selected", "approved", "rendered", "failed"}


def short_credit(lic: License | None) -> str:
    if lic is None or not lic.requires_attribution:
        return ""
    txt = lic.attribution_text
    # crédito na tela: autor + licença (o texto completo vai na descrição da publicação)
    if "TV Brasil" in txt and "CC BY" in txt:
        return "Fonte: TV Brasil (EBC) · CC BY 3.0 · editado"
    return txt[:80]


def third_party_in_window(asset: MediaAsset, a: float, b: float) -> dict:
    """Trechos com gente de fora do elenco em outro cenário dentro de [a, b] (varredura do vídeo inteiro, em cache
    desde a seleção). Só olhar o trecho não basta: "elenco" depende do vídeo todo."""
    from ..config import get_settings
    try:
        dur = float(asset.duration_s or 0)
        if dur <= 0:
            from ..media.probe import probe
            dur = probe(asset.path).duration_s
        scan = vision.scan_video(asset.path, dur, get_settings().data_dir / "vision", asset.sha256)
        tp = vision.third_party_faces(scan, dur, qa.FACELESS_INSERT_S)
    except Exception as e:  # sem a varredura: o QA registra que esta checagem não rodou
        return {"status": f"indisponível: {e}", "spans": []}
    inside = [(round(max(a, x), 2), round(min(b, y), 2)) for x, y in tp["spans"] if min(b, y) - max(a, x) > 0]
    return {"status": tp["status"], "spans": inside}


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
    flat = flatten_words(data)
    units = build_units(flat)
    start, end = clip.start_s, clip.end_s
    settings = get_settings()
    out_dir = settings.data_dir / "renders" / f"media-{asset.id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    require_free_space(out_dir, needed_gb=0.3)
    work = settings.data_dir / "tmp" / f"clip-{clip.id}"
    work.mkdir(parents=True, exist_ok=True)

    # 1) 2º passo da transcrição na janela do corte (legenda mais fiel); cai para o small se falhar
    t0 = time.perf_counter()
    words, refine_used = _words_in(data, start, end), "small"
    if refine_model:
        try:
            ref = transcribe_window(asset.path, max(0.0, start - 0.4), end + 0.4, (asset.language or "")[:2] or None,
                                    size=refine_model, cache_key=asset.sha256)
            rw = anchor_refined([w for sg in ref["segments"] for w in sg["words"]], words, start, end)
            if rw and 0.6 <= len(rw) / max(1, len(words)) <= 1.5:  # proteção contra alucinação/perda grande
                words, refine_used = rw, refine_model
        except Exception as e:  # modelo ausente/erro: segue com a transcrição do 1º passo
            log.warning("refinamento falhou: %s", e)
    step("transcricao_refino", t0)

    # 2) EDL (remoção de pausas)
    t0 = time.perf_counter()
    all_small = [w for sg in data["segments"] for w in sg["words"]]
    start, end = render_window(words, all_small, start, end)   # a partir daqui: janela com respiro
    edl = build_edl(words, start, end, asset.fps or 30.0, remove_pauses=remove_pauses)
    step("edl", t0)

    # 3) visão + câmera
    t0 = time.perf_counter()
    vis = vision.analyze(asset.path, start, end, _speech_intervals(words))
    vis["third_party"] = third_party_in_window(asset, start, end)
    keys = camera.plan(vis["samples"], asset.width, asset.height, mode=layout_mode)
    step("visao_camera", t0)

    # 4) áudio
    t0 = time.perf_counter()
    wav = work / "audio.wav"
    aud = audio_mod.render_audio(asset.path, start, end - start + 0.1, edl, wav)
    step("audio", t0)

    # 5) legendas no tempo de saída
    t0 = time.perf_counter()
    edits = dict(clip.edits or {})
    cap_words, fixes_used = captions.apply_fixes(words, edits.get("caption_fixes"))
    out_words = []
    for w in cap_words:
        a, b = edl.map_clamped(w["s"] - start), edl.map_clamped(w["e"] - start)
        if b - a >= 0.03:
            out_words.append({"w": w["w"], "s": a, "e": b})
    # crédito da licença que vale AGORA (a da ingestão pode ter sido substituída)
    lic = s.get(License, decision.license_id) if decision.license_id else None
    chan = s.get(Channel, clip.channel_id) if clip.channel_id else None
    style, style_name = captions.style_for(chan.settings if chan else None, edits)
    ass = captions.build_ass(out_words, edl.duration, st=style, hook=clip.hook, credit=short_credit(lic))
    step("legendas", t0)

    # 6) render
    t0 = time.perf_counter()
    # nome com versão: no Windows, o arquivo anterior pode estar aberto no player do painel (não dá p/ sobrescrever)
    version = int((clip.render_info or {}).get("version") or 0) + 1
    previous = [clip.render_path, clip.thumb_path]
    out = out_dir / f"clip-{clip.id}-v{version}.mp4"
    res = render(asset.path, start, asset.width, asset.height, asset.fps or 30.0, keys, edl, wav, ass, out, work)
    step("render", t0)

    # 7) QA
    t0 = time.perf_counter()
    sig = clip_signals(units, clip.first_unit, clip.last_unit, flat)
    if out_words:   # borda medida no que vai ao ar (palavras da legenda final), não na seleção
        sig = {**sig, "starts_with_context_word": starts_with_context_word(" ".join(w["w"] for w in out_words)),
               "ends_with_sentence": ends_with_sentence(out_words[-1]["w"]), "edges_from": "legenda final"}
    report = qa.check(out, edl.duration, vis, sig, ass.count("Dialogue: 1,"),
                      ctx={"out_words": out_words, "style": style, "hook": clip.hook, "title": clip.title,
                           "credit": short_credit(lic), "credit_required": bool(lic and lic.requires_attribution)})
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
        "layouts": layouts, "audio": aud, "rendered_at": utcnow().isoformat(), "version": version,
        "caption_style": style_name, "caption_fixes_applied": fixes_used,
        # palavras como saíram da transcrição (tempo na FONTE): base para o editor de legenda do painel
        "caption_words": [{"w": w["w"], "s": round(w["s"], 2)} for w in words]})
    edits["dirty"] = False
    clip.edits = edits
    clip.status = "rendered"
    audit(s, "clip.rendered", entity_type="clip", entity_id=str(clip.id), quality=report["quality_score"])
    s.commit()
    shutil.rmtree(work, ignore_errors=True)
    for old in previous:   # versão anterior: apagada se ninguém estiver com ela aberta (senão a limpeza pega depois)
        if old and Path(old).resolve() not in (out.resolve(), Path(res.thumb).resolve()):
            try:
                if Path(old).resolve().is_relative_to(settings.data_dir.resolve()):
                    Path(old).unlink(missing_ok=True)
            except OSError:
                pass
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

