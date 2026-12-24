"""Cliente mínimo da YouTube Data API v3 (somente leitura, chave de API) com reserva de cota.

Estratégia barata (docs/03-TREND-DISCOVERY.md):
  channels.list (contentDetails)  -> playlist de uploads, 1 vez por fonte (fica salva em Source)
  playlistItems.list              -> vídeos novos de cada fonte, 1 unidade
  videos.list (até 50 ids)        -> métricas em lote, 1 unidade por 50 vídeos
  search.list                     -> só para descobrir canais novos; tratado como caro (100)
Este módulo NÃO baixa vídeos: baixar do YouTube é vedado pelos Termos/Developer Policies.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from . import quota

API = "https://www.googleapis.com/youtube/v3"
BUCKET = "youtube.data.default"
# Custo conservador. A pesquisa (R2) indica que desde 2026-06 search.list tem balde próprio de 1 unidade;
# até isso ser conferido no console do projeto, contamos 100 no balde geral.
COSTS = {"channels.list": 1, "playlistItems.list": 1, "videos.list": 1, "search.list": 100}


class YouTubeError(RuntimeError):
    def __init__(self, status: int, reason: str, message: str):
        super().__init__(f"YouTube API {status} {reason}: {message}")
        self.status, self.reason = status, reason

    @property
    def retryable(self) -> bool:
        return self.status >= 500 or self.reason in {"rateLimitExceeded", "backendError"}


def parse_duration(iso: str | None) -> float | None:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return float(((d * 24 + h) * 60 + mi) * 60 + s)


def parse_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)


class YouTubeClient:
    def __init__(self, session: Session, api_key: str | None = None, http: httpx.Client | None = None):
        self.s = session
        self.api_key = api_key or os.environ.get("CORTES_YOUTUBE_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("defina CORTES_YOUTUBE_API_KEY (chave da YouTube Data API v3)")
        self.http = http or httpx.Client(timeout=httpx.Timeout(20.0, connect=10.0))

    def _get(self, method: str, path: str, params: dict) -> dict:
        quota.reserve(self.s, BUCKET, COSTS[method])  # reserva antes; se não couber, nem chama
        r = self.http.get(f"{API}/{path}", params={**params, "key": self.api_key})
        if r.status_code != 200:
            try:
                err = r.json()["error"]
                reason = (err.get("errors") or [{}])[0].get("reason", "")
                raise YouTubeError(r.status_code, reason, err.get("message", ""))
            except (ValueError, KeyError):
                raise YouTubeError(r.status_code, "", r.text[:300]) from None
        return r.json()

    def uploads_playlist(self, channel_id: str) -> str | None:
        data = self._get("channels.list", "channels", {"part": "contentDetails", "id": channel_id})
        items = data.get("items") or []
        return items[0]["contentDetails"]["relatedPlaylists"]["uploads"] if items else None

    def recent_uploads(self, playlist_id: str, max_results: int = 25) -> list[dict]:
        data = self._get("playlistItems.list", "playlistItems",
                         {"part": "contentDetails", "playlistId": playlist_id, "maxResults": min(max_results, 50)})
        return [{"video_id": it["contentDetails"]["videoId"],
                 "published_at": parse_time(it["contentDetails"].get("videoPublishedAt"))}
                for it in data.get("items") or []]

    def videos(self, ids: list[str]) -> list[dict]:
        if not ids:
            return []
        if len(ids) > 50:
            raise ValueError("videos.list aceita no máximo 50 ids por chamada")
        data = self._get("videos.list", "videos",
                         {"part": "snippet,statistics,contentDetails", "id": ",".join(ids), "maxResults": 50})
        out = []
        for it in data.get("items") or []:
            st, sn = it.get("statistics", {}), it.get("snippet", {})
            out.append({
                "video_id": it["id"],
                "channel_id": sn.get("channelId", ""),
                "title": sn.get("title", ""),
                "published_at": parse_time(sn.get("publishedAt")),
                "tags": sn.get("tags", [])[:30],
                "language": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "",
                "duration_s": parse_duration(it.get("contentDetails", {}).get("duration")),
                # likes/comentários podem estar ocultos pelo dono: None, não zero
                "views": int(st["viewCount"]) if "viewCount" in st else None,
                "likes": int(st["likeCount"]) if "likeCount" in st else None,
                "comments": int(st["commentCount"]) if "commentCount" in st else None,
            })
        return out

    def search_channels(self, query: str, region: str = "BR", language: str = "pt", max_results: int = 25) -> list[dict]:
        data = self._get("search.list", "search", {"part": "snippet", "q": query, "type": "channel",
                                                    "regionCode": region, "relevanceLanguage": language,
                                                    "maxResults": min(max_results, 50)})
        return [{"channel_id": it["id"]["channelId"], "title": it["snippet"].get("title", ""),
                 "description": it["snippet"].get("description", "")} for it in data.get("items") or []]
