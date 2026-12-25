"""API do painel administrativo (FastAPI) + SPA estática em cortes/web/.

Regras desta fase:
- Nada aqui publica vídeo. Aprovar um corte só muda o status e grava auditoria (publicação externa desativada).
- Só escuta em 127.0.0.1 por padrão (ver cli.cmd_panel). Serviços internos não ficam expostos.
- Títulos, descrições e transcrições são dado NÃO confiável: a API devolve como texto e o frontend insere com
  textContent. Há CSP restritiva como segunda barreira.
- Arquivos de mídia só são servidos se o caminho resolvido estiver dentro de get_settings().data_dir.
- Métricas derivadas (Trend Score, assuntos) só aparecem com CORTES_YT_DERIVED_METRICS=1 (ver config.py / docs/13).
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import selectinload
from starlette.middleware.trustedhost import TrustedHostMiddleware

import hmac

from .. import quota
from ..logsafe import redact
from . import auth
from ..clock import utcnow
from ..config import get_settings
from ..db import audit, session_scope
from ..models import (Analysis, AuditEvent, Clip, DiscoveryProfile, Job, License, MediaAsset, Source, Topic,
                      TopicSnapshot, TrendScore, Video, VideoSnapshot, Worker)
from ..trends.language import radar_languages
from ..trends.discovery import derived_enabled, simple_metrics
from ..trends.sources import on_clip_reviewed

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
LOOPBACK_HOSTS = ["127.0.0.1", "localhost", "testserver"]

PUBLICATION_OFF_MSG = ("Nenhuma publicação foi feita: a publicação externa está desativada nesta fase. "
                       "Aprovar só registra a decisão de revisão.")
DERIVED_OFF_MSG = ("Trend Score desligado: sem a emenda de métricas derivadas da YouTube API "
                   "(CORTES_YT_DERIVED_METRICS=0); exibindo dados da API e cálculos simples")
RADAR_SORTS = {"avg_views_per_hour": "média de views/hora desde a publicação",
               "recent_views_per_hour": "views/hora no último intervalo medido",
               "views_gained": "views ganhas desde a medição anterior", "views": "views totais",
               "comments": "comentários", "published": "mais recentes"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")


# Escritas que só o administrador faz (licenças, canais, usuários, publicação, mídia, manutenção).
ADMIN_PATHS = ("/api/licenses", "/api/sources", "/api/channels", "/api/users", "/api/storage", "/api/media/ingest",
               "/api/publications", "/api/alerts", "/api/discover", "/api/trends", "/api/partners/refresh",
               "/api/jobs")
# Sufixos que só o administrador aciona: publicar e análise por IA (gasta a cota gratuita do provedor).
ADMIN_SUFFIXES = ("/publish", "/analyze")


def auth_required() -> bool:
    """Login obrigatório por padrão. CORTES_PANEL_AUTH=0 só é aceito com o painel no loopback (ver cli.cmd_panel)."""
    return os.environ.get("CORTES_PANEL_AUTH", "1") != "0"


def actor_of(request: Request) -> str:
    u = getattr(request.state, "user", None)
    return (u or {}).get("username") or "painel"


# --------------------------------------------------------------------------- utilitários
def iso(dt: datetime | None) -> str | None:
    """Datas do banco são UTC naive; o sufixo Z deixa o navegador converter para o fuso local."""
    return dt.isoformat() + "Z" if dt else None


def video_url(platform: str, external_id: str) -> str | None:
    if platform == "youtube" and external_id:
        return f"https://www.youtube.com/watch?v={external_id}"
    return None


def safe_media_path(raw: str | None) -> Path | None:
    """Caminho resolvido (symlinks e '..' inclusos) se for arquivo DENTRO do data_dir; senão None.

    Impede leitura arbitrária de arquivos (path traversal) mesmo que o banco tenha um caminho malicioso.
    """
    if not raw:
        return None
    try:
        data = get_settings().data_dir.resolve()
        p = Path(raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if not p.is_file() or not p.is_relative_to(data):
        return None
    return p


def _trunc(txt: str | None, n: int) -> str:
    txt = txt or ""
    return txt if len(txt) <= n else txt[:n] + "…"


def _disk(label: str, path: Path) -> dict | None:
    import psutil
    try:
        d = psutil.disk_usage(str(path))
    except OSError:
        return None
    return {"label": label, "path": str(path), "free": d.free, "total": d.total, "used_pct": d.percent}


def clip_dict(c: Clip) -> dict:
    comp, judge, qa, ri = c.components or {}, c.judge or {}, c.qa or {}, c.render_info or {}
    has_render = safe_media_path(c.render_path) is not None
    has_thumb = safe_media_path(c.thumb_path) is not None
    return {
        "id": c.id, "media_id": c.media_id, "analysis_id": c.analysis_id, "status": c.status,
        "title": c.title, "hook": c.hook, "alt_titles": c.alt_titles or [], "topic": c.topic,
        "start_s": c.start_s, "end_s": c.end_s, "duration_s": round(c.end_s - c.start_s, 2),
        "viral_score": c.viral_score, "judge_score": c.judge_score,
        "components": {
            "version": comp.get("version"), "rubric": comp.get("rubric") or {},
            "viral_llm_plus_adj": comp.get("viral_llm_plus_adj"), "adjustment": comp.get("adjustment"),
            "adjustment_reasons": comp.get("adjustment_reasons") or [], "signals": comp.get("signals") or {},
            "risks": comp.get("risks"), "adjusted_by_judge": comp.get("adjusted_by_judge"),
        },
        "judge": {
            "verdict": judge.get("verdict"), "analysis": judge.get("analysis"),
            "makes_sense_alone": judge.get("makes_sense_alone"), "hook_strength": judge.get("hook_strength"),
            "watch_to_end": judge.get("watch_to_end"), "distortion_risk": judge.get("distortion_risk"),
            "start_ok": judge.get("start_ok"), "end_ok": judge.get("end_ok"),
        },
        "rationale": c.rationale, "context_note": c.context_note, "reject_reason": c.reject_reason,
        "duplicate_of": c.duplicate_of,
        "quality_score": c.quality_score, "qa_issues": qa.get("issues") or [],
        "qa_warnings": qa.get("warnings") or [],
        "render": {"timings_s": ri.get("timings_s") or {}, "total_s": ri.get("total_s"), "encoder": ri.get("encoder"),
                   "output_duration_s": ri.get("output_duration_s"), "pauses_removed_s": ri.get("pauses_removed_s"),
                   "rendered_at": ri.get("rendered_at")},
        "has_render": has_render, "has_thumb": has_thumb,
        # ?v= muda a cada render: o navegador não mostra a versão antiga do cache
        "video_url": f"/media/clip/{c.id}/video?v={ri.get('version') or 0}" if has_render else None,
        "thumb_url": f"/media/clip/{c.id}/thumb?v={ri.get('version') or 0}" if has_thumb else None,
        "description": c.description or "", "hashtags": c.hashtags or [], "channel_id": c.channel_id,
        "editorial_value": bool(c.editorial_value),
        "edits": {"dirty": bool((c.edits or {}).get("dirty")), "manual_bounds": bool((c.edits or {}).get("manual_bounds")),
                  "style": (c.edits or {}).get("style"), "caption_fixes": len((c.edits or {}).get("caption_fixes") or [])},
        "caption_style": ri.get("caption_style"), "render_version": ri.get("version"),
        "qa_measured": qa.get("measured") or {},
        "reviewed_by": c.reviewed_by, "reviewed_at": iso(c.reviewed_at), "created_at": iso(c.created_at),
    }


def job_dict(j: Job) -> dict:
    return {"id": j.id, "kind": j.kind, "status": j.status, "priority": j.priority, "attempts": j.attempts,
            "max_attempts": j.max_attempts, "progress": j.progress, "progress_msg": j.progress_msg,
            "last_error": redact(_trunc(j.last_error, 2000)), "requires": j.requires or [], "lease_owner": j.lease_owner,
            "payload": j.payload or {}, "created_at": iso(j.created_at), "updated_at": iso(j.updated_at),
            "run_after": iso(j.run_after), "finished_at": iso(j.finished_at)}


class ReviewIn(BaseModel):
    reason: str = Field(default="", max_length=2000)
    actor: str = Field(default="painel", max_length=100)   # ignorado com login: vale o usuário da sessão
    editorial_value: bool | None = None   # aprovação: o corte tem contribuição editorial própria


# --------------------------------------------------------------------------- app
def create_app(extra_hosts: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="Cortes — painel", version="0.1", docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")
    # Proteção contra DNS rebinding: só aceita Host conhecido.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOOPBACK_HOSTS + list(extra_hosts or []))

    @app.middleware("http")
    async def _security(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            # CSRF: sem CORS liberado, exigir JSON força preflight em requisições de outra origem; e se o navegador
            # mandar Origin, ela precisa ser a do próprio painel.
            ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return JSONResponse({"detail": "Content-Type deve ser application/json"}, status_code=415)
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host", ""):
                return JSONResponse({"detail": "origem não permitida"}, status_code=403)
        path = request.url.path
        if auth_required() and (path.startswith("/api/") or path.startswith("/media/")) \
                and not path.startswith("/api/auth/") and path not in ("/api/docs", "/api/openapi.json"):
            token = request.cookies.get(auth.COOKIE)
            with session_scope() as s:
                found = auth.resolve(s, token)
                if found is None:
                    return JSONResponse({"detail": "faça login"}, status_code=401)
                user, sess = found
                request.state.user = {"id": user.id, "username": user.username, "role": user.role}
                csrf = sess.csrf
            if path.startswith(("/api/users", "/api/audit")) and request.state.user["role"] != "admin":
                return JSONResponse({"detail": "só o administrador vê usuários e auditoria"}, status_code=403)
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), csrf):
                    return JSONResponse({"detail": "token CSRF ausente ou inválido"}, status_code=403)
                need = "admin" if any(path.startswith(p) for p in ADMIN_PATHS) or path.rstrip("/").endswith(ADMIN_SUFFIXES) \
                    else "reviewer"
                if auth.ROLES.get(request.state.user["role"], 0) < auth.ROLES[need]:
                    return JSONResponse({"detail": f"seu papel não permite esta ação (precisa de {need})"},
                                        status_code=403)
        elif not auth_required():
            request.state.user = {"id": 0, "username": "local", "role": "admin"}
        resp = await call_next(request)
        resp.headers.setdefault("Content-Security-Policy", CSP)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    # ------------------------------------------------------------------ visão geral
    @app.get("/api/overview")
    def overview() -> dict:
        import psutil
        st = get_settings()
        now = utcnow()
        with session_scope() as s:
            cnt = lambda q: s.scalar(q) or 0  # noqa: E731
            clips_by_status = dict(s.execute(select(Clip.status, func.count(Clip.id)).group_by(Clip.status)).all())
            jobs_by_status = dict(s.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
            counts = {
                "videos_total": cnt(select(func.count(Video.id))),
                "videos_radar": cnt(select(func.count(Video.id)).where(Video.title != "")),
                "videos_tracking": cnt(select(func.count(Video.id)).where(Video.next_poll_at.is_not(None))),
                "sources_total": cnt(select(func.count(Source.id))),
                "sources_monitored": cnt(select(func.count(Source.id)).where(Source.monitored.is_(True))),
                "sources_auto": cnt(select(func.count(Source.id)).where(Source.discovered_via != "manual")),
                "discovery_profiles": cnt(select(func.count(DiscoveryProfile.id))),
                "discovery_profiles_active": cnt(select(func.count(DiscoveryProfile.id))
                                                 .where(DiscoveryProfile.active.is_(True))),
                "licenses_active": cnt(select(func.count(License.id)).where(License.revoked_at.is_(None))),
                "media_assets": cnt(select(func.count(MediaAsset.id))),
                "clips_total": sum(clips_by_status.values()),
                "topics": cnt(select(func.count(Topic.id))),
            }
            q = []
            for name, b in quota.BUCKETS.items():
                q.append({"bucket": name, "used": quota.used(s, name, now), "limit": quota._limit(b),
                          "reserve_pct": b.reserve_pct, "day": quota.quota_day(b, now), "tz": b.tz})
            from ..llm.router import usage_since
            llm = usage_since(s, now - timedelta(hours=24))
            llm["max_calls_day"] = int(os.environ.get("CORTES_LLM_MAX_CALLS_DAY", "80"))
            llm["max_usd_day"] = float(os.environ.get("CORTES_LLM_MAX_USD_DAY", "2.0"))
            workers = [{"id": w.id, "capabilities": w.capabilities or [], "host": w.host,
                        "last_seen_at": iso(w.last_seen_at), "online": (now - w.last_seen_at) < timedelta(minutes=2)}
                       for w in s.scalars(select(Worker).order_by(desc(Worker.last_seen_at)).limit(20))]
        vm = psutil.virtual_memory()
        disks = [d for d in (_disk("Pasta de dados", st.data_dir),
                             _disk("C:", Path("C:/")) if os.name == "nt" else None) if d]
        return {
            "now": iso(now), "counts": counts, "clips_by_status": clips_by_status, "jobs_by_status": jobs_by_status,
            "quota": q, "llm_24h": llm, "workers": workers,
            "resources": {"cpu_pct": psutil.cpu_percent(interval=0.2), "cpu_count": psutil.cpu_count(),
                          "ram_used": vm.total - vm.available, "ram_total": vm.total, "ram_pct": vm.percent,
                          "disks": disks},
            "derived_metrics": derived_enabled(), "derived_off_msg": None if derived_enabled() else DERIVED_OFF_MSG,
            "publication_enabled": False, "allow_auto_mode": st.allow_auto_mode,
        }

    # ------------------------------------------------------------------ radar
    @app.get("/api/radar")
    def radar(limit: int = Query(50, ge=1, le=500), min_minutes: float = Query(0.0, ge=0),
              all_languages: bool = Query(False), sort: str = Query("avg_views_per_hour")) -> dict:
        now = utcnow()
        derived = derived_enabled()
        with session_scope() as s:
            ok = radar_languages(s)
            hidden = cnt_off = s.scalar(select(func.count(Video.id)).where(Video.status == "off_language")) or 0
            q = (select(Video).where(Video.title != "")
                 .options(selectinload(Video.snapshots), selectinload(Video.source)))
            if not all_languages:
                q = q.where(Video.status != "off_language")
            else:
                hidden = 0
            if min_minutes > 0:
                q = q.where(Video.duration_s >= min_minutes * 60)
            if derived:
                q = q.where(Video.last_trend_score.is_not(None)).order_by(desc(Video.last_trend_score)).limit(limit)
            else:
                q = q.order_by(desc(Video.discovered_at)).limit(3000)
            vids = s.scalars(q).all()
            rows = []
            for v in vids:
                m = simple_metrics(v, now)
                if not derived and "views" not in m:
                    continue
                if "taken_at" in m:
                    m["taken_at"] = iso(m["taken_at"])
                src = v.source
                row = {"id": v.id, "external_id": v.external_id, "platform": v.platform, "title": v.title,
                       "url": video_url(v.platform, v.external_id), "published_at": iso(v.published_at),
                       "duration_s": v.duration_s, "discovered_via": v.discovered_via,
                       "discovered_at": iso(v.discovered_at), "status": v.status,
                       "language": v.language, "language_check": v.language_check,
                       "source": ({"id": src.id, "name": src.name, "monitored": src.monitored,
                                   "discovered_via": src.discovered_via} if src else None),
                       "snapshots": len(v.snapshots), "metrics": m}
                if derived:
                    ts = s.scalar(select(TrendScore).where(TrendScore.video_id == v.id)
                                  .order_by(desc(TrendScore.computed_at)).limit(1))
                    row["trend_score"] = v.last_trend_score
                    row["trend"] = ({"computed_at": iso(ts.computed_at), "version": ts.version,
                                     "components": ts.components or {}} if ts else None)
                rows.append(row)
            if not derived:
                # ordenação por número bruto ou conta simples (permitido pelo guia oficial, R6 itens a/b)
                key = sort if sort in RADAR_SORTS else "avg_views_per_hour"
                if key == "published":
                    rows.sort(key=lambda r: r["published_at"] or "", reverse=True)
                else:
                    rows.sort(key=lambda r: -(r["metrics"].get(key) or 0))
                rows = rows[:limit]
        return {"derived_metrics": derived, "note": None if derived else DERIVED_OFF_MSG, "sort": sort,
                "sorts": RADAR_SORTS,
                "score_label": "métrica própria — não é do YouTube" if derived else None, "videos": rows,
                "languages": sorted(ok), "hidden_off_language": hidden, "off_language_total": cnt_off}

    @app.get("/api/videos/{video_id}/snapshots")
    def video_snapshots(video_id: int) -> dict:
        with session_scope() as s:
            v = s.get(Video, video_id)
            if v is None:
                raise HTTPException(404, "vídeo não encontrado")
            snaps = s.scalars(select(VideoSnapshot).where(VideoSnapshot.video_id == v.id)
                              .order_by(VideoSnapshot.taken_at)).all()
            return {"video": {"id": v.id, "title": v.title, "published_at": iso(v.published_at),
                              "url": video_url(v.platform, v.external_id)},
                    "snapshots": [{"taken_at": iso(x.taken_at), "views": x.views, "likes": x.likes,
                                   "comments": x.comments} for x in snaps]}

    # ------------------------------------------------------------------ fontes
    @app.get("/api/sources")
    def sources(monitored: bool | None = None, limit: int = Query(500, ge=1, le=5000)) -> dict:
        with session_scope() as s:
            q = select(Source)
            if monitored is not None:
                q = q.where(Source.monitored.is_(monitored))
            q = q.order_by(desc(Source.monitored), Source.candidate_score.is_(None), desc(Source.candidate_score),
                           Source.id).limit(limit)
            rows = s.scalars(q).all()
            ids = [r.id for r in rows]
            lic = dict(s.execute(select(License.source_id, func.count(License.id))
                                 .where(License.source_id.in_(ids)).group_by(License.source_id)).all()) if ids else {}
            lic_open = dict(s.execute(select(License.source_id, func.count(License.id))
                                      .where(License.source_id.in_(ids), License.revoked_at.is_(None))
                                      .group_by(License.source_id)).all()) if ids else {}
            nvid = dict(s.execute(select(Video.source_id, func.count(Video.id))
                                  .where(Video.source_id.in_(ids)).group_by(Video.source_id)).all()) if ids else {}
            profiles = {p.id: p.name for p in s.scalars(select(DiscoveryProfile))}
            out = [{"id": r.id, "platform": r.platform, "external_id": r.external_id, "name": r.name,
                    "niche": r.niche, "language": r.language,
                    "url": r.url or (f"https://www.youtube.com/channel/{r.external_id}" if r.platform == "youtube" else ""),
                    "monitored": r.monitored, "discovered_via": r.discovered_via, "owned": r.owned,
                    "candidate_score": r.candidate_score, "monitor_reason": r.monitor_reason,
                    "profile": r.profile or {}, "profiled_at": iso(r.profiled_at),
                    "discovery_profile": profiles.get(r.discovery_profile_id) if r.discovery_profile_id else None,
                    "videos": nvid.get(r.id, 0),
                    # Só presença de registros de licença; a decisão de direitos é de rights.check_* na hora de usar.
                    "license_rows": lic.get(r.id, 0), "has_license": lic_open.get(r.id, 0) > 0,
                    "created_at": iso(r.created_at)} for r in rows]
        return {"sources": out,
                "note": "Licença = existe registro não revogado. A autorização efetiva é verificada pela trava de "
                        "direitos no momento de produzir/publicar."}

    # ------------------------------------------------------------------ assuntos
    @app.get("/api/topics")
    def topics(limit: int = Query(50, ge=1, le=500)) -> dict:
        if not derived_enabled():
            return {"derived_metrics": False, "note": DERIVED_OFF_MSG, "topics": []}
        with session_scope() as s:
            rows = s.scalars(select(Topic).where(Topic.last_score.is_not(None))
                             .order_by(desc(Topic.last_score)).limit(limit)).all()
            out = []
            for t in rows:
                snap = s.scalar(select(TopicSnapshot).where(TopicSnapshot.topic_id == t.id)
                                .order_by(desc(TopicSnapshot.taken_at)).limit(1))
                out.append({"id": t.id, "label": t.label, "key": t.key, "kind": t.kind, "language": t.language,
                            "score": t.last_score, "first_seen_at": iso(t.first_seen_at),
                            "last_seen_at": iso(t.last_seen_at),
                            "snapshot": ({"taken_at": iso(snap.taken_at), "videos": snap.videos,
                                          "channels": snap.channels, "momentum": snap.momentum, "score": snap.score,
                                          "details": snap.details or {}} if snap else None)})
        return {"derived_metrics": True, "note": None, "score_label": "métrica própria — não é do YouTube",
                "topics": out}

    # ------------------------------------------------------------------ mídia
    def _media_dict(m: MediaAsset, src_name: str | None, clip_counts: dict) -> dict:
        info = m.info or {}
        return {"id": m.id, "title": m.title, "original_name": m.original_name, "origin": m.origin,
                "source_id": m.source_id, "source": src_name, "license_id": m.license_id, "video_id": m.video_id,
                "language": m.language, "duration_s": m.duration_s, "width": m.width, "height": m.height,
                "fps": m.fps, "has_audio": m.has_audio, "size_bytes": m.size_bytes, "status": m.status,
                "attribution": info.get("attribution"), "clips": clip_counts, "created_at": iso(m.created_at)}

    def _clip_counts(s, media_ids: list[int]) -> dict[int, dict]:
        out: dict[int, dict] = {}
        if not media_ids:
            return out
        for mid, st, n in s.execute(select(Clip.media_id, Clip.status, func.count(Clip.id))
                                    .where(Clip.media_id.in_(media_ids)).group_by(Clip.media_id, Clip.status)):
            out.setdefault(mid, {})[st] = n
        return out

    @app.get("/api/media")
    def media_list() -> dict:
        with session_scope() as s:
            rows = s.scalars(select(MediaAsset).order_by(desc(MediaAsset.id)).limit(500)).all()
            names = {x.id: x.name for x in s.scalars(select(Source).where(
                Source.id.in_([r.source_id for r in rows if r.source_id])))}
            cc = _clip_counts(s, [r.id for r in rows])
            return {"media": [_media_dict(r, names.get(r.source_id), cc.get(r.id, {})) for r in rows]}

    @app.get("/api/media/{media_id}")
    def media_detail(media_id: int) -> dict:
        with session_scope() as s:
            m = s.get(MediaAsset, media_id)
            if m is None:
                raise HTTPException(404, "mídia não encontrada")
            src = s.get(Source, m.source_id) if m.source_id else None
            analyses = []
            for a in s.scalars(select(Analysis).where(Analysis.media_id == m.id).order_by(desc(Analysis.id))):
                vm = a.video_map or {}
                analyses.append({"id": a.id, "provider": a.provider, "version": a.version,
                                 "created_at": iso(a.created_at), "stats": a.stats or {},
                                 "summary": vm.get("summary"), "format": vm.get("format"),
                                 "language": vm.get("language"), "participants": vm.get("participants") or [],
                                 "chapters": vm.get("chapters") or [],
                                 "prompt_injection_detected": vm.get("prompt_injection_detected")})
            clips = s.scalars(select(Clip).where(Clip.media_id == m.id).order_by(desc(Clip.viral_score))).all()
            return {**_media_dict(m, src.name if src else None, _clip_counts(s, [m.id]).get(m.id, {})),
                    "analyses": analyses, "clip_list": [clip_dict(c) for c in clips]}

    # ------------------------------------------------------------------ cortes
    @app.get("/api/clips")
    def clips(status: str = "", media_id: int | None = None, include_superseded: bool = False,
              limit: int = Query(200, ge=1, le=1000)) -> dict:
        with session_scope() as s:
            q = select(Clip)
            wanted = [x.strip() for x in status.split(",") if x.strip()]
            if wanted:
                q = q.where(Clip.status.in_(wanted))
            elif not include_superseded:
                q = q.where(Clip.status != "superseded")
            if media_id is not None:
                q = q.where(Clip.media_id == media_id)
            rows = s.scalars(q.order_by(desc(Clip.viral_score), desc(Clip.id)).limit(limit)).all()
            return {"publication_enabled": False, "clips": [clip_dict(c) for c in rows]}

    def _review(request: Request, clip_id: int, body: ReviewIn, new_status: str) -> dict:
        actor = actor_of(request) if auth_required() else (body.actor.strip() or "painel")
        reason = body.reason.strip()
        if new_status == "rejected" and not reason:
            raise HTTPException(422, "informe o motivo da rejeição")
        with session_scope() as s:
            c = s.get(Clip, clip_id)
            if c is None:
                raise HTTPException(404, "corte não encontrado")
            if c.status == "superseded":
                raise HTTPException(409, "corte substituído por uma versão mais nova; revise a versão atual")
            prev = c.status
            if prev != new_status:
                # aprendizado por fonte: só conta na mudança de status (clicar de novo não infla a nota)
                asset = s.get(MediaAsset, c.media_id) if c.media_id else None
                on_clip_reviewed(s, asset.source_id if asset else None, approved=new_status == "approved")
            if (c.edits or {}).get("dirty") and new_status == "approved":
                raise HTTPException(409, "o corte mudou depois do último render: renderize antes de aprovar")
            c.status = new_status
            c.reviewed_by, c.reviewed_at = actor, utcnow()
            if new_status == "approved" and body.editorial_value is not None:
                c.editorial_value = bool(body.editorial_value)
            c.reject_reason = reason if new_status == "rejected" else ""
            audit(s, f"clip.{'approved' if new_status == 'approved' else 'rejected'}", entity_type="clip",
                  entity_id=c.id, actor=actor, previous_status=prev, reason=reason, via="painel",
                  published=False)
            s.flush()
            out = clip_dict(c)
        return out

    @app.post("/api/clips/{clip_id}/approve")
    def approve(request: Request, clip_id: int, body: ReviewIn) -> dict:
        clip = _review(request, clip_id, body, "approved")
        return {"ok": True, "published": False, "message": "Corte aprovado. " + PUBLICATION_OFF_MSG, "clip": clip}

    @app.post("/api/clips/{clip_id}/reject")
    def reject(request: Request, clip_id: int, body: ReviewIn) -> dict:
        clip = _review(request, clip_id, body, "rejected")
        return {"ok": True, "published": False, "message": "Corte rejeitado.", "clip": clip}

    @app.get("/api/clips/{clip_id}/audit")
    def clip_audit(clip_id: int) -> dict:
        with session_scope() as s:
            ev = s.scalars(select(AuditEvent).where(AuditEvent.entity_type == "clip",
                                                    AuditEvent.entity_id == str(clip_id))
                           .order_by(desc(AuditEvent.at)).limit(100)).all()
            return {"events": [{"at": iso(e.at), "actor": e.actor, "action": e.action, "details": e.details or {}}
                               for e in ev]}

    # ------------------------------------------------------------------ tarefas
    @app.get("/api/jobs")
    def jobs(status: str = "", limit: int = Query(100, ge=1, le=1000)) -> dict:
        with session_scope() as s:
            q = select(Job)
            wanted = [x.strip() for x in status.split(",") if x.strip()]
            if wanted:
                q = q.where(Job.status.in_(wanted))
            rows = s.scalars(q.order_by(desc(Job.id)).limit(limit)).all()
            by_status = dict(s.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
            return {"by_status": by_status, "jobs": [job_dict(j) for j in rows]}

    # ------------------------------------------------------------------ arquivos de mídia
    def _clip_file(clip_id: int, attr: str, media_type: str) -> FileResponse:
        with session_scope() as s:
            c = s.get(Clip, clip_id)
            raw = getattr(c, attr) if c else ""
        p = safe_media_path(raw)
        if p is None:  # inexistente, fora do data_dir ou não é arquivo: mesmo 404 (não revela o motivo)
            raise HTTPException(404, "arquivo não encontrado")
        return FileResponse(p, media_type=media_type, headers={"Cache-Control": "private, max-age=60"})

    @app.get("/media/clip/{clip_id}/video")
    def clip_video(clip_id: int) -> FileResponse:
        return _clip_file(clip_id, "render_path", "video/mp4")

    @app.get("/media/clip/{clip_id}/thumb")
    def clip_thumb(clip_id: int) -> FileResponse:
        with session_scope() as s:
            c = s.get(Clip, clip_id)
            raw = c.thumb_path if c else ""
        ext = Path(raw or "").suffix.lower()
        mt = {".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
        return _clip_file(clip_id, "thumb_path", mt)

    from .ops import router as ops_router
    app.include_router(ops_router)

    # ------------------------------------------------------------------ SPA
    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    return app
