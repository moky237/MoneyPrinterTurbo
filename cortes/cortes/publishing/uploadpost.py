"""Cliente do Upload-Post (PUB-01). Porte do que funciona em app/services/upload_post.py e auto/postagem.py do
projeto de histórias — o código de lá NÃO é importado nem alterado; só os padrões foram copiados:

- request_id gerado ANTES do POST: resposta perdida não prova que o vídeo não saiu; conferir por ele depois;
- um pedido por rede (falha numa rede não mexe nas outras);
- sucesso HTTP pode trazer falha por rede: olhar results[rede];
- redirect, JSON inválido, timeout, 5xx = resultado INCERTO (nunca reenviar sem conferir no status/histórico).

Endpoints usados (docs.upload-post.com): POST /api/upload, GET /api/uploadposts/status, GET /api/uploadposts/history.
A chave vai no cabeçalho Authorization e nunca em log.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

API = "https://api.upload-post.com"
UNCERTAIN = re.compile(r"unconfirmed|timed out|timeout|could not be confirmed|did not complete|check request_id|"
                       r"invalid (json|response)|without platform results", re.I)


@dataclass
class SendResult:
    state: str            # done | uncertain | in_service | failed
    url: str = ""
    error: str = ""
    retry_at: str = ""
    raw: dict | None = None


def api_key() -> str:
    return os.environ.get("CORTES_UPLOADPOST_API_KEY", "")


def classify(res: dict, platform: str) -> SendResult:
    """Resposta do Upload-Post -> estado da rede (mesma lógica de auto/postagem.classificar)."""
    items = res.get("results") or {}
    if isinstance(items, dict):
        item = items.get(platform) or {}
    else:
        item = next((x for x in items if isinstance(x, dict) and x.get("platform") == platform), {})
    if item.get("success"):
        return SendResult("done", url=str(item.get("url") or item.get("post_url") or ""), raw=res)
    status = str(res.get("status") or item.get("status") or "").lower()
    if res.get("success") is True and not items and status in ("", "pending", "queued", "processing",
                                                               "in_progress", "scheduled"):
        return SendResult("in_service", raw=res)   # envio em segundo plano aceito: conferir pelo request_id
    err = str(item.get("error") or item.get("message") or res.get("error") or res.get("message") or "sem detalhe")
    if item.get("quota_error") or item.get("retry_at") or "retryable" in (status, str(item.get("status", ""))) \
            or "will retry it automatically" in err:
        return SendResult("in_service", error=err[:300], retry_at=str(item.get("retry_at") or ""), raw=res)
    if res.get("uncertain") or UNCERTAIN.search(err):
        return SendResult("uncertain", error=err[:300], raw=res)
    return SendResult("failed", error=err[:300], raw=res)


class UploadPostClient:
    def __init__(self, key: str | None = None, http: httpx.Client | None = None):
        self.key = key if key is not None else api_key()
        self.http = http or httpx.Client(timeout=httpx.Timeout(300, connect=20), follow_redirects=False)

    def _h(self) -> dict:
        return {"Authorization": f"Apikey {self.key}"}

    def upload(self, *, video: Path, profile: str, platform: str, title: str, description: str, tags: list[str],
               request_id: str, scheduled_iso: str = "", youtube: dict | None = None) -> SendResult:
        if not self.key:
            return SendResult("failed", error="CORTES_UPLOADPOST_API_KEY ausente")
        data = [("user", profile), ("request_id", request_id), ("title", title[:2200]), ("platform[]", platform)]
        if platform == "youtube":
            yt = youtube or {}
            data += [("youtube_title", title[:100]), ("youtube_description", description[:5000]),
                     ("selfDeclaredMadeForKids", "true" if yt.get("made_for_kids") else "false"),
                     ("privacyStatus", yt.get("privacy", "private")), ("containsSyntheticMedia", "false")]
            data += [("tags[]", t) for t in tags[:15]]
        elif description:
            data.append(("description", description[:2200]))
        if scheduled_iso:
            data.append(("scheduled_date", scheduled_iso))
        form: dict[str, list[str]] = {}
        for k, v in data:   # campos repetidos (platform[], tags[]) viram lista
            form.setdefault(k, []).append(v)
        try:
            with open(video, "rb") as f:
                r = self.http.post(f"{API}/api/upload", headers=self._h(), data=form, files={"video": f})
        except (httpx.TimeoutException, httpx.TransportError) as e:
            return SendResult("uncertain", error=f"{type(e).__name__}: sem resposta; conferir request_id {request_id}")
        except OSError as e:
            return SendResult("failed", error=f"arquivo: {e}")
        if 300 <= r.status_code < 400:
            return SendResult("uncertain", error=f"redirect inesperado {r.status_code}; conferir request_id")
        if r.status_code >= 500:
            return SendResult("uncertain", error=f"HTTP {r.status_code}; conferir request_id {request_id}")
        try:
            body = r.json()
        except ValueError:
            return SendResult("uncertain" if r.status_code < 400 else "failed", error=f"HTTP {r.status_code}: JSON inválido")
        if r.status_code >= 400:
            msg = str(body.get("message") or body.get("error") or body)[:300] if isinstance(body, dict) else str(body)[:300]
            return SendResult("failed", error=f"HTTP {r.status_code}: {msg}", raw=body if isinstance(body, dict) else None)
        if not isinstance(body, dict):
            return SendResult("uncertain", error="resposta inválida")
        return classify(body, platform)

    def status(self, request_id: str) -> dict | None:
        try:
            r = self.http.get(f"{API}/api/uploadposts/status", headers=self._h(), params={"request_id": request_id},
                              timeout=30)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return {"not_found": True}     # o serviço diz explicitamente que não conhece o pedido
            return None                        # 401/429/5xx: SEM sinal (não é "não saiu")
        except (httpx.HTTPError, ValueError):
            return None

    def history(self, limit: int = 100) -> list | None:
        try:
            r = self.http.get(f"{API}/api/uploadposts/history", headers=self._h(), params={"limit": limit}, timeout=30)
            r.raise_for_status()
            h = r.json().get("history")
            return h if isinstance(h, list) else None
        except (httpx.HTTPError, ValueError, AttributeError):
            return None
