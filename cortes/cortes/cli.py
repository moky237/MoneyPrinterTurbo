"""CLI de operação.  python -m cortes.cli <comando> --help

Nada aqui publica vídeo. Comandos que gastam cota da API dizem isso no help.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from . import jobs as jobq
from . import rights
from .clock import utcnow
from .config import get_settings
from .db import audit, init_db, session_scope
from .models import Channel, Job, License, Source, Video


def _p(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))


def cmd_init(a) -> None:
    init_db()
    print(f"banco pronto: {get_settings().db_url}")


def cmd_channel_add(a) -> None:
    with session_scope() as s:
        ch = Channel(slug=a.slug, name=a.name, niche=a.niche, language=a.language, mode=a.mode,
                     max_publications_per_day=a.max_per_day)
        s.add(ch); s.flush()
        audit(s, "channel.create", "channel", ch.id, actor=a.actor, slug=a.slug, mode=a.mode)
        print(f"canal #{ch.id} criado (modo efetivo: {rights.effective_mode(ch)})")


def cmd_channel_list(a) -> None:
    with session_scope() as s:
        _p([{"id": c.id, "slug": c.slug, "name": c.name, "niche": c.niche, "lang": c.language,
             "mode": c.mode, "effective_mode": rights.effective_mode(c), "paused": c.paused}
            for c in s.scalars(select(Channel))])


def cmd_source_add(a) -> None:
    with session_scope() as s:
        src = Source(platform=a.platform, external_id=a.external_id, name=a.name, creator=a.creator,
                     niche=a.niche, language=a.language, url=a.url, monitored=a.monitor, owned=a.owned)
        s.add(src); s.flush()
        audit(s, "source.create", "source", src.id, actor=a.actor, external_id=a.external_id)
        print(f"fonte #{src.id} criada. Atenção: cadastrar a fonte NÃO autoriza uso; registre uma licença.")


def cmd_source_list(a) -> None:
    with session_scope() as s:
        out = []
        for src in s.scalars(select(Source)):
            active = [l.id for l in src.licenses if l.revoked_at is None]
            out.append({"id": src.id, "platform": src.platform, "external_id": src.external_id, "name": src.name,
                        "monitored": src.monitored, "owned": src.owned, "active_licenses": active})
        _p(out)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_valid_until(txt: str, tz: str = "America/Sao_Paulo") -> datetime:
    """Converte para UTC naive. Só data = fim do dia no fuso local; sem fuso = horário local (São Paulo)."""
    from datetime import time, timezone
    from zoneinfo import ZoneInfo
    txt = txt.strip()
    if len(txt) == 10:
        dt = datetime.combine(datetime.fromisoformat(txt).date(), time(23, 59, 59), ZoneInfo(tz))
    else:
        dt = datetime.fromisoformat(txt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo(tz))
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def cmd_license_add(a) -> None:
    ev_hash = _sha256(a.evidence_file) if a.evidence_file else ""
    with session_scope() as s:
        lic = License(
            source_id=a.source_id, video_external_id=a.video or "", license_type=a.type,
            allow_reuse=a.allow_reuse, allow_monetization=a.allow_monetization,
            allowed_platforms=a.platforms.split(",") if a.platforms else [],
            allowed_channel_ids=[c if c == "*" else int(c) for c in a.channels.split(",")] if a.channels else [],
            edit_restrictions=a.edit_restrictions, max_clip_seconds=a.max_clip_seconds,
            requires_attribution=not a.no_attribution, attribution_text=a.attribution,
            evidence=a.evidence or (str(Path(a.evidence_file).resolve()) if a.evidence_file else ""),
            evidence_sha256=ev_hash, media_origin=a.media_origin, content_id_allowlisted=a.content_id_allowlisted,
            people_consent=a.people_consent, notes=a.notes, created_by=a.actor,
            valid_until=parse_valid_until(a.valid_until) if a.valid_until else None)
        s.add(lic); s.flush()
        audit(s, "license.create", "license", lic.id, actor=a.actor, source_id=a.source_id, type=a.type)
        print(f"licença #{lic.id} registrada")


def cmd_license_revoke(a) -> None:
    with session_scope() as s:
        lic = s.get(License, a.license_id)
        if lic is None:
            sys.exit("licença não encontrada")
        lic.revoked_at, lic.revoked_reason = utcnow(), a.reason
        audit(s, "license.revoke", "license", lic.id, actor=a.actor, reason=a.reason)
        print(f"licença #{lic.id} revogada. Publicações futuras ficam bloqueadas.")


def cmd_rights_check(a) -> None:
    with session_scope() as s:
        v = s.scalar(select(Video).where(Video.external_id == a.video))
        ch = s.scalar(select(Channel).where(Channel.slug == a.channel))
        if not v or not ch:
            sys.exit("vídeo ou canal não encontrado")
        d = rights.check_publication(s, v, ch, a.platform, monetized=not a.not_monetized,
                                     clip_seconds=a.seconds, editorial_value=a.editorial_value)
        _p({"allowed": d.allowed, "reasons": d.reasons, "warnings": d.warnings, "license_id": d.license_id,
            "attribution": d.attribution})


def cmd_discover(a) -> None:
    from .trends import discovery
    from .youtube import YouTubeClient
    with session_scope() as s:
        if a.action == "purge":
            print(discovery.purge_third_party_metrics(s, get_settings().third_party_metrics_ttl_days), "linhas apagadas")
            return
        yt = YouTubeClient(s)
        if a.action == "sources":
            for src in s.scalars(select(Source).where(Source.monitored.is_(True))):
                new = discovery.poll_source(s, yt, src)
                print(f"{src.external_id}: {len(new)} vídeos novos")
        elif a.action == "due":
            _p(discovery.poll_due(s, yt))


def cmd_radar(a) -> None:
    with session_scope() as s:
        q = (select(Video).where(Video.last_trend_score.is_not(None))
             .order_by(Video.last_trend_score.desc()).limit(a.limit))
        _p([{"video": v.external_id, "score": v.last_trend_score, "title": v.title[:80],
             "published_at": v.published_at, "status": v.status} for v in s.scalars(q)])


def cmd_jobs(a) -> None:
    with session_scope() as s:
        q = select(Job).order_by(Job.id.desc()).limit(a.limit)
        if a.status:
            q = q.where(Job.status == a.status)
        _p([{"id": j.id, "kind": j.kind, "status": j.status, "attempts": f"{j.attempts}/{j.max_attempts}",
             "owner": j.lease_owner, "progress": j.progress, "msg": j.progress_msg, "error": j.last_error[-200:]}
            for j in s.scalars(q)])


def cmd_worker(a) -> None:
    from .handlers import HANDLERS
    from .worker import WorkerRunner
    kinds = a.kinds.split(",") if a.kinds else list(HANDLERS)
    r = WorkerRunner({k: HANDLERS[k] for k in kinds}, capabilities=a.caps.split(",") if a.caps else [])
    print(f"worker {r.worker_id} caps={r.capabilities} kinds={kinds}")
    r.run_forever()


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(prog="cortes")
    ap.add_argument("--actor", default="cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db").set_defaults(f=cmd_init)

    p = sub.add_parser("channel-add"); p.set_defaults(f=cmd_channel_add)
    p.add_argument("slug"); p.add_argument("name"); p.add_argument("--niche", default="")
    p.add_argument("--language", default="pt-BR"); p.add_argument("--mode", choices=["manual", "semi", "auto"], default="manual")
    p.add_argument("--max-per-day", type=int, default=2)
    sub.add_parser("channel-list").set_defaults(f=cmd_channel_list)

    p = sub.add_parser("source-add"); p.set_defaults(f=cmd_source_add)
    p.add_argument("external_id"); p.add_argument("--platform", default="youtube"); p.add_argument("--name", default="")
    p.add_argument("--creator", default=""); p.add_argument("--niche", default=""); p.add_argument("--language", default="")
    p.add_argument("--url", default=""); p.add_argument("--monitor", action="store_true"); p.add_argument("--owned", action="store_true")
    sub.add_parser("source-list").set_defaults(f=cmd_source_list)

    p = sub.add_parser("license-add", help="registra evidência de autorização"); p.set_defaults(f=cmd_license_add)
    p.add_argument("source_id", type=int)
    p.add_argument("--type", required=True, choices=sorted(rights.VALID_TYPES)); p.add_argument("--video", default="")
    p.add_argument("--allow-reuse", action="store_true"); p.add_argument("--allow-monetization", action="store_true")
    p.add_argument("--platforms", default="", help="youtube,tiktok,instagram,facebook ou *")
    p.add_argument("--channels", default="", help="ids dos NOSSOS canais autorizados, ou *")
    p.add_argument("--edit-restrictions", default=""); p.add_argument("--max-clip-seconds", type=float)
    p.add_argument("--attribution", default=""); p.add_argument("--no-attribution", action="store_true")
    p.add_argument("--evidence", default="", help="descrição/link da evidência")
    p.add_argument("--evidence-file", default="", help="arquivo da evidência (o hash SHA-256 é guardado)")
    p.add_argument("--media-origin", default=""); p.add_argument("--content-id-allowlisted", action="store_true")
    p.add_argument("--people-consent", action="store_true"); p.add_argument("--valid-until", default="")
    p.add_argument("--notes", default="")

    p = sub.add_parser("license-revoke"); p.set_defaults(f=cmd_license_revoke)
    p.add_argument("license_id", type=int); p.add_argument("--reason", required=True)

    p = sub.add_parser("rights-check"); p.set_defaults(f=cmd_rights_check)
    p.add_argument("video"); p.add_argument("channel"); p.add_argument("platform")
    p.add_argument("--seconds", type=float); p.add_argument("--not-monetized", action="store_true")
    p.add_argument("--editorial-value", action="store_true")

    p = sub.add_parser("discover", help="sources/due gastam cota da YouTube Data API; purge não")
    p.set_defaults(f=cmd_discover); p.add_argument("action", choices=["sources", "due", "purge"])

    p = sub.add_parser("radar"); p.set_defaults(f=cmd_radar); p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("jobs"); p.set_defaults(f=cmd_jobs)
    p.add_argument("--status", default=""); p.add_argument("--limit", type=int, default=30)
    p = sub.add_parser("worker"); p.set_defaults(f=cmd_worker)
    p.add_argument("--caps", default=""); p.add_argument("--kinds", default="")

    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
