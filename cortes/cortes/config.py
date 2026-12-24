"""Configuração da plataforma, lida de variáveis de ambiente (prefixo CORTES_).

Nada de configuração global de canal aqui: cada canal guarda a sua própria (tabela channels).
Segredos (chaves de API, tokens OAuth) NUNCA ficam no banco em texto puro; ver cortes/secrets.py.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Carrega cortes/.env (segredos locais, fora do git) sem sobrescrever variáveis já definidas."""
    path = path or ROOT / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key.startswith("CORTES_"):
            os.environ.setdefault(key, value)


load_dotenv()


def _env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(f"CORTES_{name}", default)


@dataclass(frozen=True)
class Settings:
    # Pasta de dados (mídia, cache, transcrições). O disco C: está quase cheio: em produção, apontar
    # CORTES_DATA_DIR para outro disco.
    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", str(ROOT / "data"))))
    # SQLite em desenvolvimento; postgresql+psycopg://... na VPS. O código só usa SQL portável.
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "") or "")
    # Modo de operação padrão de canais novos. O automático fica desligado durante o desenvolvimento
    # e, mesmo quando um canal o pede, só vale se CORTES_ALLOW_AUTO=1.
    allow_auto_mode: bool = field(default_factory=lambda: _env("ALLOW_AUTO", "0") == "1")
    # Retenção máxima de métricas de vídeos de terceiros obtidas pela YouTube Data API
    # (Developer Policies: dados de API não autorizados pelo dono não podem ser guardados > 30 dias).
    third_party_metrics_ttl_days: int = field(default_factory=lambda: int(_env("METRICS_TTL_DAYS", "30")))

    # Métricas DERIVADAS de dados da YouTube Data API (Trend Score, comparação com o canal, assuntos, promoção
    # automática de canais). As Developer Policies (III.E.4.h + guia oficial) dizem: "If you have not applied for
    # this permission and/or your use case has not been approved, don't create derived metrics". Desligado até o
    # projeto aderir à emenda de métricas derivadas (auditoria "Analytics & Reporting"). Ver docs/13 e R5.
    yt_derived_metrics: bool = field(default_factory=lambda: _env("YT_DERIVED_METRICS", "0") == "1")

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(self.data_dir / 'cortes.db').as_posix()}"


def get_settings() -> Settings:
    return Settings()
