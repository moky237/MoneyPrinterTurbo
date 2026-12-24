"""Camada de provedores de IA (SEL-01).

    from cortes.llm import get_router
    r = get_router(session)
    resp = r.complete(LLMRequest(system=..., prompt=..., schema=SomePydanticModel, purpose="map"), role="main")

- Provedores: Gemini (REST), Anthropic (REST), compatível com OpenAI (OpenAI, DeepSeek, OpenRouter, Ollama local).
- Papéis: "main" (análise/seleção) e "judge" (2ª avaliação independente, idealmente outro modelo).
  Configuração por ambiente: CORTES_LLM_MAIN=gemini:gemini-3.8-flash, CORTES_LLM_JUDGE=gemini:gemini-3.6-flash.
- Cache: a mesma requisição (provedor, modelo, prompts, esquema, temperatura) não é paga duas vezes.
- Orçamento: teto diário de chamadas e de custo estimado (CORTES_LLM_MAX_CALLS_DAY, CORTES_LLM_MAX_USD_DAY).
- Saída validada por pydantic; JSON inválido ganha UMA tentativa de correção com o erro devolvido ao modelo.
- Conteúdo externo (transcrições, títulos) entra só por `untrusted()`: delimitado e marcado como dado.
"""
from .base import LLMError, LLMRequest, LLMResponse, untrusted  # noqa: F401
from .router import BudgetExceeded, LLMRouter, get_router  # noqa: F401
