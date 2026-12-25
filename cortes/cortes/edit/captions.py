"""Legendas animadas palavra por palavra em ASS (EDT-05), renderizadas pela libass no ffmpeg.

Padrões (R4, ajustáveis por canal em channel.settings["caption"]):
- 1 a 3 palavras por "página", até ~18 caracteres, em maiúsculas;
- Montserrat ExtraBold (OFL), contorno preto grosso, palavra ativa em destaque (cor + leve aumento);
- posição na faixa central-baixa (y≈1130 de 1920), dentro de uma área segura conservadora para a interface
  do Shorts/TikTok/Reels (topo 288 px, base 672 px, laterais 65/192 px; valores de guias de terceiros, R4);
- gancho (título curto) no topo nos primeiros segundos, em caixa;
- crédito da fonte (atribuição exigida pela licença) discreto no topo, o vídeo inteiro.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

W, H = 1080, 1920
SAFE = {"top": 288, "bottom": 672, "left": 65, "right": 192}


@dataclass
class CaptionStyle:
    font: str = "Montserrat ExtraBold"
    size: int = 84
    primary: str = "&H00FFFFFF"     # ASS: &HAABBGGRR
    highlight: str = "&H0000E8FF"   # amarelo
    outline: str = "&H00000000"
    outline_w: float = 7.0
    shadow: float = 2.5
    y: int = 1130
    max_words: int = 3
    max_chars: int = 18
    uppercase: bool = True
    pop: int = 112                  # % de escala da palavra ativa
    hook_font: str = "Montserrat Black"
    hook_size: int = 62
    hook_seconds: float = 3.2
    credit_size: int = 26
    extra: dict = field(default_factory=dict)


    box: bool = False               # caixa atrás da página (BorderStyle 3), para fundos claros/movimentados


# Estilos prontos (escolha por canal em channel.settings["caption"]["preset"] ou por corte em clip.edits["style"]).
PRESETS: dict[str, dict] = {
    "destaque-amarelo": {"label": "Destaque amarelo (padrão)"},
    "verde-forte": {"label": "Verde forte", "highlight": "&H0047FF3A", "size": 88},
    "branco-limpo": {"label": "Branco limpo, frase maior", "highlight": "&H00FFFFFF", "pop": 100, "max_words": 4,
                     "max_chars": 28, "size": 70, "uppercase": False, "outline_w": 5.0},
    "caixa-preta": {"label": "Caixa preta (fundo claro)", "box": True, "primary": "&H00FFFFFF",
                    "highlight": "&H0000E8FF", "outline": "&H00000000", "outline_w": 14.0, "shadow": 0.0,
                    "size": 74},
    "rosa-pop": {"label": "Rosa pop", "highlight": "&H00B469FF", "pop": 118},
}
EDITABLE = {"size", "y", "max_words", "max_chars", "uppercase", "pop", "highlight", "primary"}


def style_for(channel_settings: dict | None, clip_edits: dict | None = None) -> tuple[CaptionStyle, str]:
    """Estilo efetivo: preset do corte > preset do canal > padrão; ajustes finos do canal por cima."""
    cap = dict((channel_settings or {}).get("caption") or {})
    name = (clip_edits or {}).get("style") or cap.get("preset") or "destaque-amarelo"
    if name not in PRESETS:
        name = "destaque-amarelo"
    vals = {k: v for k, v in PRESETS[name].items() if k != "label"}
    vals.update({k: v for k, v in cap.items() if k in EDITABLE})
    st = CaptionStyle(**vals)
    st.y = max(SAFE["top"] + 200, min(st.y, H - SAFE["bottom"] - 100))  # nunca fora da área segura
    st.max_words = max(1, min(int(st.max_words), 6))
    return st, name


def apply_fixes(words: list[dict], fixes: list[dict] | None, tol: float = 0.25) -> tuple[list[dict], int]:
    """Correções manuais de legenda. Cada correção aponta a palavra pelo TEMPO NA FONTE e pelo texto original, então
    continua valendo se as bordas do corte mudarem. "to" vazio tira a palavra da legenda (o áudio não muda)."""
    from ..trends.signals import normalize
    if not fixes:
        return words, 0
    out, used = [], 0
    for w in words:
        fx = next((f for f in fixes if abs(float(f.get("s", -99)) - w["s"]) <= tol
                   and normalize(str(f.get("from", ""))) == normalize(w["w"])), None)
        if fx is None:
            out.append(w)
            continue
        used += 1
        to = str(fx.get("to", "")).strip()[:40]
        if to:
            out.append({**w, "w": to})
    return out, used


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(txt: str) -> str:
    return txt.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _clean_word(w: str, upper: bool) -> str:
    w = w.strip()
    w = re.sub(r"^[\"'“”«»(]+|[\"'“”«»)]+$", "", w)
    return w.upper() if upper else w


def paginate(words: list[dict], st: CaptionStyle) -> list[list[dict]]:
    """words: [{w, s, e}] no tempo de SAÍDA. Quebra por limite de palavras/caracteres, pontuação e pausas."""
    pages, cur = [], []
    for i, w in enumerate(words):
        txt = _clean_word(w["w"], st.uppercase)
        if not txt:
            continue
        item = {**w, "txt": txt}
        chars = sum(len(x["txt"]) + 1 for x in cur) + len(txt)
        gap = (w["s"] - cur[-1]["e"]) if cur else 0.0
        if cur and (len(cur) >= st.max_words or chars > st.max_chars or gap > 0.35):
            pages.append(cur)
            cur = []
        cur.append(item)
        if re.search(r"[.!?…,;:]$", w["w"].strip()):
            pages.append(cur)
            cur = []
    if cur:
        pages.append(cur)
    return pages


def _wrap(text: str, width: int = 22) -> str:
    lines, cur = [], ""
    for wd in text.split():
        if cur and len(cur) + 1 + len(wd) > width:
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    if cur:
        lines.append(cur)
    return "\\N".join(lines[:3])


def build_ass(words: list[dict], duration: float, st: CaptionStyle | None = None, hook: str = "",
              credit: str = "") -> str:
    st = st or CaptionStyle()
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{st.font},{st.size},{st.primary},{st.highlight},{st.outline},{"&H60000000" if st.box else "&H80000000"},0,0,0,0,100,100,0,0,{3 if st.box else 1},{st.outline_w},{st.shadow},5,{SAFE['left']},{SAFE['right']},0,1
Style: Hook,{st.hook_font},{st.hook_size},&H00101010,&H00101010,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,3,14,0,8,{SAFE['left'] + 20},{SAFE['right'] - 40},0,1
Style: Credit,Montserrat Bold,{st.credit_size},&H40FFFFFF,&H40FFFFFF,&H90000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,8,{SAFE['left']},{SAFE['right']},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    cx = (SAFE["left"] + W - SAFE["right"]) // 2  # centro da área segura (a interface ocupa mais a direita)
    pages = paginate(words, st)
    for pi, page in enumerate(pages):
        page_end = page[-1]["e"] + 0.25
        if pi + 1 < len(pages):
            page_end = min(page_end, pages[pi + 1][0]["s"])
        page_end = min(page_end, duration)
        for k, w in enumerate(page):
            a = page[0]["s"] if k == 0 else w["s"]
            b = page[k + 1]["s"] if k + 1 < len(page) else page_end
            if b - a < 0.04:
                continue
            parts = []
            for j, x in enumerate(page):
                t = _esc(x["txt"])
                if j == k:
                    parts.append(f"{{\\c{st.highlight}\\fscx{st.pop}\\fscy{st.pop}}}{t}{{\\r}}")
                else:
                    parts.append(t)
            ev.append(f"Dialogue: 1,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{{\\pos({cx},{st.y})}}" + " ".join(parts))
    if hook.strip():
        end = min(duration, st.hook_seconds)
        txt = _esc(hook.strip().upper() if st.uppercase else hook.strip())
        ev.append(f"Dialogue: 2,{_ts(0)},{_ts(end)},Hook,,0,0,0,,{{\\pos({cx},{SAFE['top'] + 52})\\fad(120,220)}}"
                  + _wrap(txt))
    if credit.strip():
        ev.append(f"Dialogue: 0,{_ts(0)},{_ts(duration)},Credit,,0,0,0,,{{\\pos({cx},{SAFE['top'] + 2})}}"
                  + _wrap(_esc(credit.strip()), 60))
    return head + "\n".join(ev) + "\n"


def caption_positions_ok(st: CaptionStyle | None = None) -> bool:
    """QA: a faixa da legenda (2 linhas no pior caso) fica dentro da área segura vertical."""
    st = st or CaptionStyle()
    half = st.size * 1.25  # meia altura de 2 linhas com contorno
    return SAFE["top"] <= st.y - half and st.y + half <= H - SAFE["bottom"]
