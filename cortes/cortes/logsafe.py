"""Proteção de credenciais nos logs (SEC). Depois do vazamento da chave do YouTube pelo log do httpx (URL com ?key=),
todo log passa por este filtro, que troca por *** qualquer coisa com cara de segredo. É a 2ª barreira: a 1ª é não
colocar segredo em URL/mensagem (chave no cabeçalho, ver youtube.py e publishing/uploadpost.py).
"""
from __future__ import annotations

import logging
import os
import re

PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),                          # chaves Google
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),                           # OpenAI/OpenRouter/Anthropic
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),                             # Groq
    re.compile(r"hf_[A-Za-z0-9]{20,}"),                              # Hugging Face
    re.compile(r"(?i)(apikey|api[_-]?key|x-goog-api-key|authorization|token|secret|password|senha)"
               r"([\"']?\s*[:=]\s*|\s+)([\"']?)(bearer\s+|apikey\s+)?[^\s\"'&,;]{6,}"),
    re.compile(r"(?i)([?&](key|token|access_token|api_key|sig)=)[^&\s\"']+"),
    re.compile(r"rtsp://[^\s:@/]+:[^\s@/]+@"),                       # senha em URL RTSP
    re.compile(r"(?i)(https?://)[^\s:@/]+:[^\s@/]+@"),               # usuário:senha@ em URL
]


def _secret_values() -> list[str]:
    """Valores das variáveis de ambiente que são segredos (CORTES_*KEY*, *TOKEN*, *SECRET*)."""
    out = []
    for k, v in os.environ.items():
        if v and len(v) >= 8 and re.search(r"KEY|TOKEN|SECRET|PASSWORD", k) and k.startswith(("CORTES_", "GEMINI",
                                                                                                  "GROQ", "OPENROUTER")):
            out.append(v)
    return out


def redact(text: str) -> str:
    for v in _secret_values():
        text = text.replace(v, "***")
    for p in PATTERNS:
        if p.groups >= 3:
            text = p.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}***", text)
        elif p.groups >= 1:
            text = p.sub(lambda m: f"{m.group(1)}***", text)
        else:
            text = p.sub("***", text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001
            return True
        clean = redact(msg)
        if clean != msg:
            record.msg, record.args = clean, None
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


def install() -> None:
    """Liga o filtro em todos os handlers do logger raiz (e nos que forem criados depois via basicConfig)."""
    root = logging.getLogger()
    f = RedactFilter()
    for h in root.handlers:
        if not any(isinstance(x, RedactFilter) for x in h.filters):
            h.addFilter(f)
    for noisy in ("httpx", "httpcore"):   # registram a URL inteira de cada requisição
        logging.getLogger(noisy).setLevel(logging.WARNING)
