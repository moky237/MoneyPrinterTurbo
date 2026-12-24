"""Motor audiovisual com mídia SINTÉTICA gerada pelo ffmpeg (sem material de terceiros)."""
import subprocess

import pytest

from cortes.edit import camera, captions
from cortes.edit.edl import build_edl
from cortes.edit.vision import Face, Sample


def test_edl_snaps_to_frames_and_removes_long_pauses():
    words = [{"w": "a", "s": 10.00, "e": 10.40}, {"w": "b", "s": 10.45, "e": 10.90},
             {"w": "c", "s": 12.50, "e": 13.00}]  # pausa de 1,6 s entre b e c
    edl = build_edl(words, 10.0, 14.0, 30.0)
    assert len(edl.segments) == 2
    for a, b in edl.segments:
        assert abs(a * 30 - round(a * 30)) < 1e-6 and abs(b * 30 - round(b * 30)) < 1e-6
    assert edl.duration < 4.0 - 1.2  # removeu ~1,4 s
    assert edl.map_time(1.5) is None and edl.map_time(0.2) == pytest.approx(0.2)
    full = build_edl(words, 10.0, 14.0, 30.0, remove_pauses=False)
    assert full.segments == [(0.0, 4.0)]


def test_caption_pages_and_safe_area():
    words = [{"w": w, "s": i * 0.3, "e": i * 0.3 + 0.25} for i, w in enumerate(
        "Isso mudou completamente a minha vida, sabe? Eu não esperava.".split())]
    pages = captions.paginate(words, captions.CaptionStyle())
    assert all(len(p) <= 3 for p in pages) and all(sum(len(x["txt"]) + 1 for x in p) - 1 <= 18 for p in pages)
    assert any(p[-1]["txt"].endswith("VIDA,") for p in pages)  # pontuação fecha a página
    ass = captions.build_ass(words, 5.0, hook="Ele não esperava isso", credit="Fonte: X · CC BY")
    assert ass.count("Dialogue: 1,") == len(words) and "Style: Hook" in ass and "Fonte: X" in ass
    assert captions.caption_positions_ok()


def _smp(t, faces, active=-1, shot=0):
    return Sample(t=t, faces=faces, shot=shot, speaking=True, active_track=active)


def test_camera_follows_speaker_with_hysteresis_and_splits_on_rapid_turns():
    A = lambda: Face(0.15, 0.3, 0.1, 0.2, 0.9, track=0)
    B = lambda: Face(0.75, 0.3, 0.1, 0.2, 0.9, track=1)
    # A fala 3 s, B interrompe 0,25 s (não troca), depois B fala 3 s (troca)
    ss = [_smp(i / 8, [A(), B()], 0) for i in range(24)]
    ss += [_smp(3 + i / 8, [A(), B()], 1) for i in range(2)]
    ss += [_smp(3.25 + i / 8, [A(), B()], 0) for i in range(8)]
    ss += [_smp(4.25 + i / 8, [A(), B()], 1) for i in range(24)]
    keys = camera.plan(ss, 1920, 1080)
    tracks = [k.track for k in keys]
    assert all(k.layout == "single" for k in keys)
    assert tracks[0] == 0 and tracks[-1] == 1 and tracks[26] == 0  # a interrupção curta não trocou
    assert keys[0].cx < 0.3 and keys[-1].cx > 0.7
    # alternância rápida -> tela dividida
    rapid = [_smp(i / 8, [A(), B()], (i // 10) % 2) for i in range(64)]  # turnos de 1,25 s
    assert {k.layout for k in camera.plan(rapid, 1920, 1080)} == {"split"}
    # sem rosto -> fit; dois rostos próximos -> um recorte com os dois
    assert {k.layout for k in camera.plan([_smp(i / 8, []) for i in range(10)], 1920, 1080)} == {"fit"}
    near = [_smp(i / 8, [Face(0.42, 0.3, 0.06, 0.12, 0.9, track=0), Face(0.52, 0.3, 0.06, 0.12, 0.9, track=1)], 0)
            for i in range(16)]
    k = camera.plan(near, 1920, 1080)
    assert all(x.layout == "single" for x in k) and 0.45 < k[-1].cx < 0.55


def test_render_synthetic_clip_end_to_end(tmp_path):
    from cortes.edit import audio as audio_mod
    from cortes.edit import qa
    from cortes.edit.render import render
    from cortes.media.probe import ffmpeg_exe, probe
    src = tmp_path / "src.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=300:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(src)], check=True)
    words = [{"w": "teste", "s": 1.0, "e": 1.5}, {"w": "um", "s": 1.6, "e": 1.9}, {"w": "dois.", "s": 3.5, "e": 4.2}]
    edl = build_edl(words, 0.5, 5.0, 30.0)
    wav = tmp_path / "a.wav"
    audio_mod.render_audio(str(src), 0.5, 4.6, edl, wav)
    ow = [{"w": w["w"], "s": edl.map_clamped(w["s"] - 0.5), "e": edl.map_clamped(w["e"] - 0.5)} for w in words]
    ass = captions.build_ass(ow, edl.duration, hook="Teste")
    keys = [camera.Key(t=0, layout="fit")]
    out = tmp_path / "out.mp4"
    res = render(str(src), 0.5, 640, 360, 30.0, keys, edl, wav, ass, out, tmp_path / "work")
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920) and info.has_audio
    assert abs(info.duration_s - edl.duration) < 0.25 and res.thumb.is_file()
    m = qa.measure(out)
    assert m["lufs"] is not None
    # QA: 4 s sem rosto (inserção de filme/reportagem?) gera alerta de direitos para revisão humana
    faceless = {"fps": 8.0, "face_coverage": 0.2,
                "samples": [Sample(t=i / 8, faces=[], shot=0) for i in range(32)]}
    rep = qa.check(out, edl.duration, faceless, {"ends_with_sentence": True}, 3)
    assert rep["warnings"] and "terceiros" in rep["warnings"][0] and rep["longest_faceless_s"] >= 3.9
    with_face = {"fps": 8.0, "face_coverage": 1.0,
                 "samples": [Sample(t=i / 8, faces=[Face(0.4, 0.3, 0.1, 0.2, 0.9)], shot=0) for i in range(32)]}
    assert qa.check(out, edl.duration, with_face, {"ends_with_sentence": True}, 3)["warnings"] == []
    wide = {"fps": 8.0, "face_coverage": 0.0,   # plano muito aberto: rostos minúsculos não são "inserção"
            "samples": [Sample(t=i / 8, faces=[], shot=0, tiny_faces=2) for i in range(32)]}
    assert qa.check(out, edl.duration, wide, {"ends_with_sentence": True}, 3)["warnings"] == []
    archive = {"fps": 8.0, "face_coverage": 1.0,  # imagem de arquivo 4:3 COM gente: o alerta vem das barras
               "samples": [Sample(t=i / 8, faces=[Face(0.4, 0.3, 0.1, 0.2, 0.9)], shot=0, boxed=True)
                           for i in range(32)]}
    rep = qa.check(out, edl.duration, archive, {"ends_with_sentence": True}, 3)
    assert len(rep["warnings"]) == 1 and "barras pretas" in rep["warnings"][0] and rep["longest_boxed_s"] >= 3.9


def test_render_info_is_json_safe_with_numpy_values():
    import json

    import numpy as np

    from cortes.edit.produce import _jsonable
    out = _jsonable({"a": np.float32(0.5), "b": [np.int64(3), (np.float64(1.0),)], "c": np.array([1, 2]),
                     "d": float("nan")})
    assert json.dumps(out) == '{"a": 0.5, "b": [3, [1.0]], "c": [1, 2], "d": null}'


def test_shot_cut_detected_when_background_is_the_same():
    """Close e plano aberto no mesmo estúdio têm histograma parecido; a diferença de pixels pega o corte."""
    import numpy as np

    from cortes.edit.vision import _hist, is_shot_cut
    green = np.zeros((360, 640, 3), np.uint8); green[:] = (60, 200, 60)
    close = green.copy(); close[40:360, 120:520] = (20, 20, 20); close[40:200, 230:410] = (40, 70, 130)  # corpo + rosto
    wide = green.copy(); wide[200:360, :] = (150, 210, 220)                                             # piso claro
    wide[150:175, 180:200] = (40, 70, 130); wide[150:175, 460:480] = (40, 70, 130)
    moved = close.copy(); moved[60:330, 226:426] = close[60:330, 220:420]   # gesto: desloca 6 px
    th = lambda im: __import__("cv2").resize(__import__("cv2").cvtColor(im, __import__("cv2").COLOR_BGR2GRAY), (64, 36))
    assert is_shot_cut(_hist(close), _hist(wide), th(close), th(wide))
    assert not is_shot_cut(_hist(close), _hist(moved), th(close), th(moved))


@pytest.mark.parametrize("shape", [(1920, 1080, 3), (1280, 720, 3), (1080, 1080, 3), (1080, 1920, 3), (480, 640, 3)])
def test_fit_layout_handles_any_source_aspect(shape):
    """Revisão: fonte vertical (celular, tela) sem rosto cai no layout fit e quebrava o render."""
    import numpy as np

    from cortes.edit.camera import Key
    from cortes.edit.render import OUT_H, OUT_W, compose
    out = compose(np.full(shape, 128, np.uint8), Key(t=0, layout="fit"))
    assert out.shape == (OUT_H, OUT_W, 3)


def test_nvenc_status_reads_stderr_not_only_exit_code(monkeypatch):
    """ffmpeg 9 com driver antigo: o encoder não abre; a checagem precisa enxergar isso e dar o motivo."""
    import subprocess as sp

    from cortes.media import probe
    probe.nvenc_status.cache_clear()
    err = (b"[h264_nvenc @ 0x1] Driver does not support the required nvenc API version. Required: 13.1 Found: 12.2\n"
           b"[vost#0:0/h264_nvenc @ 0x2] Error while opening encoder\n")
    monkeypatch.setattr(sp, "run", lambda *a, **k: sp.CompletedProcess(a, 0, b"", err))
    ok, why = probe.nvenc_status()
    probe.nvenc_status.cache_clear()
    assert not ok and "13.1" in why


def test_camera_keeps_face_inside_crop_on_fast_head_turn():
    """Virada brusca de cabeça: a câmera suavizada não pode deixar o rosto sair do recorte (achado na demo real)."""
    crop_w = (1080 * 9 / 16) / 1920
    xs = [0.45] * 16 + [0.45 + 0.03 * i for i in range(1, 6)] + [0.60] * 16    # 0,15 da largura em 0,6 s
    ss = [_smp(i / 8, [Face(x - 0.09, 0.2, 0.18, 0.35, 0.9, track=0)], 0) for i, x in enumerate(xs)]
    keys = camera.plan(ss, 1920, 1080)
    for k, x in zip(keys, xs):
        half = crop_w / k.zoom / 2
        assert k.cx - half <= x - 0.09 and x + 0.09 <= k.cx + half, (k.t, k.cx, x)
    # termina enquadrada (a zona morta evita correção de micro-movimento)
    assert keys[-1].cx == pytest.approx(0.60, abs=camera.DEAD_ZONE)   # para dentro da zona morta
