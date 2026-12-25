"""Idioma dos vídeos do radar (DISC-15): o declarado pelo YouTube conferido com o texto do título.

Sem dependência nova e sem IA (determinístico, explicável):
- declarado = `defaultAudioLanguage` ou `defaultLanguage` do vídeo. É o que o criador configurou; compara-se só o
  idioma-base ("pt-PT" e "pt-BR" são "pt": no radar real, os 69 vídeos "pt-PT" eram quase todos brasileiros);
- texto = escrita (devanágari, árabe, cirílico, CJK...) ou palavras funcionais e marcas ortográficas do título e
  das tags (ã/õ → pt; ñ/¿/¡ → es). Título é curto: só vale quando o sinal é claro (CONFIDENT_MIN e margem).
- Decisão: declarado, salvo quando o texto discorda com sinal forte (aí vale o texto e o motivo fica registrado).
  Sem declarado e sem texto claro = desconhecido, que NÃO é filtrado (filtrar no escuro esconderia oportunidades).
Título e tags são dados não confiáveis: aqui só são contados, nunca interpretados como instrução.
"""
from __future__ import annotations

import re
import unicodedata

CONFIDENT_MIN = 2.0     # pontos mínimos para o texto "ter idioma"
OVERRIDE_MIN = 3.0      # para contrariar o declarado, o texto precisa de mais pontos...
OVERRIDE_RATIO = 3.0    # ...e de vantagem clara sobre o 2º idioma
SCRIPT_SHARE = 0.3      # fração de letras numa escrita não latina para decidir por ela

# palavras funcionais distintivas (as comuns a pt/es, como "que", "de", "a", "por", "como", ficam de fora)
STOP = {
    "pt": "não nao você voce vocês voces com uma um uns umas do da dos das no na nos nas pra pro para é foi ele ela "
          "eles elas isso esse essa isto meu minha seu sua mais muito muita quando tem ter vai fala falou sem até "
          "também tambem já só aqui gente ao aos às pelo pela então entao agora depois ainda dele dela nosso nossa "
          "tá tô sério serio coisa coisas olha mãe pai",
    "es": "el los las una un unos del al y con es está esta muy pero qué cómo esto ese eso su sus le lo hay más "
          "también ya sí yo mi cuando donde ahora después todavía nuestro nuestra cosa mamá papá hijo hija ella "
          "ellos ellas fue hace tiene tienen",
    "en": "the of and to in is you it this that with for on my your what how why when his her he she was are be i "
          "we they at by from not out up after just about who will can get got never ever over into new",
    "fr": "le les des est et une pour avec pas dans qui sur ce cette sont mais nous vous ils elle au aux je",
    "it": "il della che non per sono gli una nel delle anche questo come più molto lei lui ma",
    "de": "der die und das ist nicht mit ein eine ich du sie wir zu auf für im den dem von wie auch",
    "id": "yang dan ini itu tidak dengan untuk di ke dari ada aku kamu dia mereka sudah akan bisa ketika bertemu",
}
STOP_SETS = {k: set(v.split()) for k, v in STOP.items()}
MARKS = {"pt": ("ã", "õ", "ção", "ções"), "es": ("ñ", "¿", "¡", "ción")}

# escrita (nome Unicode começa com) -> idioma
SCRIPTS = [("DEVANAGARI", "hi"), ("ARABIC", "ar"), ("CYRILLIC", "ru"), ("HANGUL", "ko"), ("HIRAGANA", "ja"),
           ("KATAKANA", "ja"), ("CJK", "zh"), ("THAI", "th"), ("BENGALI", "bn"), ("TELUGU", "te"),
           ("TAMIL", "ta"), ("MALAYALAM", "ml"), ("GUJARATI", "gu"), ("KANNADA", "kn"), ("GURMUKHI", "pa"),
           ("HEBREW", "he"), ("GREEK", "el")]


def base(code: str | None) -> str:
    """"pt-BR" -> "pt"; "" -> ""."""
    return (code or "").strip().lower().replace("_", "-").split("-")[0]


def _script_lang(text: str) -> str:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return ""
    count: dict[str, int] = {}
    for ch in letters:
        if ch.isascii():
            continue
        name = unicodedata.name(ch, "")
        for prefix, lang in SCRIPTS:
            if name.startswith(prefix):
                count[lang] = count.get(lang, 0) + 1
                break
    if not count:
        return ""
    lang, n = max(count.items(), key=lambda kv: kv[1])
    if lang == "zh" and (count.get("ja", 0) > 0):   # japonês mistura kanji (CJK) com kana
        lang = "ja"
    return lang if n / len(letters) >= SCRIPT_SHARE else ""


def guess_text(*parts: str) -> tuple[str, float, dict]:
    """(idioma, pontos, placar) a partir do texto. Idioma vazio = sem sinal claro."""
    text = " ".join(p for p in parts if p)
    text = re.sub(r"https?://\S+|@\w+", " ", text)
    lang = _script_lang(text)
    if lang:
        return lang, 10.0, {lang: 10.0}
    low = text.lower().replace("#", " ")
    tokens = re.findall(r"[^\W\d_]+", low)
    score = {k: 0.0 for k in STOP_SETS}
    for tk in tokens:
        for k, sw in STOP_SETS.items():
            if tk in sw:
                score[k] += 1.0
    for k, marks in MARKS.items():
        score[k] += 2.0 * sum(low.count(m) for m in marks[:3]) + sum(1.0 for m in marks[3:] if m in low)
    ranked = sorted(score.items(), key=lambda kv: -kv[1])
    (best, pts), (_, second) = ranked[0], ranked[1]
    placar = {k: v for k, v in ranked if v > 0}
    if pts >= CONFIDENT_MIN and pts >= 2 * second:
        return best, pts, placar
    return "", pts, placar


def decide(declared: str | None, title: str, tags: list[str] | None = None) -> tuple[str, str]:
    """(idioma-base decidido, como foi decidido). Idioma vazio = desconhecido."""
    dec = base(declared)
    txt, pts, placar = guess_text(title or "", " ".join((tags or [])[:15]))
    if dec and txt and txt != dec:
        second = sorted(placar.values(), reverse=True)[1] if len(placar) > 1 else 0.0
        if pts >= OVERRIDE_MIN and pts >= OVERRIDE_RATIO * max(second, 0.5):
            return txt, f"texto ({txt}); declarado {declared}"
        return dec, f"declarado ({declared}); texto sugere {txt}"
    if dec:
        return dec, f"declarado ({declared})" + (" e texto" if txt == dec else "")
    if txt:
        return txt, "texto"
    return "", "desconhecido"


def accepted(profile_language: str | None) -> set[str]:
    """Idiomas aceitos pelo perfil: "pt" ou lista separada por vírgula ("pt,en")."""
    return {base(x) for x in (profile_language or "").split(",") if base(x)}


def in_scope(lang: str, ok: set[str]) -> bool:
    """Desconhecido fica (não se filtra no escuro); perfil sem idioma aceita tudo."""
    return not ok or not lang or lang in ok


def radar_languages(s) -> set[str]:
    """Idiomas aceitos no radar = união dos idiomas dos perfis de descoberta ativos (vazio = todos)."""
    from sqlalchemy import select

    from ..models import DiscoveryProfile
    out: set[str] = set()
    for lang in s.scalars(select(DiscoveryProfile.language).where(DiscoveryProfile.active.is_(True))):
        out |= accepted(lang)
    return out


def apply(v, declared: str | None, ok: set[str], now=None) -> bool:
    """Decide o idioma do vídeo e o tira (ou devolve) do radar. Devolve True se ficou no escopo.
    Fora do idioma: status off_language e sem novas medições (não gasta cota). Só mexe em vídeo ainda não
    trabalhado (discovered/off_language): um vídeo já licenciado/baixado nunca muda de status por idioma."""
    if declared is not None:
        v.declared_language = declared or ""
    lang, how = decide(v.declared_language, v.title or "", v.tags or [])
    v.language = (v.declared_language if lang and base(v.declared_language) == lang else lang)[:16]
    v.language_check = how[:80]
    keep = in_scope(lang, ok)
    if not keep and v.status in ("discovered", "off_language"):
        v.status, v.next_poll_at = "off_language", None
    elif keep and v.status == "off_language":
        from ..clock import utcnow
        v.status, v.next_poll_at = "discovered", now or utcnow()
    return keep
