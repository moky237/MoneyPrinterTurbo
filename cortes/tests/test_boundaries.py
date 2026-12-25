"""Bordas do corte (SEL-09), trechos sem ninguém em cena na seleção e split do plano aberto."""
import json
import subprocess

import pytest

from cortes.analysis.boundaries import Constraints, lead_trim, refine_bounds
from cortes.analysis.segment import clip_signals, deterministic_adjustment, starts_with_context_word
from cortes.analysis.units import build_units, flatten_words
from cortes.edit import camera
from cortes.edit.vision import Face, Sample, assign_tracks, faceless_spans, people_coverage


def _transcript(sentences, wdur=0.3, gap=0.05, pause=0.6):
    t, words = 0.0, []
    for sent in sentences:
        sent, pz = sent if isinstance(sent, tuple) else (sent, pause)   # (frase, pausa depois)
        for w in sent.split():
            words.append({"w": w, "s": round(t, 3), "e": round(t + wdur, 3), "p": 0.9})
            t += wdur + gap
        t += pz
    return {"segments": [{"start": 0, "end": t, "text": "", "words": words}]}


def _units(sentences):
    words = flatten_words(_transcript(sentences))
    return words, build_units(words)


# ------------------------------------------------------------------ marcador de discurso no começo
@pytest.mark.parametrize("text,n", [
    ("E você aproveitou essa história tão delicada", 1),
    ("Então eu falei, e se eu fizesse o seguinte", 1),
    ("Então assim, era uma coisa de além", 2),
    ("Só que a história dura três minutos", 2),
    ("E aí eu fui lá e fiz", 2),
    ("É muito interessante isso que você falou", 0),   # verbo "é", não o conectivo
    ("Ele disse que não ia voltar nunca", 0),           # pronome depende de contexto: não se corta
    ("Assim como ela, eu também comecei cedo", 0),      # "assim" sem vírgula é conteúdo
    ("E sim", 0),                                       # sobraria quase nada
])
def test_lead_trim_only_cuts_discourse_markers(text, n):
    assert lead_trim(text.split()) == n


def test_signals_skip_marker_and_move_start():
    words, units = _units(["E você aproveitou essa história para falar de um tema difícil.",
                           "Foi um jeito delicado de tratar o assunto."])
    plain = clip_signals(units, 0, 1)
    sig = clip_signals(units, 0, 1, words)
    assert plain["starts_with_context_word"] and not sig["starts_with_context_word"]
    assert sig["lead_trim_words"] == 1 and sig["text"].startswith("você aproveitou")
    assert words[0].e <= sig["start"] <= words[1].s and sig["duration"] < plain["duration"]
    assert not starts_with_context_word("É muito bom.") and starts_with_context_word("Ele foi embora.")


# ------------------------------------------------------------------ busca da melhor borda
def _score(units, words, min_s=1.0, max_s=60.0):
    def score(x, y):
        sg = clip_signals(units, x, y, words)
        return (sg, *deterministic_adjustment(sg, min_s, max_s))
    return score


def test_refine_keeps_good_start_and_fixes_only_the_end():
    sents = ["Qual foi a coisa mais difícil da sua carreira?", "Foi recomeçar do zero depois da falência.",
             ("Eu perdi tudo que eu tinha naquela época,", 1.0), "mas aprendi a valorizar cada pequena vitória.",
             ("Ele falou isso e foi embora", 1.0), "Depois disso nada foi igual."]
    words, units = _units(sents)
    c = Constraints(0, len(units) - 1, 1.0, 60.0)
    res, _ = refine_bounds(units, words, 0, 2, c, _score(units, words))   # termina em vírgula
    assert res["first"] == 0                       # a pergunta que abre o tema fica
    assert res["last"] == 3 and res["signals"]["ends_with_sentence"] and res["changed"]


def test_refine_avoids_faceless_span_or_rejects():
    sents = [f"Frase número {i} sobre o mesmo assunto importante." for i in range(10)]
    words, units = _units(sents)
    u = units
    # inserção sem ninguém em cena na última frase do trecho escolhido: encurta e foge dela
    c = Constraints(0, 9, 1.0, 60.0, blocked_spans=[(u[5].start + 0.2, u[5].end)])
    res, _ = refine_bounds(units, words, 2, 5, c, _score(units, words))
    assert res is not None and res["last"] <= 4 and res["first"] >= 2 and "sem ninguém" in res["changed"]
    # inserção bem no meio: não dá para fugir sem perder metade do trecho -> rejeita com o motivo
    c2 = Constraints(0, 9, 1.0, 60.0, blocked_spans=[(u[4].start, u[5].end)])
    res2, why = refine_bounds(units, words, 3, 6, c2, _score(units, words))
    assert res2 is None and "sem ninguém em cena" in why and "terceiros" in why


def test_refine_does_not_turn_a_short_pick_into_another_clip():
    sents = [f"Frase número {i} sobre o mesmo assunto importante." for i in range(6)]
    words, units = _units(sents)
    c = Constraints(0, 5, 8.0, 60.0)               # uma frase (~3 s) é curta demais
    res, why = refine_bounds(units, words, 3, 3, c, _score(units, words, 8.0, 60.0))
    assert res is None and "duração" in why


# ------------------------------------------------------------------ seleção com trechos sem ninguém em cena
def test_selection_avoids_faceless_spans(s, tmp_path):
    from cortes.llm import LLMRouter
    from cortes.models import Clip
    from cortes.selection import pipeline
    from test_phase3 import SENTS, FakeProvider, _asset_with_transcript, selection_script

    a, tr = _asset_with_transcript(s, tmp_path, SENTS)
    words = flatten_words(json.loads(open(tr.path, encoding="utf-8").read()))
    units = build_units(words)
    span = (units[8].start, units[9].end)           # inserção dentro de "Repetição do mesmo texto" (u6-u11)
    main, judge = FakeProvider(selection_script), FakeProvider(selection_script)
    cfg = pipeline.SelectionConfig(min_s=8, max_s=40, keep_threshold=50, min_clips=1)
    an = pipeline.select_clips(s, a, tr, LLMRouter(s, roles={"main": main, "judge": judge}, max_calls_day=50),
                               cfg, faceless=[span])
    prop = next(r for r in main.seen if r.purpose == "propose")
    assert "SEM NINGUÉM EM CENA" in prop.prompt and "u8-u9" in prop.prompt
    assert an.stats["visual_check"]["faceless_spans"] == [span]
    for c in s.query(Clip).filter_by(analysis_id=an.id):
        ov = min(c.end_s, span[1]) - max(c.start_s, span[0])
        assert ov < 1.0, f"corte {c.title} entrou no trecho sem ninguém em cena"
    reasons = " ".join(x["reason"] for x in an.stats["rejected_by_code"])
    assert "sem ninguém em cena" in reasons or any(
        "sem ninguém" in (c.components.get("bounds_changed") or "") for c in s.query(Clip).filter_by(analysis_id=an.id))


def test_selection_visual_check_off_for_missing_file(s, tmp_path):
    from cortes.selection.pipeline import SelectionConfig, visual_check
    from test_phase3 import SENTS, _asset_with_transcript
    a, _ = _asset_with_transcript(s, tmp_path, SENTS)
    spans, info = visual_check(a, SelectionConfig())
    assert spans == [] and info["status"].startswith("indisponível")


def test_judge_adjustment_cannot_enter_faceless_span():
    from cortes.analysis.units import Unit
    from cortes.selection.pipeline import SelectionConfig, _apply_adjustment
    units = [Unit(i, i * 10.0, i * 10.0 + 9.5, f"frase {i} completa.", 0, 0, 0.5, 0.5) for i in range(12)]
    c = {"first": 2, "last": 6, "chunk": (0, 11), "adj": -100, "rubric": {}, "p": None}
    _apply_adjustment(c, {"suggested_start_unit": 2, "suggested_end_unit": 8}, units, SelectionConfig(),
                      blocked=[(72.0, 79.0)])
    assert (c["first"], c["last"]) == (2, 6)


# ------------------------------------------------------------------ visão: presença de gente e faixas
def test_faceless_spans_and_coverage():
    smp = [(i / 2, 0 if 10 <= i < 18 else 1) for i in range(40)]   # 4 s sem ninguém
    smp += [(20 + i / 2, 0 if i < 4 else 1) for i in range(10)]     # 2 s: curto, não conta
    assert faceless_spans(smp, 3.0) == [(5.0, 9.0)]
    assert people_coverage(smp) == pytest.approx(38 / 50, abs=1e-3)
    tail = [(i / 2, 1) for i in range(4)] + [(2 + i / 2, 0) for i in range(8)]
    assert faceless_spans(tail, 3.0) == [(2.0, 6.0)]                 # termina sem ninguém


def test_small_faces_keep_one_track_while_moving():
    """Rosto de 4% da largura andando 3% entre amostras: IoU cai a zero, mas é a mesma pessoa."""
    active, nxt, tracks = {}, 0, set()
    for i in range(40):
        left = Face(0.30 + 0.012 * (i % 3), 0.40, 0.04, 0.07, 0.9)
        right = Face(0.74 - 0.012 * (i % 2), 0.41, 0.04, 0.07, 0.9)
        faces = [left, right] if i % 7 else [right]                 # o detector falha às vezes
        nxt = assign_tracks(faces, active, i / 8, nxt)
        tracks |= {f.track for f in faces}
    assert len(tracks) == 2


def test_wide_shot_two_small_faces_uses_zoomed_split():
    ss = []
    for i in range(64):
        a = Face(0.29, 0.40, 0.04, 0.07, 0.9, track=0)
        b = Face(0.73, 0.41, 0.04, 0.07, 0.9, track=1)
        ss.append(Sample(t=i / 8, faces=[a, b], shot=0, speaking=True, active_track=0 if i < 40 else 1))
    keys = camera.plan(ss, 1920, 1080)
    assert {k.layout for k in keys} == {"split"} and 1.5 <= keys[0].zoom <= camera.SPLIT_MAX_ZOOM
    assert keys[0].cx < 0.5 < keys[0].cx2                            # quem está à esquerda vai em cima
    close = [Sample(t=i / 8, faces=[Face(0.15, 0.2, 0.18, 0.32, 0.9, track=0),
                                    Face(0.68, 0.2, 0.18, 0.32, 0.9, track=1)],
                    shot=0, speaking=True, active_track=0) for i in range(64)]
    assert "split" not in {k.layout for k in camera.plan(close, 1920, 1080)}   # close: segue o falante


def test_render_split_zoom_crops_tighter():
    import numpy as np
    from cortes.edit.render import compose
    img = np.zeros((1080, 1920, 3), np.uint8)
    img[400:480, 540:620] = 255                                       # "rosto" pequeno à esquerda
    k1 = camera.Key(t=0, layout="split", cx=0.30, cy=0.40, cx2=0.70, cy2=0.40, zoom=1.0)
    k2 = camera.Key(t=0, layout="split", cx=0.30, cy=0.40, cx2=0.70, cy2=0.40, zoom=1.8)
    white = lambda o: int((o[:960] > 128).all(axis=2).sum())
    assert white(compose(img, k2)) > 2.5 * white(compose(img, k1))  # aproximou ~1,8x em cada eixo


def test_word_inside_by_midpoint():
    from cortes.edit.produce import _inside
    assert not _inside({"s": 10.0, "e": 10.3}, 10.2, 20.0)           # "E" que foi cortado não volta
    assert _inside({"s": 10.0, "e": 10.5}, 10.2, 20.0)
    assert not _inside({"s": 19.8, "e": 20.6}, 10.0, 20.0)


def test_scan_people_on_synthetic_video_without_faces(tmp_path):
    from cortes.edit.vision import scan_people
    from cortes.media.probe import ffmpeg_exe
    src = tmp_path / "cores.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=10",
                    "-t", "4", str(src)], check=True)
    smp = scan_people(str(src), 4.0, tmp_path / "cache", "abc")
    assert len(smp) == 8 and all(n == 0 and bx == 0 for _, n, bx in smp)
    assert faceless_spans(smp, 3.0) == [(0.0, 4.0)]
    assert (tmp_path / "cache" / "abc.people-v3.2fps.json").is_file()
    assert (tmp_path / "cache" / "abc.people-v3.2fps.npz").is_file()
    assert scan_people(str(src), 4.0, tmp_path / "cache", "abc") == smp   # do cache


def test_very_wide_shot_group_crop_only_when_everyone_is_seen():
    def shot(boxes):
        return [Sample(t=i / 8, faces=[], shot=0, speaking=True, tiny_faces=len(boxes), tiny=list(boxes))
                for i in range(40)]
    close_pair = [(0.44, 0.45, 0.02, 0.04), (0.56, 0.45, 0.02, 0.04)]
    keys = camera.plan(shot(close_pair), 1920, 1080)
    assert {k.layout for k in keys} == {"single"} and 0.48 < keys[0].cx < 0.54 and keys[0].zoom > 1.0
    # só 1 rosto visto: pode haver alguém de perfil que o detector não pegou -> quadro inteiro (fit)
    assert {k.layout for k in camera.plan(shot(close_pair[:1]), 1920, 1080)} == {"fit"}
    # dois rostos longe demais para um recorte vertical -> split com zoom, esquerda em cima
    far = [(0.33, 0.45, 0.025, 0.04), (0.65, 0.45, 0.025, 0.04)]
    keys = camera.plan(shot(far), 1920, 1080)
    assert {k.layout for k in keys} == {"split"} and keys[0].cx < 0.5 < keys[0].cx2
    assert keys[0].zoom == camera.SPLIT_MAX_ZOOM


# ------------------------------------------------------------------ casos da revisão independente
def test_isolated_false_face_does_not_split_an_insert():
    smp = [(i / 2, 1 if i == 8 else 0) for i in range(12)] + [(6.0, 1), (6.5, 1)]
    assert faceless_spans(smp, 3.0) == [(0.0, 6.0)]


def test_blocked_overlap_is_summed_across_spans():
    from cortes.analysis.boundaries import blocked_overlap
    total, which = blocked_overlap(10.0, 30.0, [(9.0, 10.9), (29.2, 35.0)])
    assert total == pytest.approx(1.7) and which == (9.0, 10.9)


def test_lead_trim_limits_and_first_unit_only():
    assert lead_trim("E aí só que a b c d".split()) == 2          # "só que" não passa do limite de 3
    assert lead_trim("Só que a b".split()) == 0                    # sobrariam 2 palavras
    words, units = _units(["Então.", "E aí ele falou uma coisa importante demais."])
    sig = clip_signals(units, 0, 1, words)
    assert sig["lead_trim_words"] == 0                             # marcador = unidade inteira: não atravessa


def test_judge_adjustment_applies_without_block_and_is_refused_with_block():
    from cortes.selection.pipeline import SelectionConfig, _apply_adjustment
    sents = [f"Frase número {i} sobre o mesmo assunto importante." for i in range(12)]
    words, units = _units(sents)
    rub = {"hook": 3, "standalone": 3, "payoff": 3, "value_emotion": 3, "clarity": 3, "quotability": 3}
    cfg = SelectionConfig(min_s=1, max_s=60)
    v = {"suggested_start_unit": 2, "suggested_end_unit": 8, "start_ok": False, "end_ok": True}
    mk = lambda: {"first": 2, "last": 6, "chunk": (0, 11), "adj": -100, "rubric": rub, "p": None}
    ok = mk()
    _apply_adjustment(ok, dict(v), units, cfg, words=words)
    assert (ok["first"], ok["last"]) == (2, 8)                     # controle: sem bloqueio o ajuste entra
    blocked = mk()
    _apply_adjustment(blocked, dict(v), units, cfg, words=words, blocked=[(units[8].start, units[8].end)])
    assert (blocked["first"], blocked["last"]) == (2, 6)
    vv = dict(v)
    _apply_adjustment(mk(), vv, units, cfg, words=words)
    assert vv["start_ok"] is False                                 # início não mudou: crítica do juiz fica


def test_visual_check_active_threshold_and_incomplete_scan(s, tmp_path, monkeypatch):
    from cortes.edit import vision
    from cortes.selection.pipeline import SelectionConfig, visual_check
    from test_phase3 import SENTS, _asset_with_transcript
    a, _ = _asset_with_transcript(s, tmp_path, SENTS)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    a.path = str(video)
    react = [(i / 2, 1 if i < 90 else 0, 0) for i in range(400)]  # 22% com gente (react com muita cena inserida)
    monkeypatch.setattr(vision, "scan_video", lambda *a_, **k: vision.Scan(react))
    spans, info = visual_check(a, SelectionConfig())
    assert info["status"] == "ativo" and spans == [(45.0, 200.0, "sem ninguém em cena")]
    monkeypatch.setattr(vision, "scan_video", lambda *a_, **k: vision.Scan([(i / 2, 0, 0) for i in range(400)]))
    spans, info = visual_check(a, SelectionConfig())               # formato sem rosto: não bloqueia tudo
    assert spans == [] and info["status"].startswith("desligado")
    # imagem de arquivo 4:3 COM gente (outro programa) entre 20 e 35 s: pega pelas barras
    archive = [(i / 2, 1, 1 if 40 <= i < 70 else 0) for i in range(400)]
    monkeypatch.setattr(vision, "scan_video", lambda *a_, **k: vision.Scan(archive))
    spans, info = visual_check(a, SelectionConfig())
    assert spans == [(20.0, 35.0, "em outro formato (barras pretas)")]
    # a fonte inteira é 4:3: barras são o formato dela, não inserção
    monkeypatch.setattr(vision, "scan_video", lambda *a_, **k: vision.Scan([(i / 2, 1, 1) for i in range(400)]))
    spans, info = visual_check(a, SelectionConfig())
    assert spans == [] and "barras: desligado" in info["detail"]

    def broken(*a_, **k):
        raise RuntimeError("varredura incompleta: 3 de ~400 amostras")
    monkeypatch.setattr(vision, "scan_video", broken)
    spans, info = visual_check(a, SelectionConfig())
    assert spans == [] and "incompleta" in info["status"]


def test_scan_people_does_not_cache_incomplete_scan(tmp_path):
    from cortes.edit.vision import scan_people
    from cortes.media.probe import ffmpeg_exe
    src = tmp_path / "curto.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10",
                    "-t", "2", str(src)], check=True)
    with pytest.raises(RuntimeError, match="incompleta"):
        scan_people(str(src), 60.0, tmp_path / "cache", "k")      # diz 60 s, o arquivo tem 2 s
    assert not (tmp_path / "cache").exists() or not list((tmp_path / "cache").glob("k.*"))


def test_refined_words_anchored_by_text():
    from cortes.edit.produce import anchor_refined
    small = [{"w": "você", "s": 10.00, "e": 10.30}, {"w": "aproveitou", "s": 10.35, "e": 10.90},
             {"w": "isso.", "s": 10.95, "e": 11.40}]
    ref = [{"w": "E", "s": 9.70, "e": 9.85}, {"w": "Você", "s": 9.80, "e": 10.10},   # meio antes do início
           {"w": "aproveitou", "s": 10.15, "e": 10.80}, {"w": "isso.", "s": 11.20, "e": 11.70},  # meio depois do fim
           {"w": "Depois", "s": 12.0, "e": 12.3}]
    out = anchor_refined(ref, small, 10.0, 11.40)
    assert [w["w"] for w in out] == ["Você", "aproveitou", "isso."]
    assert [w["w"] for w in anchor_refined(ref, [], 10.0, 11.4)] == ["aproveitou"]   # sem âncora: ponto médio


def test_is_boxed_detects_pillar_and_letterbox_only():
    import numpy as np
    from cortes.edit.vision import is_boxed
    studio = np.full((360, 640, 3), 150, np.uint8)
    pillar = studio.copy(); pillar[:, :80] = 0; pillar[:, -80:] = 2
    letter = studio.copy(); letter[:45] = 0; letter[-45:] = 0
    black = np.zeros((360, 640, 3), np.uint8)
    dark_scene = studio.copy(); dark_scene[:, :80] = 0                    # só um lado escuro: cena, não barra
    assert is_boxed(pillar) and is_boxed(letter)
    assert not is_boxed(studio) and not is_boxed(black) and not is_boxed(dark_scene)


def test_selection_blocks_boxed_insert_with_people(s, tmp_path):
    from cortes.llm import LLMRouter
    from cortes.models import Clip
    from cortes.selection import pipeline
    from test_phase3 import SENTS, FakeProvider, _asset_with_transcript, selection_script
    a, tr = _asset_with_transcript(s, tmp_path, SENTS)
    units = build_units(flatten_words(json.loads(open(tr.path, encoding="utf-8").read())))
    span = (units[2].start, units[3].end, "em outro formato (barras pretas)")   # dentro de u0-u5
    main, judge = FakeProvider(selection_script), FakeProvider(selection_script)
    cfg = pipeline.SelectionConfig(min_s=8, max_s=40, keep_threshold=50, min_clips=1)
    an = pipeline.select_clips(s, a, tr, LLMRouter(s, roles={"main": main, "judge": judge}, max_calls_day=50),
                               cfg, faceless=[span])
    assert "EM OUTRO FORMATO" in next(r for r in main.seen if r.purpose == "propose").prompt
    for c in s.query(Clip).filter_by(analysis_id=an.id):
        assert min(c.end_s, span[1]) - max(c.start_s, span[0]) < 1.0
    assert "barras pretas" in " ".join(x["reason"] for x in an.stats["rejected_by_code"])


def test_render_window_keeps_last_word_and_never_reaches_neighbors():
    from cortes.edit.produce import render_window
    allw = [{"w": "E", "s": 9.6, "e": 9.9}, {"w": "você", "s": 10.0, "e": 10.3},
            {"w": "mar.", "s": 12.0, "e": 12.0},                       # whisper: última palavra com duração 0
            {"w": "Depois", "s": 12.2, "e": 12.5}]
    clip = [{"w": "você", "s": 10.0, "e": 10.3}, {"w": "mar.", "s": 11.95, "e": 12.08}]  # 2º passo
    r0, r1 = render_window(clip, allw, 10.0, 12.0)
    assert 9.9 < r0 <= 10.0                                            # não volta para o "E" cortado
    assert 12.08 <= r1 < 12.2                                          # a última palavra respira, sem pegar "Depois"
    r0, r1 = render_window(clip, allw[1:3], 10.0, 12.0)                # sem vizinhas: respiro cheio
    assert r0 == pytest.approx(9.95) and r1 == pytest.approx(12.38)


def test_multiscale_pass_only_on_shots_that_need_it():
    import numpy as np
    from cortes.edit import vision

    class FakeDet:
        """Simula a alta resolução: acha as DUAS pessoas (a 640 px só uma aparecia)."""
        last_tiny_boxes = []
        def __call__(self, img):
            self.last_tiny_boxes = [(0.32, 0.43, 0.026, 0.045), (0.64, 0.43, 0.029, 0.045)]
            return []
    asked = []

    def frames(a, b, fps):
        asked.append((round(a, 2), round(b, 2), fps))
        n = int((b - a) * fps)
        return [(i / fps, np.zeros((4, 4, 3), np.uint8)) for i in range(n)]

    close = [Sample(t=i / 8, faces=[Face(0.4, 0.2, 0.2, 0.35, 0.9, track=0)], shot=0) for i in range(40)]
    wide = [Sample(t=5 + i / 8, faces=[], shot=1, tiny_faces=1, tiny=[(0.32, 0.43, 0.026, 0.045)])
            for i in range(80)]
    insert = [Sample(t=15 + i / 8, faces=[], shot=2) for i in range(40)]          # ninguém: não gasta passe
    archive = [Sample(t=20 + i / 8, faces=[], shot=3, tiny=[(0.5, 0.4, 0.02, 0.04)], boxed=True)
               for i in range(40)]                                               # imagem de arquivo: não enquadra
    samples = close + wide + insert + archive
    info = vision.refine_wide_shots("x.mp4", 100.0, samples, detector=FakeDet(), frames=frames)
    assert info["shots"] == 1 and len(asked) == 1 and asked[0][0] == 105.0     # só o plano muito aberto
    assert info["frames"] <= vision.HIRES_MAX_FRAMES
    assert all(len(s.tiny) == 2 for s in wide) and all(len(s.tiny) == 0 for s in insert)
    keys = [k for k in camera.plan(samples, 1920, 1080) if 5 <= k.t < 15]
    assert {k.layout for k in keys} == {"split"}                               # antes: fit


# ------------------------------------------------------------------ terceiros com rosto no mesmo formato (EDT-09)
def _unit(v):
    import numpy as np
    v = np.asarray(v, np.float32)
    return v / np.linalg.norm(v)


def _person(seed):
    import numpy as np
    return _unit(np.random.default_rng(seed).normal(size=128))


def _scene(kind):
    """Assinaturas de cenário sintéticas: 'estudio' (verde) e 'rua' (cores de outro lugar)."""
    import numpy as np
    from cortes.edit import vision
    v = np.zeros(vision.SCENE_HS[0] * vision.SCENE_HS[1] + vision.SCENE_GRAY, np.float32)
    if kind == "estudio":
        v[5 * 4 + 3], v[5 * 4 + 2], v[-1] = 0.6, 0.3, 0.1
    else:
        v[1 * 4 + 1], v[10 * 4 + 2], v[-4] = 0.4, 0.3, 0.3
    return v


def _fake_scan(dur=400.0, insert=(100.0, 120.0), insert_scene="rua", boxed=False, extra=None):
    """Elenco A e B no estúdio o vídeo todo; uma pessoa C só na inserção. 2 amostras/s."""
    import numpy as np
    from cortes.edit import vision
    rng = np.random.default_rng(7)
    A, B, C = _person(1), _person(2), _person(3)
    samples, faces, emb, scene = [], [], [], []
    for i in range(int(dur * 2)):
        t = i / 2
        ins = insert[0] <= t < insert[1]
        samples.append((t, 1, int(ins and boxed)))
        who = [C] if ins else ([A] if (i // 20) % 2 == 0 else [B])
        if extra and extra[0] <= t < extra[1]:
            who = [extra[2]]
        for e in who:
            faces.append((i, 0.4, 0.2, 0.1, 0.15))
            emb.append(_unit(e + rng.normal(scale=0.02, size=128)))
        scene.append(_scene(insert_scene if ins else "estudio"))
    return vision.Scan(samples, faces, np.array(emb), np.array(scene), True)


def test_third_party_face_in_other_scene_is_flagged():
    from cortes.edit import vision
    r = vision.third_party_faces(_fake_scan(), 400.0, 3.0)
    assert r["status"] == "ativo" and r["cast"] == 2
    assert r["spans"] == [(100.0, 120.0)]
    assert {p["cast"] for p in r["people"] if p["first"] >= 100 and p["last"] < 120} == {False}


def test_outsider_in_cast_scene_is_not_flagged():
    """Gente de fora no próprio estúdio (plateia, equipe, elenco de perfil com identidade ruim): não bloqueia."""
    from cortes.edit import vision
    r = vision.third_party_faces(_fake_scan(insert_scene="estudio"), 400.0, 3.0)
    assert r["spans"] == [] and r["outsider_samples"] == 0


def test_boxed_insert_left_to_bars_check_and_short_insert_ignored():
    from cortes.edit import vision
    assert vision.third_party_faces(_fake_scan(boxed=True), 400.0, 3.0)["spans"] == []      # já pega pelas barras
    assert vision.third_party_faces(_fake_scan(insert=(100.0, 102.0)), 400.0, 3.0)["spans"] == []  # < 3 s


def test_recurring_guest_is_cast_but_compact_insert_person_is_not():
    """Convidado que só entra no fim, mas fica minutos (espalhado): elenco. Pessoa de 40 s num ponto: não."""
    from cortes.edit import vision
    guest = _person(9)
    r = vision.third_party_faces(_fake_scan(extra=(250.0, 400.0, guest)), 400.0, 3.0)
    assert r["cast"] == 3 and r["spans"] == [(100.0, 120.0)]
    r = vision.third_party_faces(_fake_scan(insert=(100.0, 140.0)), 400.0, 3.0)
    assert r["spans"] == [(100.0, 140.0)]


def test_third_party_check_off_without_model_or_cast():
    import numpy as np
    from cortes.edit import vision
    sc = _fake_scan()
    assert vision.third_party_faces(vision.Scan(sc.samples), 400.0, 3.0)["status"].startswith("indisponível")
    alone = vision.Scan(sc.samples[:20], sc.faces[:20], sc.emb[:20], sc.scene[:20], True)   # 10 s, ninguém recorrente
    assert vision.third_party_faces(alone, 400.0, 3.0)["status"].startswith("desligado")
    assert vision.third_party_faces(vision.Scan(sc.samples, [], np.zeros((0, 128)), sc.scene, True), 400.0,
                                    3.0)["status"] == "sem rostos identificáveis"


def test_cluster_faces_separates_people_and_merges_same_person():
    import numpy as np
    from cortes.edit.vision import cluster_faces
    rng = np.random.default_rng(0)
    A, B = _person(11), _person(12)
    emb = np.array([_unit(x + rng.normal(scale=0.05, size=128)) for x in [A, B, A, A, B, B, A]])
    lab = cluster_faces(emb)
    assert len(set(lab)) == 2 and lab[0] == lab[2] == lab[3] == lab[6] and lab[1] == lab[4] == lab[5]


def test_face_quality_filter_rejects_profile_and_small_faces():
    import numpy as np
    from cortes.edit.vision import face_quality_ok

    def row(w, rex, lex, nx, score=0.95):
        r = np.zeros(15, np.float32)
        r[2], r[3], r[4], r[6], r[8], r[14] = w, w * 1.2, rex, lex, nx, score
        return r
    assert face_quality_ok(row(100, 130, 170, 150), 640)            # de frente
    assert not face_quality_ok(row(100, 140, 155, 150), 640)        # perfil: olhos colados
    assert not face_quality_ok(row(100, 130, 170, 168), 640)        # virado: nariz sobre um olho
    assert not face_quality_ok(row(20, 105, 112, 108), 640)         # pequeno demais (< 5% de 640)
    assert not face_quality_ok(row(100, 130, 170, 150, 0.6), 640)   # detecção pouco confiável


def test_scene_signature_ignores_people_and_black_bars():
    import numpy as np
    from cortes.edit.vision import scene_signature, scene_similarity
    green = np.zeros((180, 320, 3), np.uint8); green[:] = (40, 200, 60)
    beach = np.zeros((180, 320, 3), np.uint8); beach[:90] = (230, 180, 120); beach[90:] = (140, 200, 230)
    person = green.copy(); person[40:180, 120:200] = (30, 60, 200)        # alguém de roupa vermelha no estúdio
    boxed = green.copy(); boxed[:, :40] = 0; boxed[:, -40:] = 0
    sg = scene_signature(green, [])
    sim = lambda img, boxes=(): float(scene_similarity(sg[None], scene_signature(img, list(boxes))[None])[0, 0])
    assert sim(person, [(120 / 320, 40 / 180, 80 / 320, 50 / 180)]) > 0.95   # a pessoa sai da conta
    assert sim(boxed) > 0.95                                                # barras não contam
    assert sim(beach) < 0.3


def test_visual_check_blocks_third_party_with_face(s, tmp_path, monkeypatch):
    from cortes.edit import vision
    from cortes.selection.pipeline import SelectionConfig, visual_check
    from test_phase3 import SENTS, _asset_with_transcript
    a, _ = _asset_with_transcript(s, tmp_path, SENTS)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    a.path, a.duration_s = str(video), 400.0
    monkeypatch.setattr(vision, "scan_video", lambda *a_, **k: _fake_scan())
    spans, info = visual_check(a, SelectionConfig())
    assert spans == [(100.0, 120.0, "com gente de fora do elenco, em outro cenário")]
    assert info["third_party_spans"] == [(100.0, 120.0)] and "terceiros com rosto: ativo" in info["detail"]


def test_qa_warns_third_party_with_face(tmp_path):
    from cortes.edit import qa
    from cortes.media.probe import ffmpeg_exe
    out = tmp_path / "v.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:r=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "20", "-shortest",
                    "-c:v", "libx264", "-c:a", "aac", str(out)], check=True)
    vis = {"face_coverage": 1.0, "fps": 8.0, "samples": [], "third_party": {"status": "ativo", "spans": [(5.0, 12.0)]}}
    rep = qa.check(out, 20.0, vis, {"ends_with_sentence": True}, 5)
    assert rep["longest_third_party_s"] == 7.0 and rep["third_party_check"] == "ativo"
    assert any("fora do elenco" in w for w in rep["warnings"])


def test_blocked_overlap_counts_nested_spans_once():
    from cortes.analysis.boundaries import blocked_overlap
    spans = [(10.0, 40.0, "com gente de fora do elenco, em outro cenário"), (20.0, 24.0, "sem ninguém em cena")]
    total, which = blocked_overlap(0.0, 30.0, spans)
    assert total == 20.0 and which[2].startswith("com gente")      # 10-30, não 20 + 4
    assert blocked_overlap(0.0, 30.0, [(5.0, 5.6), (9.0, 9.6)])[0] == pytest.approx(1.2)   # separados ainda somam
