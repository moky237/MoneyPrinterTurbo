"""Metadados de mídia via PyAV (não há ffprobe nesta máquina) e caminho do ffmpeg (imageio-ffmpeg, com NVENC)."""
from __future__ import annotations

import functools
import os
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@functools.lru_cache(maxsize=1)
def ffmpeg_exe() -> str:
    """CORTES_FFMPEG aponta outro binário; senão, o do imageio-ffmpeg (versão fixada em requirements.txt)."""
    override = os.environ.get("CORTES_FFMPEG", "").strip()
    if override:
        if not Path(override).is_file():
            raise FileNotFoundError(f"CORTES_FFMPEG não existe: {override}")
        return override
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@functools.lru_cache(maxsize=1)
def nvenc_status() -> tuple[bool, str]:
    """Testa de verdade (encoder listado não garante GPU/driver): codifica 1 s sintético. Devolve (ok, motivo)."""
    try:
        r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=256x256:d=1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                           capture_output=True, timeout=60)
        err = r.stderr.decode("utf-8", "replace")
        # o ffmpeg pode sair com 0 mesmo sem abrir o encoder: o texto de erro é o que vale
        if r.returncode != 0 or "Error while opening encoder" in err or "does not support" in err:
            reason = next((ln.split("] ", 1)[-1] for ln in err.splitlines() if "nvenc" in ln.lower()), err[:200])
            return False, reason.strip()
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def nvenc_available() -> bool:
    return nvenc_status()[0]


@dataclass
class MediaInfo:
    duration_s: float
    width: int
    height: int
    fps: float
    has_audio: bool
    has_video: bool
    vcodec: str = ""
    acodec: str = ""
    sample_rate: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def probe(path: str | Path) -> MediaInfo:
    import av
    with av.open(str(path)) as c:
        v = next((st for st in c.streams if st.type == "video"), None)
        a = next((st for st in c.streams if st.type == "audio"), None)
        dur = float(c.duration / 1_000_000) if c.duration else 0.0
        if not dur:
            for st in (v, a):
                if st is not None and st.duration and st.time_base:
                    dur = max(dur, float(st.duration * st.time_base))
        fps = float(v.average_rate) if v is not None and v.average_rate else 0.0
        return MediaInfo(duration_s=round(dur, 3), width=v.codec_context.width if v else 0,
                         height=v.codec_context.height if v else 0, fps=round(fps, 3), has_audio=a is not None,
                         has_video=v is not None, vcodec=v.codec_context.name if v else "",
                         acodec=a.codec_context.name if a else "", sample_rate=a.codec_context.sample_rate if a else 0)


def run_ffmpeg(args: list[str], timeout: float | None = None) -> subprocess.CompletedProcess:
    """Roda o ffmpeg e levanta erro com o fim do stderr (diagnóstico) se falhar."""
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", *args], capture_output=True, timeout=timeout)
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace")[-1500:]
        raise RuntimeError(f"ffmpeg falhou ({r.returncode}): {tail}")
    return r
