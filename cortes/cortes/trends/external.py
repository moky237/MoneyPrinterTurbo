"""Indicador independente de assuntos e personalidades em alta (fontes FORA do YouTube). Ver R6 e ADR-021.

Fontes (todas públicas e gratuitas; conferidas em 2026-12-25):
- Wikimedia Pageviews (pt.wikipedia, top artigos do dia): dados CC0; exige User-Agent identificável;
- Google Trends "Trending Now" RSS (geo=BR): feed público; o robots.txt só bloqueia /explore (termos NÃO CONFIRMADOS);
- Apple Podcasts top BR (JSON do gerador de RSS): só como sinal, sem republicar nada.
Não usamos: páginas do YouTube (extração proibida), Google News RSS (robots.txt bloqueia), pytrends/explore,
Spotify, Reddit, TikTok Research (ver R6 §4).

Regra de conformidade: este indicador nunca recebe dado da YouTube API. O uso no YouTube é só como PALAVRA DE BUSCA
(search.list): quem ordena os vídeos é o próprio YouTube. Nota = momento próprio (views de hoje ÷ mediana dos
dias anteriores na NOSSA série; posição no feed), rotulada "métrica própria, fontes externas, não é do YouTube".
"""
from __future__ import annotations

import logging
import os
import re
import statistics
import xml.etree.ElementTree as ET
from urllib.parse import urlencode
from datetime import datetime, timedelta

import httpx
from sqlalchemy import delete, desc, func, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..models import ExternalSignal
from .signals import normalize

log = logging.getLogger("cortes.external")

WIKI_TOP = "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/pt.wikipedia/all-access/{y}/{m:02d}/{d:02d}"
GTRENDS = "https://trends.google.com/trending/rss?geo=BR"
APPLE_TOP = "https://rss.marketingtools.apple.com/api/v2/br/podcasts/top/100/podcasts.json"
# páginas que sempre aparecem no topo e não são assunto
WIKI_SKIP = re.compile(r"^(Wikipédia:|Especial:|Ficheiro:|Arquivo:|Ajuda:|Portal:|Categoria:|Predefinição:|Usuário)"
                       r"|^Página principal$|^Main_Page$|^-$", re.I)
KEEP_DAYS = 120


def user_agent() -> str:
    """Wikimedia pede User-Agent com forma de contato. O contato é configurável (nunca preenchido sozinho)."""
    contact = os.environ.get("CORTES_HTTP_CONTACT", "").strip()
    return f"cortes-radar/0.2 ({contact or 'contact not configured'}) httpx"


def _client(http: httpx.Client | None) -> httpx.Client:
    return http or httpx.Client(timeout=30, headers={"User-Agent": user_agent()}, follow_redirects=True)


def fetch_wikipedia(http: httpx.Client | None = None, day: datetime | None = None) -> list[dict]:
    day = day or (utcnow() - timedelta(days=1))   # o dia anterior é o último completo
    r = _client(http).get(WIKI_TOP.format(y=day.year, m=day.month, d=day.day))
    r.raise_for_status()
    arts = ((r.json().get("items") or [{}])[0]).get("articles") or []
    out = []
    for a in arts:
        title = str(a.get("article", ""))
        if not title or WIKI_SKIP.search(title):
            continue
        label = title.replace("_", " ")
        out.append({"source": "wikipedia", "key": normalize(label), "label": label, "value": float(a.get("views", 0)),
                    "url": f"https://pt.wikipedia.org/wiki/{title}", "details": {"rank": a.get("rank"),
                                                                                 "day": day.date().isoformat()}})
    return out[:200]


def fetch_gtrends(http: httpx.Client | None = None) -> list[dict]:
    r = _client(http).get(GTRENDS)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    ns = {"ht": "https://trends.google.com/trending/rss"}
    out = []
    for i, item in enumerate(root.iter("item")):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        traffic = (item.findtext("ht:approx_traffic", default="", namespaces=ns) or "").replace("+", "")
        traffic = traffic.replace(".", "").replace(",", "")
        mult = 1000 if traffic.lower().endswith("k") else 1_000_000 if traffic.lower().endswith("m") else 1
        try:
            val = float(re.sub(r"[^0-9]", "", traffic) or 0) * mult
        except ValueError:
            val = 0.0
        news = [(n.findtext("ht:news_item_title", default="", namespaces=ns) or "")[:200]
                for n in item.findall("ht:news_item", ns)][:3]
        out.append({"source": "gtrends", "key": normalize(title), "label": title[:300], "value": val,
                    "url": "https://trends.google.com/trends/explore?" + urlencode({"geo": "BR", "q": title}),
                    "details": {"position": i + 1, "news": news}})
    return out


def fetch_apple_podcasts(http: httpx.Client | None = None) -> list[dict]:
    r = _client(http).get(APPLE_TOP)
    r.raise_for_status()
    res = ((r.json().get("feed") or {}).get("results")) or []
    out = []
    for i, p in enumerate(res):
        name = str(p.get("name", "")).strip()
        if not name:
            continue
        out.append({"source": "apple_podcasts", "key": normalize(name), "label": name[:300], "kind": "podcast",
                    "value": float(len(res) - i), "url": str(p.get("url", "")),
                    "details": {"position": i + 1, "artist": str(p.get("artistName", ""))[:200],
                                "genres": [g.get("name") for g in p.get("genres") or [] if isinstance(g, dict)][:3]}})
    return out


FETCHERS = {"wikipedia": fetch_wikipedia, "gtrends": fetch_gtrends, "apple_podcasts": fetch_apple_podcasts}


def collect(s: Session, http: httpx.Client | None = None, now: datetime | None = None,
            sources: list[str] | None = None) -> dict:
    now = now or utcnow()
    out: dict = {}
    for name in sources or list(FETCHERS):
        try:
            rows = FETCHERS[name](http)
        except Exception as e:  # noqa: BLE001 - uma fonte fora do ar não derruba as outras
            log.warning("fonte externa %s falhou: %s", name, e)
            out[name] = f"erro: {type(e).__name__}"
            continue
        for r in rows:
            s.add(ExternalSignal(source=r["source"], key=r["key"][:200], label=r["label"], value=r["value"],
                                 kind=r.get("kind", "topic"), url=r.get("url", ""), details=r.get("details", {}),
                                 taken_at=now))
        out[name] = len(rows)
    s.execute(delete(ExternalSignal).where(ExternalSignal.taken_at < now - timedelta(days=KEEP_DAYS)))
    s.flush()
    return out


def rising(s: Session, now: datetime | None = None, limit: int = 40, kind: str | None = None) -> list[dict]:
    """Assuntos em alta pelo NOSSO indicador: último valor de cada (fonte, termo) contra a mediana da série anterior.

    Termo novo (sem histórico) entra com momento 'novo'. Nota 0-100 = posição relativa dentro da coleta + momento."""
    now = now or utcnow()
    since = now - timedelta(days=10)
    rows = s.execute(select(ExternalSignal.source, ExternalSignal.key, ExternalSignal.label, ExternalSignal.value,
                            ExternalSignal.taken_at, ExternalSignal.url, ExternalSignal.kind, ExternalSignal.details)
                     .where(ExternalSignal.taken_at >= since).order_by(ExternalSignal.taken_at)).all()
    series: dict[tuple, list] = {}
    for r in rows:
        series.setdefault((r.source, r.key), []).append(r)
    last_by_src = {src: max(r.taken_at for (sc, _), rs in series.items() if sc == src for r in rs)
                   for src in {k[0] for k in series}}
    items = []
    for (src, key), rs in series.items():
        cur = rs[-1]
        if cur.taken_at < last_by_src[src] - timedelta(hours=1):
            continue   # saiu da lista na última coleta
        if kind and cur.kind != kind:
            continue
        prev = [r.value for r in rs[:-1] if r.taken_at < cur.taken_at - timedelta(hours=12)]
        base = statistics.median(prev) if prev else None
        momentum = (cur.value / base) if base else None
        items.append({"source": src, "key": key, "label": cur.label, "value": cur.value, "url": cur.url,
                      "kind": cur.kind, "details": cur.details or {}, "taken_at": cur.taken_at,
                      "baseline": base, "momentum": round(momentum, 2) if momentum else None,
                      "new": base is None, "days_seen": len({r.taken_at.date() for r in rs})})
    # nota: percentil do valor dentro da própria fonte (60%) + momento (40%; termo novo conta como 1,5×)
    for src in {i["source"] for i in items}:
        grp = sorted((i for i in items if i["source"] == src), key=lambda i: i["value"])
        for rank, i in enumerate(grp):
            pct = (rank + 1) / len(grp)
            m = i["momentum"] if i["momentum"] is not None else 1.5
            i["score"] = round(100 * (0.6 * pct + 0.4 * min(1.0, max(0.0, (m - 0.5) / 2.5))), 1)
    # o mesmo termo em várias fontes soma confirmação
    by_key: dict[str, dict] = {}
    for i in items:
        b = by_key.get(i["key"])
        if b is None or i["score"] > b["score"]:
            by_key[i["key"]] = {**i, "sources": sorted({i["source"]} | set((b or {}).get("sources", [])))}
        else:
            b["sources"] = sorted(set(b["sources"]) | {i["source"]})
    out = list(by_key.values())
    for o in out:
        o["score"] = round(min(100.0, o["score"] + 10 * (len(o["sources"]) - 1)), 1)
    out.sort(key=lambda o: -o["score"])
    return out[:limit]


def search_terms(s: Session, n: int = 3, now: datetime | None = None) -> list[str]:
    """Termos externos em alta para usar como BUSCA no YouTube (o YouTube ordena; nada é misturado)."""
    return [o["label"] for o in rising(s, now, limit=n * 3) if o["kind"] != "podcast"][:n]


def last_collected(s: Session) -> datetime | None:
    return s.scalar(select(func.max(ExternalSignal.taken_at)))


def history(s: Session, key: str, days: int = 30) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    rows = s.scalars(select(ExternalSignal).where(ExternalSignal.key == key, ExternalSignal.taken_at >= since)
                     .order_by(ExternalSignal.taken_at)).all()
    return [{"source": r.source, "value": r.value, "taken_at": r.taken_at} for r in rows]


__all__ = ["collect", "rising", "search_terms", "last_collected", "history", "desc"]
