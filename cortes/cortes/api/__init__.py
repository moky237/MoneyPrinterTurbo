"""API HTTP do painel (FastAPI). Só leitura + revisão de cortes; nada aqui publica vídeo."""
from .app import create_app

__all__ = ["create_app"]
