# cortes — plataforma de cortes com IA

Descoberta de vídeos em ascensão, gestão de direitos, transcrição, seleção de cortes, edição 9:16, QA,
publicação multiplataforma e aprendizado com resultados reais. Multicanal desde o início.

- Comece por [`PROGRESS.md`](PROGRESS.md) (estado atual) e [`docs/00-PROJECT-OVERVIEW.md`](docs/00-PROJECT-OVERVIEW.md).
- Backlog: [`backlog/BACKLOG.md`](backlog/BACKLOG.md). Decisões: [`docs/16-DECISIONS.md`](docs/16-DECISIONS.md).

```bash
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m cortes.cli init-db
.venv/Scripts/python.exe -m cortes.cli channel-add meu-canal "Meu canal" --niche podcast
.venv/Scripts/python.exe -m cortes.cli source-add UCxxxx --name "Criador" --monitor
.venv/Scripts/python.exe -m cortes.cli license-add 1 --type written_license --allow-reuse \
    --platforms youtube,tiktok --channels 1 --attribution "Corte de @criador" \
    --evidence-file autorizacao.pdf --people-consent
.venv/Scripts/python.exe -m cortes.cli discover sources   # gasta cota da API
```

**Regra central:** vídeo descoberto não é vídeo autorizado. Sem licença com evidência, nada é processado nem publicado.
