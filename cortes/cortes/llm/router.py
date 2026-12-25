"""Roteador: cache, orçamento diário, novas tentativas, validação por esquema e registro (LLMCall)."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..models import LLMCall
from .base import LLMError, LLMRequest, LLMResponse
from .providers import UNKNOWN_PRICE, make_provider

# Cada papel aceita uma cadeia de reserva separada por vírgula: se o 1º estiver indisponível (503/429 após as
# novas tentativas), usa o próximo. O modelo que respondeu fica registrado em LLMCall e na análise.
# ATENÇÃO (2026-12-24): a chave atual é do NÍVEL GRATUITO e COMPARTILHADA com os pipelines de produção, com limite
# de 20 requisições/dia POR MODELO. gemini-3.5-flash fica FORA das cadeias porque é o modelo dos roteiros da produção.
# No nível gratuito o Google pode usar o conteúdo para melhorar produtos: não enviar material licenciado de parceiro
# por esta chave (usar chave paga/própria: CORTES_GEMINI_API_KEY).
DEFAULT_MAIN = ("gemini:gemini-3.8-flash,gemini:gemini-3.6-flash,gemini:gemini-3.7-flash,gemini:gemini-3.5-flash-lite,"
                "cloudflare:@cf/qwen/qwen3-30b-a3b-fp8,openrouter:google/gemma-4-31b-it:free,llamacpp:local")
def blocked_models() -> set[str]:
    """gemini-3.5-flash é o modelo de roteiros da PRODUÇÃO (outro projeto, mesma conta): nunca usar aqui."""
    return {x.strip() for x in os.environ.get("CORTES_LLM_BLOCKED", "gemini-3.5-flash").split(",") if x.strip()}


DEFAULT_JUDGE = ("groq:openai/gpt-oss-120b,gemini:gemini-3.1-flash-lite,gemini:gemini-2.5-flash-lite,"
                 "gemini:gemini-3.6-flash,cloudflare:@cf/qwen/qwen3-30b-a3b-fp8,llamacpp:local")  # outro modelo


class BudgetExceeded(RuntimeError):
    pass


def _hash(provider: str, model: str, req: LLMRequest) -> str:
    raw = json.dumps([provider, model, req.system, req.prompt, req.json_schema(), req.temperature], ensure_ascii=False,
                     sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _extract_json(text: str):
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        i, j = t.find("{"), t.rfind("}")
        if i >= 0 and j > i:
            return json.loads(t[i:j + 1])
        raise


class LLMRouter:
    def __init__(self, session: Session, roles: dict[str, object] | None = None, *, max_calls_day: int | None = None,
                 max_usd_day: float | None = None, retries: int = 3, use_cache: bool = True):
        self.s = session
        self.roles = roles or {}
        self.max_calls_day = max_calls_day if max_calls_day is not None else int(os.environ.get("CORTES_LLM_MAX_CALLS_DAY", "80"))
        self.max_usd_day = max_usd_day if max_usd_day is not None else float(os.environ.get("CORTES_LLM_MAX_USD_DAY", "2.0"))
        self.retries, self.use_cache = retries, use_cache

    def providers(self, role: str) -> list:
        if role not in self.roles:
            spec = os.environ.get(f"CORTES_LLM_{role.upper()}", DEFAULT_MAIN if role == "main" else DEFAULT_JUDGE)
            built = []
            for x in [x.strip() for x in spec.split(",") if x.strip()]:
                if x.partition(":")[2] in blocked_models():
                    continue   # modelo da produção (ou outro bloqueado): nunca usar, mesmo se configurado
                p = make_provider(x)
                if p is not None:   # sem chave: fica fora da cadeia (sem erro)
                    built.append(p)
            self.roles[role] = built
        r = self.roles[role]
        r = r if isinstance(r, list) else [r]
        if getattr(self, "local_only", False):
            # licença não permite mandar a transcrição para IA externa: só modelos que rodam nesta máquina
            r = [p for p in r if getattr(p, "local", False)]
            if not r:
                raise LLMError("a licença desta mídia não permite IA externa e não há modelo local configurado "
                               "(CORTES_LLM_* com llamacpp:/ollama:)", retryable=False)
        return r

    def provider(self, role: str):
        """Provedor preferido do papel (o que respondeu por último, se houve troca para reserva)."""
        return getattr(self, "_last", {}).get(role) or self.providers(role)[0]

    def _check_budget(self) -> None:
        since = utcnow() - timedelta(days=1)
        with Session(bind=self.s.get_bind()) as ls:   # lê o que _log gravou, sem depender da transação do chamador
            n, usd = ls.execute(select(func.count(LLMCall.id), func.coalesce(func.sum(LLMCall.cost_usd), 0.0))
                                .where(LLMCall.created_at >= since)).one()
        if n >= self.max_calls_day:
            raise BudgetExceeded(f"teto de {self.max_calls_day} chamadas de IA em 24h atingido")
        if usd >= self.max_usd_day:
            raise BudgetExceeded(f"teto de US$ {self.max_usd_day:.2f} em 24h atingido (gasto estimado {usd:.4f})")

    @staticmethod
    def _budget_cost(prov, resp: LLMResponse) -> tuple[float, bool]:
        """Custo para o orçamento: o do provedor; sem preço conhecido, um preço conservador (nunca zero)."""
        if resp.cost_usd is not None:
            return resp.cost_usd, True
        if getattr(prov, "local", False):
            return 0.0, True
        return round(resp.input_tokens / 1e6 * UNKNOWN_PRICE[0] + resp.output_tokens / 1e6 * UNKNOWN_PRICE[1], 6), False

    def _log(self, prov, req: LLMRequest, h: str, resp: LLMResponse | None, err: str = "") -> None:
        # sessão PRÓPRIA: registrar a chamada não pode comitar escritas pendentes de quem chamou
        cost, known = self._budget_cost(prov, resp) if resp else (None, True)
        body = {"text": resp.text} if resp and not err else {}
        if resp and not known:
            body["cost_is_conservative_estimate"] = True
        with Session(bind=self.s.get_bind()) as ls:
            ls.add(LLMCall(provider=prov.name, model=getattr(prov, "model", ""), purpose=req.purpose, request_hash=h,
                           input_tokens=resp.input_tokens if resp else 0, output_tokens=resp.output_tokens if resp else 0,
                           cost_usd=cost, latency_ms=resp.latency_ms if resp else 0,
                           ok=resp is not None and not err, error=err[:2000], response=body))
            ls.commit()

    def _provider_limits(self, prov, req: LLMRequest) -> None:
        """Teto diário LOCAL por provedor (abaixo do publicado) e tamanho máximo do prompt. Estourar = pular para o
        próximo da cadeia, sem chamar a API."""
        max_in = getattr(prov, "max_in", 0)
        est = (len(req.system) + len(req.prompt)) // 3   # pt-BR: ~3 caracteres por token (conservador)
        if max_in and est > max_in:
            raise LLMError(f"{prov.name}: prompt de ~{est} tokens acima do limite de {max_in}", status=413)
        cap = getattr(prov, "day_cap", 0)
        if cap:
            since = utcnow() - timedelta(hours=24)
            n = self.s.scalar(select(func.count(LLMCall.id)).where(
                LLMCall.provider == prov.name, LLMCall.created_at >= since)) or 0
            if n >= cap:
                raise LLMError(f"{prov.name}: teto local de {cap} chamadas/24 h atingido", status=429,
                               quota_scope="day")

    def _call(self, prov, req: LLMRequest, h: str) -> LLMResponse:
        last: Exception | None = None
        self._provider_limits(prov, req)
        for attempt in range(self.retries + 1):
            self._check_budget()
            try:
                resp = prov.complete(req)
                self._log(prov, req, h, resp)
                return resp
            except LLMError as e:
                last = e
                self._log(prov, req, h, None, str(e))
                # 429 de COTA esgotada: insistir no mesmo modelo só gasta tentativas (e a cota de quem divide a
                # chave). Sai já para o próximo modelo da cadeia. 503 (sobrecarga): no máximo 1 nova tentativa.
                daily = e.status == 429 and e.quota_scope == "day"
                overloaded = e.status == 503 and attempt >= 1
                if not e.retryable or attempt == self.retries or daily or overloaded:
                    break
                if e.status == 429 and e.retry_after is not None and e.retry_after <= 90:
                    time.sleep(e.retry_after + 1.0)          # limite por minuto: espera o que o provedor pediu
                elif e.status == 429 and e.retry_after is None and e.quota_scope != "minute":
                    break                                   # cota sem prazo informado: próximo modelo
                else:
                    time.sleep(min(60.0, 5.0 * 2 ** attempt) * random.uniform(0.8, 1.2))
        raise last  # type: ignore[misc]

    def complete(self, req: LLMRequest, role: str = "main") -> LLMResponse:
        provs = self.providers(role)
        if self.use_cache:  # resposta já paga por QUALQUER modelo da cadeia vale (evita refazer após reserva)
            for prov in provs:
                hit = self._cached(prov, req)
                if hit is not None:
                    self._last = {**getattr(self, "_last", {}), role: prov}
                    return hit
        last_err: Exception | None = None
        for i, prov in enumerate(provs):
            try:
                resp = self._complete_with(prov, req)
                self._last = {**getattr(self, "_last", {}), role: prov}
                return resp
            except LLMError as e:
                last_err = e
                # 404 = modelo indisponível; 413 = prompt grande demais p/ esse provedor; 429 de cota: próximo
                if (not e.retryable and e.status not in (404, 413, 429)) or i == len(provs) - 1:
                    raise
        raise last_err  # type: ignore[misc]

    def _cached(self, prov, req: LLMRequest) -> LLMResponse | None:
        h = _hash(prov.name, getattr(prov, "model", ""), req)
        hit = self.s.scalar(select(LLMCall).where(LLMCall.request_hash == h, LLMCall.ok.is_(True))
                            .order_by(LLMCall.id.desc()).limit(1))
        if hit is None or not hit.response.get("text"):
            return None
        resp = LLMResponse(text=hit.response["text"], provider=hit.provider, model=hit.model, cached=True)
        if req.schema is None:
            return resp
        try:
            resp.data = req.schema.model_validate(_extract_json(resp.text))
            return resp
        except (ValidationError, json.JSONDecodeError):
            return None

    def _complete_with(self, prov, req: LLMRequest) -> LLMResponse:
        h = _hash(prov.name, getattr(prov, "model", ""), req)   # o cache é consultado em complete(), na cadeia toda
        resp = self._call(prov, req, h)
        if req.schema is None:
            return resp
        try:
            resp.data = req.schema.model_validate(_extract_json(resp.text))
            return resp
        except (ValidationError, json.JSONDecodeError) as e:
            # uma tentativa de correção: devolve o erro ao modelo
            fix = LLMRequest(system=req.system, prompt=req.prompt + "\n\nSua resposta anterior era inválida para o "
                             f"esquema. Erro: {str(e)[:1500]}\nResponda novamente só com JSON válido.",
                             schema=req.schema, temperature=req.temperature, max_output_tokens=req.max_output_tokens,
                             purpose=req.purpose + ":repair")
            resp2 = self._call(prov, fix, _hash(prov.name, getattr(prov, "model", ""), fix))
            try:
                resp2.data = req.schema.model_validate(_extract_json(resp2.text))
            except (ValidationError, json.JSONDecodeError) as e2:
                # nunca devolve dado fora do esquema; deixa a cadeia tentar o próximo modelo
                raise LLMError(f"{prov.name}:{getattr(prov, 'model', '')} respondeu fora do esquema 2 vezes: "
                               f"{str(e2)[:300]}", retryable=True) from e2
            # a resposta corrigida passa a ser o cache do pedido ORIGINAL (reexecução não paga 2 chamadas de novo)
            with Session(bind=self.s.get_bind()) as ls:
                row = ls.scalar(select(LLMCall).where(LLMCall.request_hash == h, LLMCall.ok.is_(True))
                                .order_by(LLMCall.id.desc()).limit(1))
                if row is not None:
                    row.response = {"text": resp2.text, "repaired": True}
                    ls.commit()
            resp2.input_tokens += resp.input_tokens
            resp2.output_tokens += resp.output_tokens
            return resp2


def get_router(session: Session, **kw) -> LLMRouter:
    return LLMRouter(session, **kw)


def usage_since(s: Session, since: datetime) -> dict:
    n, tin, tout, usd = s.execute(select(func.count(LLMCall.id), func.coalesce(func.sum(LLMCall.input_tokens), 0),
                                         func.coalesce(func.sum(LLMCall.output_tokens), 0),
                                         func.coalesce(func.sum(LLMCall.cost_usd), 0.0))
                                  .where(LLMCall.created_at >= since, LLMCall.ok.is_(True))).one()
    return {"calls": n, "input_tokens": tin, "output_tokens": tout, "cost_usd_est": round(usd, 4)}
