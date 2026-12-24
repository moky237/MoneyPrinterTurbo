"""Câmera virtual 9:16 (EDT-02/03): layout por plano, troca de falante e caminho suavizado.

Layouts:
- single: recorte vertical seguindo um rosto (ou o par, se os dois cabem no recorte);
- split: tela dividida (pessoa A em cima, B embaixo) quando os dois falam alternando rápido, ou no plano aberto
  com duas pessoas distantes e rostos pequenos (aí a boca tem poucos pixels e o falante não é confiável: mostrar
  os dois é mais seguro que apostar num); cada metade aproxima conforme o tamanho do rosto;
- grupo: plano muito aberto (rostos < 3% da largura, sem faixa estável) com ≥ 2 pessoas detectadas e juntas o
  bastante para caber num recorte vertical: recorte fixo no grupo;
- fit: sem ninguém (ou grupo que não cabe), o quadro inteiro no meio sobre um fundo desfocado do próprio vídeo.
Regras de edição (R4): troca de falante é corte seco (não panorâmica), tomada mínima de 1,5 s, não troca
por interjeições curtas (o novo falante precisa durar ≥ 0,8 s), zona morta para a câmera não "nadar".
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .vision import Sample

MIN_SHOT_S = 1.5
MIN_NEW_SPEAKER_S = 0.8
DEAD_ZONE = 0.035      # fração da largura do quadro
EMA = 0.22             # suavização por amostra (8 amostras/s)
SMALL_FACE_W = 0.06    # rosto menor que isso (fração da largura) = plano aberto
SPLIT_FACE_H = 0.20    # altura de rosto desejada em cada metade do split (fração da altura do recorte)
SPLIT_MAX_ZOOM = 1.8   # mais que isso a imagem amplia demais (1080p -> ~2x por metade)


@dataclass
class Key:
    t: float
    layout: str           # single | split | fit
    cx: float = 0.5       # centro do recorte principal (normalizado na largura da fonte)
    cy: float = 0.5
    zoom: float = 1.0
    cx2: float = 0.5      # split: pessoa de baixo
    cy2: float = 0.5
    track: int = -1
    track2: int = -1
    segment: int = 0      # muda a cada corte seco (o renderizador não interpola entre segmentos)

    def as_dict(self) -> dict:
        return asdict(self)


def _face(smp: Sample, track: int):
    return next((f for f in smp.faces if f.track == track), None)


def plan(samples: list[Sample], src_w: int, src_h: int, mode: str = "auto") -> list[Key]:
    if not samples:
        return []
    crop_w_norm = (src_h * 9 / 16) / src_w   # largura do recorte 9:16 em fração da largura da fonte
    keys: list[Key] = []
    seg_id = 0
    shots: dict[int, list[Sample]] = {}
    for smp in samples:
        shots.setdefault(smp.shot, []).append(smp)
    for shot_id in sorted(shots):
        ss = shots[shot_id]
        counts: dict[int, int] = {}
        for smp in ss:
            for f in smp.faces:
                counts[f.track] = counts.get(f.track, 0) + 1
        main_tracks = [tr for tr, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= max(2, 0.3 * len(ss))]
        if not main_tracks:
            seg_id += 1
            grp = _tiny_group(ss, crop_w_norm)
            pair = None if grp else _tiny_pair(ss)
            if grp:
                gx, gy, gz = grp
                keys += [Key(t=smp.t, layout="single", cx=gx, cy=gy, zoom=gz, segment=seg_id) for smp in ss]
            elif pair:   # duas pessoas longe uma da outra no plano muito aberto: split com zoom, cada uma na metade
                (lx, ly), (rx, ry), z = pair
                keys += [Key(t=smp.t, layout="split", cx=lx, cy=ly, cx2=rx, cy2=ry, zoom=z, segment=seg_id)
                         for smp in ss]
            else:
                keys += [Key(t=smp.t, layout="fit", segment=seg_id) for smp in ss]
            continue
        if len(main_tracks) == 1:
            seg_id += 1
            keys += _follow(ss, main_tracks[0], seg_id, crop_w_norm)
            continue
        a, b = main_tracks[:2]
        cxa = sum(f.cx for smp in ss for f in smp.faces if f.track == a) / counts[a]
        cxb = sum(f.cx for smp in ss for f in smp.faces if f.track == b) / counts[b]
        wa = max(f.w for smp in ss for f in smp.faces if f.track in (a, b))
        if abs(cxa - cxb) + wa < crop_w_norm * 0.95:   # os dois cabem num recorte só
            seg_id += 1
            keys += _follow(ss, (a, b), seg_id, crop_w_norm)
            continue
        turns = _turns(ss, (a, b))
        switches = max(0, len(turns) - 1)
        dur = max(0.5, ss[-1].t - ss[0].t)
        talk_a = sum(d for tr, d in turns if tr == a)
        share_a = talk_a / max(1e-6, sum(d for _, d in turns))
        # alternância rápida de verdade: turnos (já sem interjeições curtas) trocando > 2,5 vezes a cada 10 s
        rapid = switches / dur * 10 > 2.5 and 0.25 <= share_a <= 0.75
        ws = sorted(f.w for smp in ss for f in smp.faces if f.track in (a, b))
        wide = ws[len(ws) // 2] < SMALL_FACE_W
        if mode == "split" or (mode == "auto" and (rapid or wide)):
            seg_id += 1
            top, bottom = (a, b) if cxa <= cxb else (b, a)  # quem está à esquerda vai em cima
            hs = sorted(f.h for smp in ss for f in smp.faces if f.track in (a, b))
            zoom = min(SPLIT_MAX_ZOOM, max(1.0, SPLIT_FACE_H * 0.82 / max(hs[len(hs) // 2], 1e-3)))
            keys += _split(ss, top, bottom, seg_id, zoom)
            continue
        # segue o falante com histerese
        cur, since, cand, cand_since = None, ss[0].t, None, None
        groups: list[tuple[int, list[Sample]]] = []
        for smp in ss:
            spk = smp.active_track if smp.active_track in (a, b) else None
            if cur is None:
                cur = spk if spk is not None else (a if counts[a] >= counts[b] else b)
                groups.append((cur, []))
            if spk is not None and spk != cur:
                if cand != spk:
                    cand, cand_since = spk, smp.t
                elif smp.t - cand_since >= MIN_NEW_SPEAKER_S and smp.t - since >= MIN_SHOT_S:
                    cur, since, cand = spk, smp.t, None
                    groups.append((cur, []))
            elif spk == cur:
                cand = None
            groups[-1][1].append(smp)
        for tr, gs in groups:
            if gs:
                seg_id += 1
                keys += _follow(gs, tr, seg_id, crop_w_norm)
    keys.sort(key=lambda k: k.t)
    return keys


GROUP_MARGIN = 0.03     # folga de cada lado do grupo (fração da largura)
GROUP_MAX_ZOOM = 1.4


def _median(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2]


def _tiny_group(ss: list[Sample], crop_w_norm: float) -> tuple[float, float, float] | None:
    """Plano muito aberto: (cx, cy, zoom) de um recorte fixo que contém todo mundo, ou None se não cabe.

    Usa todos os rostos do plano (minúsculos e os que não viraram faixa estável): quem é detectado só de vez em
    quando também conta. Percentis 10/90 nas bordas, para uma detecção falsa isolada não alargar o grupo."""
    boxes, with_two = [], 0
    for smp in ss:
        bs = list(smp.tiny) + [(f.x, f.y, f.w, f.h) for f in smp.faces]
        boxes += bs
        with_two += len(bs) >= 2
    # com 1 rosto só não dá para saber se há mais alguém que o detector não pegou (perfil, longe): recortar nele
    # pode mostrar quem ouve em vez de quem fala. Só recorta com ≥ 2 pessoas vistas na maioria das amostras.
    if with_two < 0.5 * len(ss) or not boxes:
        return None
    lefts = sorted(b[0] for b in boxes)
    rights = sorted(b[0] + b[2] for b in boxes)
    left, right = lefts[int(0.1 * (len(lefts) - 1))], rights[int(0.9 * (len(rights) - 1))]
    cy = _median([b[1] + b[3] / 2 for b in boxes])
    need = right - left + 2 * GROUP_MARGIN
    if need > crop_w_norm:
        return None
    zoom = min(GROUP_MAX_ZOOM, max(1.0, crop_w_norm / need))
    return round((left + right) / 2, 4), round(cy, 4), round(zoom, 3)


def _tiny_pair(ss: list[Sample]) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    """Plano muito aberto com duas pessoas distantes: posições (esquerda, direita) e zoom do split, ou None.
    Exige as duas vistas na maioria das amostras (senão não dá para garantir que ninguém fica de fora)."""
    lefts, rights, hs = [], [], []
    for smp in ss:
        bs = sorted(list(smp.tiny) + [(f.x, f.y, f.w, f.h) for f in smp.faces], key=lambda b: b[0] + b[2] / 2)
        if len(bs) < 2:
            continue
        lefts.append((bs[0][0] + bs[0][2] / 2, bs[0][1] + bs[0][3] / 2))
        rights.append((bs[-1][0] + bs[-1][2] / 2, bs[-1][1] + bs[-1][3] / 2))
        hs += [bs[0][3], bs[-1][3]]
    if len(lefts) < 0.5 * len(ss):
        return None
    lx, ly = _median([p[0] for p in lefts]), _median([p[1] for p in lefts])
    rx, ry = _median([p[0] for p in rights]), _median([p[1] for p in rights])
    if rx - lx < 0.1:
        return None
    zoom = min(SPLIT_MAX_ZOOM, max(1.0, SPLIT_FACE_H * 0.82 / max(_median(hs), 1e-3)))
    return (round(lx, 4), round(ly, 4)), (round(rx, 4), round(ry, 4)), round(zoom, 3)


def _turns(ss: list[Sample], tracks: tuple[int, int]) -> list[tuple[int, float]]:
    """Turnos de fala (faixa, duração) com interjeições < MIN_NEW_SPEAKER_S absorvidas pelo turno vizinho."""
    dt = 1.0 / 8
    runs: list[list] = []
    for smp in ss:
        tr = smp.active_track if smp.active_track in tracks else None
        if tr is None:
            continue
        if runs and runs[-1][0] == tr:
            runs[-1][1] += dt
        else:
            runs.append([tr, dt])
    merged: list[list] = []
    for tr, d in runs:
        if d < MIN_NEW_SPEAKER_S and merged:
            merged[-1][1] += d
        elif merged and merged[-1][0] == tr:
            merged[-1][1] += d
        else:
            merged.append([tr, d])
    return [(tr, d) for tr, d in merged]


def _smooth_zero_phase(xs: list[float], alpha: float) -> list[float]:
    """EMA para frente e para trás (como filtfilt): suaviza sem atraso. Só dá para fazer porque a edição é offline."""
    if not xs:
        return xs
    fwd, v = [], xs[0]
    for x in xs:
        v += alpha * (x - v)
        fwd.append(v)
    out, v = [0.0] * len(xs), fwd[-1]
    for i in range(len(xs) - 1, -1, -1):
        v += alpha * (fwd[i] - v)
        out[i] = v
    return out


def _follow(ss: list[Sample], target, seg_id: int, crop_w_norm: float) -> list[Key]:
    """Recorte single seguindo uma faixa (ou o ponto médio de duas).

    1) alvo por amostra com zona morta (a câmera não "nada" com micro-movimentos);
    2) suavização de fase zero (sem atraso: antecipa o movimento em vez de correr atrás);
    3) trava: o rosto inteiro (com margem) fica sempre dentro do recorte, mesmo em virada brusca de cabeça."""
    tracks = target if isinstance(target, tuple) else (target,)
    sizes = [f.h for smp in ss for f in smp.faces if f.track in tracks]
    face_h = sorted(sizes)[len(sizes) // 2] if sizes else 0.3
    # rosto pequeno (plano aberto): aproxima até 1,25x (mais que isso a imagem estoura de tão ampliada)
    zoom = 1.0 if len(tracks) > 1 else min(1.25, max(1.0, 0.24 / max(face_h, 1e-3)))
    raw_x, raw_y, half_w, last = [], [], [], None
    for smp in ss:
        fs = [f for f in smp.faces if f.track in tracks]
        if fs:
            tx = sum(f.cx for f in fs) / len(fs)
            ty = sum(f.cy for f in fs) / len(fs)
            hw = (max(f.x + f.w for f in fs) - min(f.x for f in fs)) / 2
            last = (tx, ty, hw)
        elif smp.faces and len(smp.faces) == 1:
            # alvo sumiu e há outra pessoa sozinha em quadro (troca de plano não detectada): segue quem está lá
            f = smp.faces[0]
            tx, ty, hw = f.cx, f.cy, f.w / 2
        elif last:
            tx, ty, hw = last
        else:
            tx, ty, hw = 0.5, 0.45, 0.0
        raw_x.append(tx)
        raw_y.append(ty)
        half_w.append(hw)
    # 1) zona morta
    held_x, held_y = [], []
    hx, hy = raw_x[0], raw_y[0]
    for tx, ty in zip(raw_x, raw_y):
        if abs(tx - hx) > DEAD_ZONE:
            hx = tx
        if abs(ty - hy) > DEAD_ZONE:
            hy = ty
        held_x.append(hx)
        held_y.append(hy)
    # 2) fase zero
    cam_x = _smooth_zero_phase(held_x, EMA)
    cam_y = _smooth_zero_phase(held_y, EMA)
    # 3) rosto dentro do recorte
    crop_half = crop_w_norm / zoom / 2
    out = []
    for smp, cx, cy, tx, hw in zip(ss, cam_x, cam_y, raw_x, half_w):
        slack = max(0.0, crop_half - hw - 0.01)
        cx = min(max(cx, tx - slack), tx + slack)
        out.append(Key(t=smp.t, layout="single", cx=round(cx, 4), cy=round(cy, 4), zoom=round(zoom, 3),
                       track=tracks[0], segment=seg_id))
    return out


def _split(ss: list[Sample], top: int, bottom: int, seg_id: int, zoom: float = 1.0) -> list[Key]:
    out, la, lb = [], (0.3, 0.45), (0.7, 0.45)
    ca, cb = None, None
    for smp in ss:
        fa, fb = _face(smp, top), _face(smp, bottom)
        la = (fa.cx, fa.cy) if fa else la
        lb = (fb.cx, fb.cy) if fb else lb
        ca = la if ca is None else (ca[0] + EMA * (la[0] - ca[0]), ca[1] + EMA * (la[1] - ca[1]))
        cb = lb if cb is None else (cb[0] + EMA * (lb[0] - cb[0]), cb[1] + EMA * (lb[1] - cb[1]))
        out.append(Key(t=smp.t, layout="split", cx=round(ca[0], 4), cy=round(ca[1], 4), cx2=round(cb[0], 4),
                       cy2=round(cb[1], 4), zoom=round(zoom, 3), track=top, track2=bottom, segment=seg_id))
    return out


def key_at(keys: list[Key], t: float) -> Key:
    """Interpola o caminho no tempo t (linear dentro do mesmo segmento; degrau entre segmentos)."""
    if not keys:
        return Key(t=t, layout="fit")
    lo, hi = 0, len(keys) - 1
    if t <= keys[0].t:
        return keys[0]
    if t >= keys[-1].t:
        return keys[-1]
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if keys[mid].t <= t:
            lo = mid
        else:
            hi = mid
    a, b = keys[lo], keys[hi]
    if a.segment != b.segment or a.layout != b.layout:
        return a
    r = (t - a.t) / max(1e-6, b.t - a.t)
    lerp = lambda x, y: x + (y - x) * r
    return Key(t=t, layout=a.layout, cx=lerp(a.cx, b.cx), cy=lerp(a.cy, b.cy), zoom=a.zoom, cx2=lerp(a.cx2, b.cx2),
               cy2=lerp(a.cy2, b.cy2), track=a.track, track2=a.track2, segment=a.segment)
