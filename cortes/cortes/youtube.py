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
# Custos por chamada e balde (ver quota.BUCKETS). videos.batchGetStats conferido com a chave real em 2026-12-24.
COSTS = {"channels.list": 1, "playlistItems.list": 1, "videos.list": 1, "search.list": 1,
         "videos.batchGetStats": 1, "channelSections.list": 1}
BUCKET_OF = {"search.list": "youtube.search", "videos.batchGetStats": "youtube.stats"}


class YouTubeError(RuntimeError):
    def __init__(self, status: int, reason: str, message: str):
        super().__init__(f"YouTube API {status} {reason}: {message}")
        self.status, self.reason = status, reason

    @property
    def retryable(self) -> bool:
        return self.status >= 500 or self.reason in {"rateLimitExceeded", "backendError"}


def parse_duration(iso: str | None) -> float | None:
    """ISO 8601 (videos.list: "PT22M43S") ou segundos (batchGetStats: "1363s")."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)s", iso or "")
    if m:
        return float(m.group(1))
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
        quota.reserve(self.s, BUCKET_OF.get(method, BUCKET), COSTS[method])  # reserva antes; se não couber, nem chama
        # chave no cabeçalho, nunca na URL: URLs vão para logs (o httpx registra cada requisição em INFO)
        r = self.http.get(f"{API}/{path}", params=params, headers={"x-goog-api-key": self.api_key})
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

    @staticmethod
    def _parse_video(it: dict) -> dict:
        st, sn, cd = it.get("statistics", {}), it.get("snippet", {}), it.get("contentDetails", {})
        return {
            "video_id": it["id"],
            "channel_id": sn.get("channelId", ""),
            "channel_title": sn.get("channelTitle", ""),
            "title": sn.get("title"),          # None no batchGetStats (não traz título)
            "published_at": parse_time(sn.get("publishedAt") or sn.get("publishTime")),
            "tags": (sn.get("tags") or [])[:30],
            "category_id": sn.get("categoryId", ""),
            "language": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "",
            "duration_s": parse_duration(cd.get("duration")),
            # likes/comentários podem estar ocultos pelo dono: None, não zero
            "views": int(st["viewCount"]) if "viewCount" in st else None,
            "likes": int(st["likeCount"]) if "likeCount" in st else None,
            "comments": int(st["commentCount"]) if "commentCount" in st else None,
        }

    def videos(self, ids: list[str]) -> list[dict]:
        """Metadados completos (título, tags, categoria) + métricas. Balde geral, 1 unidade por 50 ids."""
        if not ids:
            return []
        if len(ids) > 50:
            raise ValueError("videos.list aceita no máximo 50 ids por chamada")
        data = self._get("videos.list", "videos",
                         {"part": "snippet,statistics,contentDetails", "id": ",".join(ids), "maxResults": 50})
        return [self._parse_video(it) for it in data.get("items") or []]

    def batch_stats(self, ids: list[str]) -> list[dict]:
        """Só métricas + data + duração, no balde próprio (youtube.stats): use para snapshots recorrentes."""
        if not ids:
            return []
        if len(ids) > 50:
            raise ValueError("videos.batchGetStats aceita no máximo 50 ids por chamada")
        data = self._get("videos.batchGetStats", "videos:batchGetStats",
                         {"part": "snippet,statistics,contentDetails", "id": ",".join(ids)})
        return [self._parse_video(it) for it in data.get("items") or []]

    def most_popular(self, region: str = "BR", category_id: str | None = None, max_results: int = 50) -> list[dict]:
        """Chart mostPopular (1 unidade). Desde 2025-07 vem dos charts de música/filmes/games: sinal auxiliar."""
        params = {"part": "snippet,statistics,contentDetails", "chart": "mostPopular", "regionCode": region,
                  "maxResults": min(max_results, 50)}
        if category_id:
            params["videoCategoryId"] = category_id
        try:
            data = self._get("videos.list", "videos", params)
        except YouTubeError as e:
            if e.status in (400, 404):  # categoria sem chart nessa região
                return []
            raise
        return [self._parse_video(it) for it in data.get("items") or []]

    def search_videos(self, query: str, published_after: datetime, region: str = "BR", language: str = "pt",
                      order: str = "viewCount", max_results: int = 50) -> list[dict]:
        """Vídeos recentes por palavra-chave (balde youtube.search, ~100/dia: o recurso mais escasso)."""
        pa = published_after.replace(microsecond=0).isoformat() + "Z"
        data = self._get("search.list", "search", {"part": "snippet", "q": query, "type": "video",
                                                    "order": order, "publishedAfter": pa, "regionCode": region,
                                                    "relevanceLanguage": language, "safeSearch": "none",
                                                    "maxResults": min(max_results, 50)})
        return [{"video_id": it["id"]["videoId"], "channel_id": it["snippet"].get("channelId", ""),
                 "channel_title": it["snippet"].get("channelTitle", ""), "title": it["snippet"].get("title", ""),
                 "published_at": parse_time(it["snippet"].get("publishedAt"))}
                for it in data.get("items") or [] if it.get("id", {}).get("videoId")]

    def channels(self, ids: list[str]) -> list[dict]:
        """Perfil de até 50 canais por 1 unidade: inscritos, views, nº de vídeos, playlist de uploads."""
        if not ids:
            return []
        if len(ids) > 50:
            raise ValueError("channels.list aceita no máximo 50 ids por chamada")
        data = self._get("channels.list", "channels", {"part": "snippet,statistics,contentDetails",
                                                        "id": ",".join(ids), "maxResults": 50})
        out = []
        for it in data.get("items") or []:
            st, sn = it.get("statistics", {}), it.get("snippet", {})
            out.append({
                "channel_id": it["id"], "title": sn.get("title", ""), "country": sn.get("country", ""),
                "custom_url": sn.get("customUrl", ""), "description": (sn.get("description") or "")[:500],
                "published_at": parse_time(sn.get("publishedAt")),
                "subscribers": None if st.get("hiddenSubscriberCount") or "subscriberCount" not in st
                else int(st["subscriberCount"]),
                "views": int(st["viewCount"]) if "viewCount" in st else None,
                "video_count": int(st["videoCount"]) if "videoCount" in st else None,
                "uploads_playlist": it.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""),
            })
        return out

    def featured_channels(self, channel_id: str) -> list[str]:
        """Canais que este canal destaca (channelSections do tipo multipleChannels). 1 unidade."""
        data = self._get("channelSections.list", "channelSections", {"part": "snippet,contentDetails",
                                                                      "channelId": channel_id})
        out: list[str] = []
        for it in data.get("items") or []:
            for ch in (it.get("contentDetails") or {}).get("channels") or []:
                if ch != channel_id and ch not in out:
                    out.append(ch)
        return out[:50]

    def search_channels(self, query: str, region: str = "BR", language: str = "pt", max_results: int = 25) -> list[dict]:
        data = self._get("search.list", "search", {"part": "snippet", "q": query, "type": "channel",
                                                    "regionCode": region, "relevanceLanguage": language,
                                                    "maxResults": min(max_results, 50)})
        return [{"channel_id": it["id"]["channelId"], "title": it["snippet"].get("title", ""),
                 "description": it["snippet"].get("description", "")} for it in data.get("items") or []]
