"""Transcrição local com faster-whisper (TRX-02), com cache persistente e timestamps por palavra.

- CPU int8 por padrão (decisão do usuário em 2026-12-24: sem CUDA/cuBLAS por enquanto). Para usar GPU no
  futuro (GTX 1070 / cuBLAS instalado): CORTES_WHISPER_DEVICE=cuda e CORTES_WHISPER_COMPUTE=int8 (Pascal não
  tem float16 eficiente).
- Só modelos JÁ baixados (local_files_only): small em <repo>/models/faster-whisper, medium no cache do HF.
- Cache: Transcript(media_id, model) é único; o JSON fica em <data>/transcripts/<sha256>.<modelo>.json.
- Retomada: segmentos parciais são gravados a cada ~60 s de áudio; se a tarefa cair, a próxima tentativa
  continua do último segmento (decodificando o áudio a partir dali), sem recomeçar do zero.
- Dois passos: `small` no vídeo inteiro (análise) e `medium` só na janela de cada corte escolhido
  (transcribe_window), para legendas mais precisas sem pagar o medium no vídeo todo.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ROOT, get_settings
from ..models import MediaAsset, Transcript

REPO_MODELS = ROOT.parent / "models" / "faster-whisper"  # onde o projeto principal já guardou o "small"
_MODELS: dict[tuple, object] = {}

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WhisperConfig:
    size: str = "small"
    device: str = os.environ.get("CORTES_WHISPER_DEVICE", "cpu")
    compute_type: str = os.environ.get("CORTES_WHISPER_COMPUTE", "int8")
    beam_size: int = 5
    cpu_threads: int = int(os.environ.get("CORTES_WHISPER_THREADS", "4"))

    @property
    def tag(self) -> str:
        return f"faster-whisper:{self.size}:{self.compute_type}"


def load_model(cfg: WhisperConfig):
    key = (cfg.size, cfg.device, cfg.compute_type, cfg.cpu_threads)
    if key not in _MODELS:
        from faster_whisper import WhisperModel
        last = None
        for root in (REPO_MODELS, None):  # 1º a pasta do projeto, depois o cache padrão do Hugging Face
            try:
                _MODELS[key] = WhisperModel(cfg.size, device=cfg.device, compute_type=cfg.compute_type,
                                            cpu_threads=cfg.cpu_threads, local_files_only=True,
                                            download_root=str(root) if root else None)
                break
            except Exception as e:  # modelo ausente nesta pasta
                last = e
        else:
            raise RuntimeError(f"modelo whisper '{cfg.size}' não está no disco (não baixamos sem autorização): {last}")
    return _MODELS[key]


def _seg_dict(seg, offset_words: bool = True) -> dict:
    return {"start": round(seg.start, 3), "end": round(seg.end, 3), "text": seg.text.strip(),
            "avg_logprob": round(seg.avg_logprob, 3), "no_speech_prob": round(seg.no_speech_prob, 3),
            "words": [{"w": w.word, "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)}
                      for w in (seg.words or [])]}


SR = 16000


def load_audio(path: str, start: float = 0.0, end: float | None = None):
    """Decodifica o áudio com o ffmpeg direto para memória (float32, 16 kHz, mono).

    Não usamos o decodificador interno do faster-whisper: a versão 1.2.1 chama o PyAV 19 com um argumento que
    não existe mais (metadata_errors). Decodificar só a janela [start, end] também serve para retomar e para o
    2º passo em trechos de corte.
    """
    import subprocess
    import numpy as np
    from ..media.probe import ffmpeg_exe
    args = [ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", str(path)]
    if end is not None:
        args += ["-t", f"{max(0.05, end - start):.3f}"]
    args += ["-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    r = subprocess.run(args, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg não decodificou o áudio: {r.stderr.decode('utf-8', 'replace')[-500:]}")
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _shift(d: dict, offset: float) -> dict:
    if not offset:
        return d
    d["start"], d["end"] = round(d["start"] + offset, 3), round(d["end"] + offset, 3)
    for w in d["words"]:
        w["s"], w["e"] = round(w["s"] + offset, 3), round(w["e"] + offset, 3)
    return d


def run_whisper(path: str, cfg: WhisperConfig, language: str | None = None, start: float = 0.0,
                end: float | None = None, on_segment: Callable[[dict], None] | None = None) -> dict:
    """Transcreve [start, end] de `path`; timestamps devolvidos são ABSOLUTOS (relativos ao arquivo)."""
    model = load_model(cfg)
    audio = load_audio(path, start, end)
    kwargs = dict(language=language or None, word_timestamps=True, vad_filter=True,
                  vad_parameters={"min_silence_duration_ms": 500}, beam_size=cfg.beam_size,
                  condition_on_previous_text=False)  # evita laços de alucinação em áudio longo
    t0 = time.perf_counter()
    segments, info = model.transcribe(audio, **kwargs)
    out = []
    for seg in segments:
        d = _shift(_seg_dict(seg), start)
        out.append(d)
        if on_segment:
            on_segment(d)
    return {"model": cfg.tag, "language": info.language, "language_probability": round(info.language_probability, 3),
            "duration": round(info.duration + start, 3), "seconds": round(time.perf_counter() - t0, 2), "segments": out}


def transcript_path(asset: MediaAsset, cfg: WhisperConfig) -> Path:
    d = get_settings().data_dir / "transcripts"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{asset.sha256}.{cfg.size}-{cfg.compute_type}.json"


def transcribe_asset(s: Session, asset: MediaAsset, cfg: WhisperConfig | None = None,
                     progress: Callable[[float, str], None] | None = None) -> Transcript:
    """Transcreve a mídia inteira (ou devolve o cache). Retoma de onde parou se houver parcial."""
    from ..rights import assert_can_process
    assert_can_process(s, asset, "transcribe")
    cfg = cfg or WhisperConfig()
    cached = s.scalar(select(Transcript).where(Transcript.media_id == asset.id, Transcript.model == cfg.tag))
    if cached and Path(cached.path).is_file():
        return cached
    final = transcript_path(asset, cfg)
    partial = final.with_suffix(".partial.json")
    done: list[dict] = []
    if partial.is_file():
        try:
            done = json.loads(partial.read_text(encoding="utf-8")).get("segments", [])
        except (json.JSONDecodeError, UnicodeDecodeError):
            log.warning("parcial corrompido em %s; recomeçando do zero", partial)
            done = []
    resume_at = done[-1]["end"] if done else 0.0
    duration = asset.duration_s or 1.0
    t0 = time.perf_counter()
    last_flush = [resume_at]

    def on_seg(d: dict) -> None:
        done.append(d)
        if d["end"] - last_flush[0] >= 60:  # grava o parcial a cada ~60 s de áudio
            tmp = partial.with_suffix(".tmp")  # escrita atômica: queda no meio não corrompe o parcial
            tmp.write_text(json.dumps({"segments": done}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(partial)
            last_flush[0] = d["end"]
        if progress:
            progress(min(0.99, d["end"] / duration), f"transcrevendo {d['end']:.0f}/{duration:.0f}s")

    res = run_whisper(asset.path, cfg, language=(asset.language or "")[:2] or None, start=resume_at,
                      on_segment=on_seg)
    res["segments"] = done
    res["resumed_from"] = resume_at
    elapsed = time.perf_counter() - t0
    res["seconds"] = round(elapsed, 2)
    final.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    partial.unlink(missing_ok=True)
    words = sum(len(sg["words"]) for sg in done)
    audio_s = max(0.001, duration - resume_at)
    tr = cached or Transcript(media_id=asset.id, model=cfg.tag)
    tr.language, tr.path, tr.words = res["language"], str(final), words
    tr.seconds, tr.rtf = round(elapsed, 2), round(elapsed / audio_s, 3)
    s.add(tr)
    if not asset.language:
        asset.language = res["language"]
    asset.status = "transcribed"
    s.commit()
    return tr


def load_transcript(tr: Transcript) -> dict:
    return json.loads(Path(tr.path).read_text(encoding="utf-8"))


def transcribe_window(path: str, start: float, end: float, language: str | None, size: str = "medium",
                      cache_key: str | None = None) -> dict:
    """2º passo: re-transcreve só a janela de um corte com um modelo maior (timestamps absolutos).

    cache_key (ex.: sha256 da mídia): guarda o resultado em data/transcripts/windows; re-render do mesmo corte
    não paga a transcrição de novo (~2 min de CPU por corte com medium)."""
    cfg = WhisperConfig(size=size)
    cache = None
    if cache_key:
        d = get_settings().data_dir / "transcripts" / "windows"
        d.mkdir(parents=True, exist_ok=True)
        cache = d / f"{cache_key}.{cfg.size}-{cfg.compute_type}.{start:.2f}-{end:.2f}.{language or 'auto'}.json"
        if cache.is_file():
            try:
                return json.loads(cache.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
    out = run_whisper(path, cfg, language=language, start=start, end=end)
    if cache is not None:
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache)
    return out
