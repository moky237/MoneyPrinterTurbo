"""Adaptadores HTTP dos provedores. Sem SDKs (menos dependências, mesmo comportamento de erro/tempo)."""
from __future__ import annotations

import json
import os
import re
import time

import httpx

from .base import LLMError, LLMRequest, LLMResponse

# US$ por 1M de tokens (entrada, saída incluindo "thinking"). Fonte: página oficial de preços do Gemini lida em
# 2026-12-24 (3.6/3.8 Flash: 0,75/3,75 até 31/12/2026 e 1,50/7,50 a partir de 01/01/2027; 3.5 Flash-Lite 0,30/2,50
# pela extração do restante da página). Modelos sem preço conhecido ficam com custo None (tokens são registrados).
PRICES: dict[str, tuple[float, float]] = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
}
# Modelo sem preço conhecido: para o ORÇAMENTO usa-se este preço conservador (fail-closed), nunca "grátis".
UNKNOWN_PRICE: tuple[float, float] = (3.0, 15.0)
# Nível gratuito: custo real zero (o custo acima é o que SERIA cobrado no nível pago, para orçamento).
PRICES_FROM_2027: dict[str, tuple[float, float]] = {"gemini-3.8-flash": (1.50, 7.50), "gemini-3.6-flash": (1.50, 7.50)}


def estimate_cost(model: str, tin: int, tout: int, year: int | None = None) -> float | None:
    table = PRICES_FROM_2027 if (year or time.gmtime().tm_year) >= 2027 and model in PRICES_FROM_2027 else PRICES
    p = table.get(model)
    if not p:
        return None
    return round(tin / 1e6 * p[0] + tout / 1e6 * p[1], 6)


def _classify(r: httpx.Response, provider: str) -> LLMError:
    retry = r.status_code in (408, 429, 500, 502, 503, 504)
    txt = r.text
    retry_after, scope = None, ""
    m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', txt)
    if m:
        retry_after = float(m.group(1))
    elif r.headers.get("retry-after", "").isdigit():
        retry_after = float(r.headers["retry-after"])
    q = " ".join(re.findall(r'"quotaId":\s*"([^"]+)"', txt))
    if "PerDay" in q or "per day" in txt.lower():
        scope = "day"
    elif "PerMinute" in q or "per minute" in txt.lower():
        scope = "minute"
    return LLMError(f"{provider} HTTP {r.status_code}: {txt[:3000]}", retryable=retry, status=r.status_code,
                    retry_after=retry_after, quota_scope=scope)


class GeminiProvider:
    name = "gemini"
    API = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, model: str, api_key: str | None = None, http: httpx.Client | None = None):
        self.model = model
        self.key = api_key or os.environ.get("CORTES_GEMINI_API_KEY", "")
        if not self.key:
            raise LLMError("defina CORTES_GEMINI_API_KEY")
        self.http = http or httpx.Client(timeout=httpx.Timeout(300.0, connect=15.0))

    def complete(self, req: LLMRequest) -> LLMResponse:
        gen = {"temperature": req.temperature, "maxOutputTokens": req.max_output_tokens}
        sch = req.json_schema()
        if sch:
            gen["responseMimeType"] = "application/json"
            gen["responseJsonSchema"] = sch
        body = {"systemInstruction": {"parts": [{"text": req.system}]},
                "contents": [{"role": "user", "parts": [{"text": req.prompt}]}], "generationConfig": gen}
        t0 = time.perf_counter()
        try:
            r = self.http.post(f"{self.API}/{self.model}:generateContent", headers={"x-goog-api-key": self.key}, json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"gemini rede: {e}", retryable=True) from e
        if r.status_code != 200:
            raise _classify(r, "gemini")
        d = r.json()
        cand = (d.get("candidates") or [{}])[0]
        parts = cand.get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            raise LLMError(f"gemini sem texto (finishReason={cand.get('finishReason')})", retryable=True)
        u = d.get("usageMetadata", {})
        tin = int(u.get("promptTokenCount", 0))
        tout = int(u.get("candidatesTokenCount", 0)) + int(u.get("thoughtsTokenCount", 0))
        return LLMResponse(text=text, provider=self.name, model=d.get("modelVersion") or self.model, input_tokens=tin,
                           output_tokens=tout, cost_usd=estimate_cost(self.model, tin, tout),
                           latency_ms=int((time.perf_counter() - t0) * 1000),
                           meta={"finish": cand.get("finishReason"), "service_tier": u.get("serviceTier")})


class AnthropicProvider:
    """Claude via Messages API. Sem chave configurada nesta máquina (2026-12-24): pronto para quando houver."""
    name = "anthropic"
    API = "https://api.anthropic.com/v1/messages"

    def __init__(self, model: str, api_key: str | None = None, http: httpx.Client | None = None):
        self.model = model
        self.key = api_key or os.environ.get("CORTES_ANTHROPIC_API_KEY", "")
        if not self.key:
            raise LLMError("defina CORTES_ANTHROPIC_API_KEY")
        self.http = http or httpx.Client(timeout=httpx.Timeout(300.0, connect=15.0))

    def complete(self, req: LLMRequest) -> LLMResponse:
        sch = req.json_schema()
        prompt = req.prompt
        if sch:
            prompt += "\n\nResponda APENAS com um objeto JSON válido neste esquema:\n" + json.dumps(sch, ensure_ascii=False)
        body = {"model": self.model, "max_tokens": req.max_output_tokens, "temperature": req.temperature,
                "system": req.system, "messages": [{"role": "user", "content": prompt}]}
        t0 = time.perf_counter()
        try:
            r = self.http.post(self.API, headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"}, json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"anthropic rede: {e}", retryable=True) from e
        if r.status_code != 200:
            raise _classify(r, "anthropic")
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage", {})
        return LLMResponse(text=text, provider=self.name, model=d.get("model", self.model),
                           input_tokens=int(u.get("input_tokens", 0)), output_tokens=int(u.get("output_tokens", 0)),
                           cost_usd=None, latency_ms=int((time.perf_counter() - t0) * 1000))


class OpenAICompatProvider:
    """OpenAI e compatíveis (DeepSeek, OpenRouter, Ollama local em http://localhost:11434/v1)."""
    name = "openai"

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None,
                 http: httpx.Client | None = None):
        self.model = model
        self.key = api_key or os.environ.get("CORTES_OPENAI_API_KEY", "")
        self.base = (base_url or os.environ.get("CORTES_OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.http = http or httpx.Client(timeout=httpx.Timeout(600.0, connect=15.0))

    def complete(self, req: LLMRequest) -> LLMResponse:
        body = {"model": self.model, "temperature": req.temperature, "max_tokens": req.max_output_tokens,
                "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.prompt}]}
        sch = req.json_schema()
        if sch:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": sch}}
        t0 = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            r = self.http.post(f"{self.base}/chat/completions", headers=headers, json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"openai-compat rede: {e}", retryable=True) from e
        if r.status_code != 200:
            raise _classify(r, "openai")
        d = r.json()
        u = d.get("usage", {})
        return LLMResponse(text=d["choices"][0]["message"]["content"] or "", provider=self.name, model=self.model,
                           input_tokens=int(u.get("prompt_tokens", 0)), output_tokens=int(u.get("completion_tokens", 0)),
                           latency_ms=int((time.perf_counter() - t0) * 1000))


def make_provider(spec: str):
    """'gemini:gemini-3.8-flash' | 'anthropic:claude-sonnet-5-5' | 'openai:gpt-x' | 'ollama:qwen3:8b'."""
    kind, _, model = spec.partition(":")
    if kind == "gemini":
        return GeminiProvider(model)
    if kind == "anthropic":
        return AnthropicProvider(model)
    if kind == "openai":
        return OpenAICompatProvider(model)
    if kind == "ollama":
        prov = OpenAICompatProvider(model, api_key="", base_url=os.environ.get("CORTES_OLLAMA_URL", "http://localhost:11434/v1"))
        prov.local = True   # roda nesta máquina: custo em US$ zero
        return prov
    raise LLMError(f"provedor desconhecido: {spec!r}")
