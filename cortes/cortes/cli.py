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

from sqlalchemy import func, select

from . import jobs as jobq
from . import rights
from .clock import utcnow
from .config import get_settings
from .db import audit, init_db, session_scope
from .models import Channel, DiscoveryProfile, Job, License, Source, Topic, TopicSnapshot, Video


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
            allow_external_ai=a.allow_external_ai,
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
        if a.action == "lang":   # sem API: refaz a decisão de idioma dos vídeos guardados
            _p(discovery.reclassify_languages(s))
            return
        yt = YouTubeClient(s)
        if a.action == "sources":
            for src in s.scalars(select(Source).where(Source.monitored.is_(True))):
                new = discovery.poll_source(s, yt, src)
                print(f"{src.external_id}: {len(new)} vídeos novos")
        elif a.action == "due":
            _p(discovery.poll_due(s, yt))
        elif a.action == "auto":
            from .trends import autodiscover, topics
            for prof in s.scalars(select(DiscoveryProfile).where(DiscoveryProfile.active.is_(True))).all():
                print(prof.name, json.dumps(autodiscover.run_profile(s, yt, prof), ensure_ascii=False))
            print("assuntos:", len(topics.update_topics(s)))


def cmd_profile_add(a) -> None:
    with session_scope() as s:
        p = s.scalar(select(DiscoveryProfile).where(DiscoveryProfile.name == a.name)) or DiscoveryProfile(name=a.name)
        p.niche = a.niche
        p.keywords = [k.strip() for k in a.keywords.split(",") if k.strip()]
        p.negative_keywords = [k.strip() for k in a.negative.split(",") if k.strip()]
        p.region, p.language = a.region, a.language
        p.trending_categories = [c.strip() for c in a.categories.split(",") if c.strip()]
        p.searches_per_run, p.max_monitored_sources = a.searches_per_run, a.max_monitored
        s.add(p)
        s.flush()
        audit(s, "profile.upsert", actor=a.actor, entity_type="discovery_profile", entity_id=str(p.id))
        print(f"perfil {p.id} {p.name}: {len(p.keywords)} palavras-chave")


def cmd_profile_list(a) -> None:
    with session_scope() as s:
        _p([{"id": p.id, "name": p.name, "niche": p.niche, "keywords": p.keywords, "region": p.region,
             "active": p.active, "last": (p.state or {}).get("last_stats")} for p in s.scalars(select(DiscoveryProfile))])


def cmd_topics(a) -> None:
    from .trends import topics
    with session_scope() as s:
        if a.refresh:
            topics.update_topics(s)
        rows = s.scalars(select(Topic).where(Topic.last_score.is_not(None))
                         .order_by(Topic.last_score.desc()).limit(a.limit)).all()
        out = []
        for t in rows:
            snap = s.scalar(select(TopicSnapshot).where(TopicSnapshot.topic_id == t.id)
                            .order_by(TopicSnapshot.taken_at.desc()).limit(1))
            out.append({"topic": t.label, "kind": t.kind, "score": t.last_score,
                        "videos": snap.videos if snap else None, "channels": snap.channels if snap else None,
                        "early": (snap.details or {}).get("early") if snap else None})
        _p(out)


def cmd_ingest(a) -> None:
    from .media.ingest import ingest_file
    with session_scope() as s:
        m = ingest_file(s, a.path, source_id=a.source_id, video_external_id=a.video, title=a.title,
                        language=a.language, in_place=a.in_place, actor=a.actor)
        _p({"media_id": m.id, "sha256": m.sha256[:16], "duration_s": m.duration_s, "size": f"{m.width}x{m.height}",
            "fps": m.fps, "origin": m.origin, "license_id": m.license_id, "path": m.path})


def cmd_transcribe(a) -> None:
    import time as _t
    from .models import MediaAsset
    from .transcribe.whisper import WhisperConfig, transcribe_asset
    with session_scope() as s:
        m = s.get(MediaAsset, a.media_id)
        t0 = _t.perf_counter()
        last = [0.0]

        def prog(p, msg):
            if _t.perf_counter() - last[0] > 30:
                print(f"{p:.0%} {msg}", flush=True); last[0] = _t.perf_counter()
        tr = transcribe_asset(s, m, WhisperConfig(size=a.model), progress=prog)
        _p({"transcript_id": tr.id, "model": tr.model, "language": tr.language, "words": tr.words,
            "seconds": tr.seconds, "rtf": tr.rtf, "wall_s": round(_t.perf_counter() - t0, 1), "path": tr.path})


def cmd_analyze(a) -> None:
    import time as _t
    from .llm import get_router
    from .llm.router import usage_since
    from .models import Clip, MediaAsset, Transcript
    from .selection.pipeline import SelectionConfig, select_clips
    with session_scope() as s:
        m = s.get(MediaAsset, a.media_id)
        tr = s.scalar(select(Transcript).where(Transcript.media_id == m.id).order_by(Transcript.id))
        since = utcnow()
        t0 = _t.perf_counter()
        an = select_clips(s, m, tr, get_router(s), SelectionConfig(min_s=a.min_s, max_s=a.max_s),
                          progress=lambda p, msg: print(f"{p:.0%} {msg}", flush=True))
        clips = s.scalars(select(Clip).where(Clip.analysis_id == an.id).order_by(Clip.viral_score.desc())).all()
        _p({"analysis_id": an.id, "wall_s": round(_t.perf_counter() - t0, 1), "stats": {k: v for k, v in an.stats.items()
            if k != "rejected_by_code"}, "rejected_by_code": an.stats.get("rejected_by_code"),
            "llm": usage_since(s, since),
            "clips": [{"id": c.id, "status": c.status, "final": c.viral_score, "judge": c.judge_score,
                       "t": f"{c.start_s:.1f}-{c.end_s:.1f}", "dur": round(c.end_s - c.start_s, 1), "title": c.title,
                       "hook": c.hook, "verdict": c.judge.get("verdict"), "why": c.reject_reason} for c in clips]})


def cmd_render(a) -> None:
    import threading
    import time as _t
    import psutil
    from .edit.produce import produce_clip
    from .models import Clip
    proc, peak = psutil.Process(), [0]

    def watch():
        while True:
            rss = proc.memory_info().rss + sum(c.memory_info().rss for c in proc.children(recursive=True))
            peak[0] = max(peak[0], rss); _t.sleep(0.5)
    threading.Thread(target=watch, daemon=True).start()
    with session_scope() as s:
        ids = [int(x) for x in a.clip_ids.split(",")] if a.clip_ids else [
            c.id for c in s.scalars(select(Clip).where(Clip.media_id == a.media, Clip.status == "selected")
                                    .order_by(Clip.viral_score.desc()))]
        for cid in ids:
            c = produce_clip(s, s.get(Clip, cid), refine_model=None if a.no_refine else a.refine,
                             remove_pauses=not a.keep_pauses, layout_mode=a.layout)
            _p({"clip": c.id, "title": c.title, "quality": c.quality_score, "issues": c.qa.get("issues"),
                "file": c.qa.get("file"), "measured": c.qa.get("measured"), "timings_s": c.render_info["timings_s"],
                "total_s": c.render_info["total_s"], "encoder": c.render_info["encoder"],
                "layouts": c.render_info["layouts"], "pauses_removed_s": c.render_info["pauses_removed_s"],
                "refine": c.render_info["refine_model"], "path": c.render_path})
    print(f"PICO_RSS_MB_PROCESSO_E_FILHOS={peak[0] / 2**20:.0f}")


def cmd_tick(a) -> None:
    """Enfileira as tarefas periódicas com chave idempotente por janela (chamar via Agendador do Windows)."""
    from .trends.periodic import enqueue_periodic
    with session_scope() as s:
        _p(enqueue_periodic(s))


def cmd_radar(a) -> None:
    from .trends.discovery import derived_enabled, simple_metrics
    if not derived_enabled():
        # sem a emenda de métricas derivadas: só dados da API e cálculos simples (views/hora, views ganhas)
        with session_scope() as s:
            now = utcnow()
            vids = s.scalars(select(Video).where(Video.title != "").order_by(Video.discovered_at.desc()).limit(500)).all()
            rows = [{"video": v.external_id, "title": v.title[:70], "published_at": v.published_at,
                     "duration_min": round((v.duration_s or 0) / 60, 1), **simple_metrics(v, now)} for v in vids]
            rows = [r for r in rows if "views" in r and r["duration_min"] >= a.min_minutes]
            rows.sort(key=lambda r: -(r.get("avg_views_per_hour") or 0))
            print("# dados da YouTube Data API (cálculos simples; Trend Score desligado: CORTES_YT_DERIVED_METRICS=0)")
            _p(rows[:a.limit])
        return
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
    if a.drain:
        # agendador: processa o que está vencido e sai. Trava de instância única: dois disparos seguidos do
        # Agendador não rodam dois workers de mídia ao mesmo tempo (o lease da fila já impede tarefa duplicada).
        from .singleton import SingleInstance
        with SingleInstance("worker-drain") as got:
            if not got:
                print("outro worker --drain já está rodando; saindo")
                return
            n = 0
            r._register()
            while n < a.max_jobs and r.run_once():
                n += 1
            print(f"worker {r.worker_id}: {n} tarefa(s) processada(s)")
        return
    print(f"worker {r.worker_id} caps={r.capabilities} kinds={kinds}")
    r.run_forever()


def cmd_user_add(a) -> None:
    """Cria usuário do painel pelo terminal (recuperação de acesso). A senha é pedida sem eco."""
    import getpass
    from .api.auth import create_user
    pw = getpass.getpass("senha: ")
    with session_scope() as s:
        u = create_user(s, a.username, pw, a.role)
        audit(s, "user.created", entity_type="user", entity_id=u.id, actor=a.actor, role=u.role, via="cli")
    print(f"usuário {a.username} ({a.role}) criado")


def cmd_schedule_plan(a) -> None:
    """Valida o agendamento ANTES de ligar: execuções por dia, cota estimada por balde com os números reais do banco,
    concorrência e o que acontece em falha. Não chama nenhuma API."""
    import math
    from . import quota
    from .models import DiscoveryProfile, Source, Video
    from .trends.periodic import PER_PLATFORM, PERIODIC, PLATFORMS
    with session_scope() as s:
        tracked = s.scalar(select(func.count(Video.id)).where(Video.next_poll_at.is_not(None))) or 0
        monitored = s.scalar(select(func.count(Source.id)).where(Source.monitored.is_(True))) or 0
        profs = s.scalars(select(DiscoveryProfile).where(DiscoveryProfile.active.is_(True))).all()
        now = utcnow()
        used = {b: quota.used(s, b, now) for b in quota.BUCKETS}
    runs = {k: 1440 // m for k, (m, _) in PERIODIC.items()}
    # estimativas por execução (pior caso, com os números atuais do banco)
    est = {"youtube.stats": runs["discover.due"] * math.ceil(tracked / 50),
           "youtube.data.default": runs["discover.sources"] * monitored * 1
           + runs["discover.auto"] * sum(len(p.trending_categories or []) + math.ceil(p.profile_channels_per_run / 50)
                                         + 2 for p in profs),
           "youtube.search": runs["discover.auto"] * sum(p.searches_per_run + int((p.state or {}).get(
               "external_searches", 0) or 0) for p in profs)}
    rows = []
    for b, n in est.items():
        lim = quota._limit(quota.BUCKETS[b])
        usable = int(lim * (1 - quota.BUCKETS[b].reserve_pct))
        rows.append({"balde": b, "estimado_dia": n, "limite": lim, "utilizavel_sem_reserva": usable,
                     "usado_hoje": used.get(b, 0), "ok": n <= usable})
    _p({"intervalo_do_agendador_min": a.interval_min,
        "tarefas_por_dia": {**runs, **{f"{k}:{p}": 1440 // m for k, (m, _) in PER_PLATFORM.items() for p in PLATFORMS}},
        "base": {"videos_acompanhados": tracked, "fontes_monitoradas": monitored, "perfis_ativos": len(profs)},
        "cota_estimada": rows,
        "concorrencia": "tick só enfileira com chave idempotente por janela (2 disparos na mesma janela não "
                        "duplicam); worker --drain tem trava de instância única; o lease da fila impede que 2 workers "
                        "peguem a mesma tarefa; a cota é reservada antes de cada chamada (atômico).",
        "falhas": "tarefa com erro volta com espera exponencial (30 s → 1 h), até 3 tentativas para as periódicas; "
                  "cota esgotada para a descoberta até o dia seguinte (horário do Pacífico) sem perder dados; "
                  "PC desligado: o lease expira e a tarefa volta para a fila no próximo disparo.",
        "aviso": None if all(r["ok"] for r in rows) else "estimativa acima do limite: aumente os intervalos"})


def cmd_cleanup(a) -> None:
    from .maintenance import cleanup
    with session_scope() as s:
        _p(cleanup(s, dry_run=not a.apply))


def cmd_panel(a) -> None:
    """Painel administrativo (FastAPI + SPA). Só em 127.0.0.1 por padrão: serviços internos não ficam expostos."""
    import ipaddress
    import uvicorn
    from .api import create_app
    loopback = a.host == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(a.host).is_loopback
    except ValueError:
        pass
    if not loopback:
        print(f"AVISO: o painel vai escutar em {a.host}, fora do loopback. Tem login, mas não tem TLS: "
              "use só numa rede privada (ex.: Tailscale) e nunca exposto à internet.", file=sys.stderr)
    import os
    if os.environ.get("CORTES_PANEL_AUTH", "1") == "0" and not loopback:
        print("ERRO: CORTES_PANEL_AUTH=0 só é aceito com o painel no loopback.", file=sys.stderr)
        sys.exit(2)
    init_db()
    from .api import auth as _auth
    with session_scope() as s:
        code = _auth.ensure_setup_token(s)
    if code:
        print(f"primeiro acesso: crie o administrador em http://127.0.0.1:{a.port}/ com o código {code} "
              f"(também em {_auth.setup_token_path()})")
    hosts = [h.strip() for h in (a.allowed_host or "").split(",") if h.strip()]
    if not loopback and a.host not in ("0.0.0.0", "::"):
        hosts.append(a.host)
    worker = None
    if not a.no_worker:
        # worker em processo separado: o painel opera tudo (transcrever/analisar/renderizar/publicar) sem terminal
        import subprocess
        worker = subprocess.Popen([sys.executable, "-m", "cortes.cli", "--actor", "painel", "worker"],
                                  cwd=str(Path(__file__).resolve().parent.parent))
        print(f"worker iniciado (pid {worker.pid})")
    print(f"painel em http://{a.host}:{a.port}/  (Ctrl+C para parar; publicação externa desativada)")
    try:
        # proxy_headers=False: não confiar em X-Forwarded-For (um processo local escolheria o IP do cliente,
        # furando o bloqueio de login e o teste de loopback do primeiro acesso)
        uvicorn.run(create_app(extra_hosts=hosts), host=a.host, port=a.port, log_level="warning",
                    proxy_headers=False, forwarded_allow_ips="")
    finally:
        if worker is not None and worker.poll() is None:
            worker.terminate()


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from .logsafe import install
    install()   # tira chaves/tokens/senhas de qualquer linha de log (e silencia httpx/httpcore)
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
    p.add_argument("--allow-external-ai", action="store_true",
                   help="a transcrição pode ir para IA externa gratuita (sem isso, só modelos locais)")
    p.add_argument("--notes", default="")

    p = sub.add_parser("license-revoke"); p.set_defaults(f=cmd_license_revoke)
    p.add_argument("license_id", type=int); p.add_argument("--reason", required=True)

    p = sub.add_parser("rights-check"); p.set_defaults(f=cmd_rights_check)
    p.add_argument("video"); p.add_argument("channel"); p.add_argument("platform")
    p.add_argument("--seconds", type=float); p.add_argument("--not-monetized", action="store_true")
    p.add_argument("--editorial-value", action="store_true")

    p = sub.add_parser("discover", help="sources/due gastam cota da YouTube Data API; purge não")
    p.set_defaults(f=cmd_discover); p.add_argument("action", choices=["sources", "due", "auto", "purge", "lang"])

    p = sub.add_parser("profile-add", help="perfil de descoberta automática (nicho/palavras-chave)")
    p.set_defaults(f=cmd_profile_add); p.add_argument("name"); p.add_argument("--niche", default="")
    p.add_argument("--keywords", required=True, help="separadas por vírgula"); p.add_argument("--negative", default="")
    p.add_argument("--region", default="BR"); p.add_argument("--language", default="pt")
    p.add_argument("--categories", default="", help="ids de categoria para o chart mostPopular, ex.: 22,24")
    p.add_argument("--searches-per-run", type=int, default=3); p.add_argument("--max-monitored", type=int, default=40)
    sub.add_parser("profile-list").set_defaults(f=cmd_profile_list)
    p = sub.add_parser("topics", help="assuntos/personalidades em ascensão"); p.set_defaults(f=cmd_topics)
    p.add_argument("--limit", type=int, default=25); p.add_argument("--refresh", action="store_true")
    p = sub.add_parser("ingest", help="entrada de arquivo AUTORIZADO (passa pela trava de direitos)")
    p.set_defaults(f=cmd_ingest); p.add_argument("path"); p.add_argument("--source-id", type=int, required=True)
    p.add_argument("--video", default="", help="id externo ao qual a licença se aplica"); p.add_argument("--title", default="")
    p.add_argument("--language", default=""); p.add_argument("--in-place", action="store_true")
    p = sub.add_parser("transcribe", help="transcrição local (CPU) com cache"); p.set_defaults(f=cmd_transcribe)
    p.add_argument("media_id", type=int); p.add_argument("--model", default="small")
    p = sub.add_parser("analyze", help="seleção de cortes por IA (gasta chamadas do provedor de IA)")
    p.set_defaults(f=cmd_analyze); p.add_argument("media_id", type=int)
    p.add_argument("--min-s", type=float, default=20); p.add_argument("--max-s", type=float, default=75)
    p = sub.add_parser("render", help="produz os cortes selecionados (vertical, legendas, NVENC, QA)")
    p.set_defaults(f=cmd_render); p.add_argument("--media", type=int); p.add_argument("--clip-ids", default="")
    p.add_argument("--refine", default="medium"); p.add_argument("--no-refine", action="store_true")
    p.add_argument("--keep-pauses", action="store_true"); p.add_argument("--layout", default="auto", choices=["auto", "split"])
    sub.add_parser("tick", help="enfileira tarefas periódicas (descoberta, snapshots, expurgo)").set_defaults(f=cmd_tick)

    p = sub.add_parser("radar"); p.set_defaults(f=cmd_radar); p.add_argument("--limit", type=int, default=20)
    p.add_argument("--min-minutes", type=float, default=8.0, help="filtra por duração (metadado; vídeos longos rendem cortes)")
    p = sub.add_parser("jobs"); p.set_defaults(f=cmd_jobs)
    p.add_argument("--status", default=""); p.add_argument("--limit", type=int, default=30)
    p = sub.add_parser("worker"); p.set_defaults(f=cmd_worker)
    p.add_argument("--caps", default=""); p.add_argument("--kinds", default="")
    p.add_argument("--drain", action="store_true", help="processa o que está vencido e sai (para o Agendador)")
    p.add_argument("--max-jobs", type=int, default=50)
    p = sub.add_parser("panel", help="painel web local (padrão 127.0.0.1:8765; não publica nada)")
    p.set_defaults(f=cmd_panel); p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-worker", action="store_true", help="não iniciar o worker junto com o painel")
    p.add_argument("--allowed-host", default="", help="nomes/IPs pelos quais o painel será acessado na rede "
                                                      "privada (separados por vírgula), ex.: 192.168.0.10,pc.tailnet")
    p = sub.add_parser("user-add", help="cria usuário do painel (senha pedida sem eco)"); p.set_defaults(f=cmd_user_add)
    p.add_argument("username"); p.add_argument("--role", default="admin", choices=["admin", "reviewer", "viewer"])
    p = sub.add_parser("cleanup", help="limpeza de temporários e renders rejeitados (simulação sem --apply)")
    p.set_defaults(f=cmd_cleanup); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("schedule-plan", help="simula o agendamento: tarefas/dia, cota estimada, concorrência")
    p.set_defaults(f=cmd_schedule_plan); p.add_argument("--interval-min", type=int, default=15)

    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
