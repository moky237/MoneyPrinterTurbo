"""Esquema do banco (SQLAlchemy 2.0). Portável entre SQLite (dev) e PostgreSQL (VPS).

Convenções:
- Datas sempre em UTC "naive" (cortes.db.utcnow()); o painel converte para o fuso de cada canal.
- Colunas JSON guardam configuração por canal e detalhes variáveis; o que é filtrado/indexado vira coluna.
- Nenhum segredo é guardado aqui: contas guardam só uma REFERÊNCIA (secret_ref) ao cofre.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .clock import utcnow


class Base(DeclarativeBase):
    pass


# --------------------------------------------------------------------------- canais (multicanal)
class Channel(Base):
    """Um canal NOSSO (destino das publicações). Toda configuração é por canal."""
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    niche: Mapped[str] = mapped_column(String(100), default="")
    language: Mapped[str] = mapped_column(String(16), default="pt-BR")
    # manual | semi | auto. "auto" só vale se CORTES_ALLOW_AUTO=1 (ver rights.effective_mode).
    mode: Mapped[str] = mapped_column(String(16), default="manual")
    # identidade visual, preset de legenda, estilo de edição, critérios de seleção, frequência, etc.
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    max_publications_per_day: Mapped[int] = mapped_column(Integer, default=2)
    daily_budget_usd: Mapped[float] = mapped_column(Float, default=0.0)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=0.0)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    paused_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    accounts: Mapped[list["ChannelAccount"]] = relationship(back_populates="channel", cascade="all, delete-orphan")


class ChannelAccount(Base):
    __tablename__ = "channel_accounts"
    __table_args__ = (UniqueConstraint("channel_id", "platform"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    platform: Mapped[str] = mapped_column(String(16))  # youtube | tiktok | instagram | facebook
    handle: Mapped[str] = mapped_column(String(200), default="")
    upload_post_profile: Mapped[str] = mapped_column(String(200), default="")
    secret_ref: Mapped[str] = mapped_column(String(200), default="")  # nome no cofre, nunca o valor
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    channel: Mapped[Channel] = relationship(back_populates="accounts")


# --------------------------------------------------------------------------- fontes e direitos
class Source(Base):
    """Canal/criador de ORIGEM. Estar cadastrado não autoriza nada: autorização é a tabela licenses."""
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), default="youtube")
    external_id: Mapped[str] = mapped_column(String(128))  # ex.: channelId UC...
    name: Mapped[str] = mapped_column(String(300), default="")
    creator: Mapped[str] = mapped_column(String(300), default="")
    niche: Mapped[str] = mapped_column(String(100), default="")
    language: Mapped[str] = mapped_column(String(16), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    uploads_playlist_id: Mapped[str] = mapped_column(String(128), default="")
    monitored: Mapped[bool] = mapped_column(Boolean, default=False)
    discovered_via: Mapped[str] = mapped_column(String(64), default="manual")  # manual|search|trending|related
    # Perfil público do canal (inscritos, views, nº de vídeos) e linha de base do histórico recente
    # (mediana do alcance normalizado por idade, separada para Shorts e vídeos longos). Dado de API de terceiro:
    # sujeito ao TTL de 30 dias (purge_third_party_metrics limpa "profile" junto com os snapshots).
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    profiled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Nota de candidato a monitoramento (0-100) e motivo; a descoberta automática promove os melhores.
    candidate_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    monitor_reason: Mapped[str] = mapped_column(Text, default="")
    discovery_profile_id: Mapped[int | None] = mapped_column(ForeignKey("discovery_profiles.id"), nullable=True)
    # Aprendizado por fonte: média móvel (EMA) da qualidade das oportunidades desta fonte (0-100) e nº de amostras.
    # Alimentada pelo Trend Score dos vídeos (se métricas derivadas liberadas) e por aprovações de cortes (dado nosso).
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_n: Mapped[int] = mapped_column(Integer, default=0)
    # Próxima verificação de uploads (frequência adaptativa: fonte boa = 1 h, fraca = 24 h).
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # True quando a fonte é um canal NOSSO (métricas via OAuth do dono não têm o limite de 30 dias)
    owned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    licenses: Mapped[list["License"]] = relationship(back_populates="source")


class License(Base):
    """Evidência de autorização. Vale para a fonte inteira (video_external_id vazio) ou para um vídeo.

    Fail-closed: o que não estiver explicitamente permitido aqui é negado por rights.check_publication.
    """
    __tablename__ = "licenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    video_external_id: Mapped[str] = mapped_column(String(128), default="")
    # own | written_license | creator_program | cc_by | public_domain
    license_type: Mapped[str] = mapped_column(String(32))
    allow_reuse: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_monetization: Mapped[bool] = mapped_column(Boolean, default=False)
    allowed_platforms: Mapped[list] = mapped_column(JSON, default=list)     # ["youtube", ...] ou ["*"]
    allowed_channel_ids: Mapped[list] = mapped_column(JSON, default=list)   # [] = nenhum; ["*"] = todos
    edit_restrictions: Mapped[str] = mapped_column(Text, default="")
    max_clip_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    requires_attribution: Mapped[bool] = mapped_column(Boolean, default=True)
    attribution_text: Mapped[str] = mapped_column(Text, default="")
    # Evidência: e-mail/contrato/print da página CC BY. Guarda-se o arquivo e o hash (prova de integridade).
    evidence: Mapped[str] = mapped_column(Text, default="")
    evidence_sha256: Mapped[str] = mapped_column(String(64), default="")
    media_origin: Mapped[str] = mapped_column(Text, default="")  # como o arquivo é obtido (ex.: Drive do criador)
    content_id_allowlisted: Mapped[bool] = mapped_column(Boolean, default=False)
    people_consent: Mapped[bool] = mapped_column(Boolean, default=False)  # imagem/voz de quem aparece
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    source: Mapped[Source] = relationship(back_populates="licenses")


# --------------------------------------------------------------------------- descoberta
class Video(Base):
    """Vídeo DESCOBERTO. Descoberto != autorizado != baixado."""
    __tablename__ = "videos"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), default="youtube")
    external_id: Mapped[str] = mapped_column(String(128))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")          # dado não confiável
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    language: Mapped[str] = mapped_column(String(16), default="")   # idioma decidido (ver trends/language.py)
    declared_language: Mapped[str] = mapped_column(String(16), default="")  # o que o YouTube informou
    language_check: Mapped[str] = mapped_column(String(80), default="")     # como o idioma foi decidido
    tags: Mapped[list] = mapped_column(JSON, default=list)
    category_id: Mapped[str] = mapped_column(String(8), default="")
    discovered_via: Mapped[str] = mapped_column(String(32), default="source")  # source|search|trending
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # discovered -> (licença) -> acquired -> transcribed -> analyzed; off_language = fora do idioma do radar
    status: Mapped[str] = mapped_column(String(24), default="discovered")
    media_path: Mapped[str] = mapped_column(Text, default="")
    media_sha256: Mapped[str] = mapped_column(String(64), default="")
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_trend_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    source: Mapped[Source | None] = relationship()
    snapshots: Mapped[list["VideoSnapshot"]] = relationship(back_populates="video", cascade="all, delete-orphan",
                                                            order_by="VideoSnapshot.taken_at")


class VideoSnapshot(Base):
    __tablename__ = "video_snapshots"
    __table_args__ = (Index("ix_snap_video_time", "video_id", "taken_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"))
    taken_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    views: Mapped[int] = mapped_column(Integer)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    api: Mapped[str] = mapped_column(String(32), default="youtube.videos.list")

    video: Mapped[Video] = relationship(back_populates="snapshots")


class TrendScore(Base):
    __tablename__ = "trend_scores"
    __table_args__ = (Index("ix_trend_video_time", "video_id", "computed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"))
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    score: Mapped[float] = mapped_column(Float)
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[str] = mapped_column(String(16))


class DiscoveryProfile(Base):
    """Perfil de descoberta (nicho/palavras-chave/região). Independe dos canais de publicação: descobrir
    oportunidades não autoriza nem agenda nada (separação descoberta -> autorização -> produção -> publicação)."""
    __tablename__ = "discovery_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    niche: Mapped[str] = mapped_column(String(100), default="")
    keywords: Mapped[list] = mapped_column(JSON, default=list)        # termos de busca e de relevância
    negative_keywords: Mapped[list] = mapped_column(JSON, default=list)
    region: Mapped[str] = mapped_column(String(2), default="BR")
    language: Mapped[str] = mapped_column(String(8), default="pt")
    trending_categories: Mapped[list] = mapped_column(JSON, default=list)  # ids de categoria p/ mostPopular
    searches_per_run: Mapped[int] = mapped_column(Integer, default=3)      # do balde youtube.search
    search_window_h: Mapped[int] = mapped_column(Integer, default=72)
    max_monitored_sources: Mapped[int] = mapped_column(Integer, default=40)
    profile_channels_per_run: Mapped[int] = mapped_column(Integer, default=10)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # rodízio de palavras-chave, última execução
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Topic(Base):
    """Assunto/personalidade detectado nos títulos e tags do radar (heurístico, sem LLM)."""
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("key", "language"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120))     # forma normalizada (minúsculas, sem acento)
    label: Mapped[str] = mapped_column(String(200))   # forma mais frequente como apareceu
    kind: Mapped[str] = mapped_column(String(16), default="term")  # term | entity
    language: Mapped[str] = mapped_column(String(8), default="")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class TopicSnapshot(Base):
    __tablename__ = "topic_snapshots"
    __table_args__ = (Index("ix_topic_snap", "topic_id", "taken_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id"))
    taken_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    videos: Mapped[int] = mapped_column(Integer, default=0)
    channels: Mapped[int] = mapped_column(Integer, default=0)
    momentum: Mapped[float] = mapped_column(Float, default=0.0)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


# --------------------------------------------------------------------------- produção (Fase 3/4)
class MediaAsset(Base):
    """Arquivo audiovisual AUTORIZADO que entrou no sistema (nunca baixado do YouTube)."""
    __tablename__ = "media_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    path: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str] = mapped_column(Text, default="")
    # own (gravação nossa) | license (fonte com licença) | fixture (teste sintético)
    origin: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), nullable=True)
    license_id: Mapped[int | None] = mapped_column(ForeignKey("licenses.id"), nullable=True)
    video_id: Mapped[int | None] = mapped_column(ForeignKey("videos.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(16), default="")
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    # ingested -> transcribed -> analyzed -> (cortes renderizados) | failed
    status: Mapped[str] = mapped_column(String(16), default="ingested")
    info: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Transcript(Base):
    """Transcrição em cache: a mesma mídia (sha256) com o mesmo modelo nunca é transcrita duas vezes."""
    __tablename__ = "transcripts"
    __table_args__ = (UniqueConstraint("media_id", "model"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id"))
    model: Mapped[str] = mapped_column(String(64))   # ex.: faster-whisper:small:int8
    language: Mapped[str] = mapped_column(String(16), default="")
    path: Mapped[str] = mapped_column(Text)          # JSON com segmentos e palavras
    words: Mapped[int] = mapped_column(Integer, default=0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)   # tempo de processamento
    rtf: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Analysis(Base):
    """Análise de conteúdo de um vídeo longo (mapa, capítulos, participantes) e a seleção de cortes."""
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id"))
    transcript_id: Mapped[int] = mapped_column(ForeignKey("transcripts.id"))
    provider: Mapped[str] = mapped_column(String(64), default="")
    version: Mapped[str] = mapped_column(String(16), default="")
    video_map: Mapped[dict] = mapped_column(JSON, default=dict)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)   # chamadas, tokens, custo, tempo
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Clip(Base):
    __tablename__ = "clips"
    __table_args__ = (Index("ix_clip_media", "media_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id"))
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id"), nullable=True)
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    first_unit: Mapped[int] = mapped_column(Integer, default=0)
    last_unit: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    alt_titles: Mapped[list] = mapped_column(JSON, default=list)
    topic: Mapped[str] = mapped_column(Text, default="")
    rationale: Mapped[str] = mapped_column(Text, default="")
    context_note: Mapped[str] = mapped_column(Text, default="")  # contexto que precisa aparecer no corte
    viral_score: Mapped[float] = mapped_column(Float, default=0.0)
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    judge: Mapped[dict] = mapped_column(JSON, default=dict)      # 2ª avaliação independente
    judge_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    duplicate_of: Mapped[int | None] = mapped_column(ForeignKey("clips.id"), nullable=True)
    # candidate | selected | rejected | approved | rendered | failed
    status: Mapped[str] = mapped_column(String(16), default="candidate")
    reject_reason: Mapped[str] = mapped_column(Text, default="")
    render_path: Mapped[str] = mapped_column(Text, default="")
    thumb_path: Mapped[str] = mapped_column(Text, default="")
    render_info: Mapped[dict] = mapped_column(JSON, default=dict)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    qa: Mapped[dict] = mapped_column(JSON, default=dict)
    reviewed_by: Mapped[str] = mapped_column(String(100), default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LLMCall(Base):
    """Registro (e cache) de chamadas a provedores de IA: tokens, custo estimado, latência."""
    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_hash", "request_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    purpose: Mapped[str] = mapped_column(String(64), default="")
    request_hash: Mapped[str] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    response: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------- fila / workers
class Job(Base):
    """Tarefa da fila. Lease + heartbeat: se o worker morre, a tarefa volta para a fila sozinha."""
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_claim", "status", "run_after", "priority"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    # queued | running | done | failed (aguardando nova tentativa) | dead | cancelled
    status: Mapped[str] = mapped_column(String(16), default="queued")
    priority: Mapped[int] = mapped_column(Integer, default=100)  # menor = mais urgente
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    requires: Mapped[list] = mapped_column(JSON, default=list)   # capacidades: ["gpu"], ["gpu:8gb"], ["vps"]
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id"), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    run_after: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    lease_owner: Mapped[str] = mapped_column(String(128), default="")
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    progress_msg: Mapped[str] = mapped_column(Text, default="")
    checkpoint: Mapped[dict] = mapped_column(JSON, default=dict)  # para retomar tarefas longas
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Worker(Base):
    __tablename__ = "workers"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    host: Mapped[str] = mapped_column(String(200), default="")
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    info: Mapped[dict] = mapped_column(JSON, default=dict)


# --------------------------------------------------------------------------- cotas e auditoria
class QuotaUsage(Base):
    __tablename__ = "quota_usage"
    __table_args__ = (UniqueConstraint("bucket", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    bucket: Mapped[str] = mapped_column(String(64))  # ex.: youtube.data.default
    day: Mapped[str] = mapped_column(String(10))     # AAAA-MM-DD no fuso que a API usa (Pacífico p/ YouTube)
    used: Mapped[int] = mapped_column(Integer, default=0)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    actor: Mapped[str] = mapped_column(String(100), default="system")
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50), default="")
    entity_id: Mapped[str] = mapped_column(String(100), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
