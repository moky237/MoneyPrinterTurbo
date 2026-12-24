# 00 — Visão geral do projeto

**Última atualização:** 2026-12-24 · **Estado:** Fase 1 (fundação) implementada e testada; Fase 2 (descoberta) com código e testes unitários, aguardando chave da YouTube Data API para o teste real.

## O que é
Plataforma própria de **inteligência de conteúdo para canais de cortes**:
descobrir vídeos em ascensão → verificar direitos → transcrever → escolher trechos com potencial →
editar em 9:16 com legendas → controle de qualidade → aprovar → publicar em várias redes → medir → recalibrar.

## O que ela NÃO é
- Não é um republicador de vídeos públicos. **Vídeo descoberto ≠ vídeo autorizado.** Nada é baixado,
  processado ou publicado sem licença registrada com evidência (ver `13-COPYRIGHT-COMPLIANCE.md`).
- Não promete monetização. A política de conteúdo reutilizado do YouTube vale **mesmo com permissão do
  criador** (research/R3). Por isso o sistema exige valor editorial próprio em canais monetizados.
- Não publica sozinho durante o desenvolvimento: modo automático desligado por padrão (`CORTES_ALLOW_AUTO`).

## Onde fica
`c:\MoneyPrinterTurbo\cortes\`, pacote Python `cortes`, ambiente próprio `cortes/.venv`.
É separado dos pipelines existentes (`auto/`, `app/`): **não altera** Shorts, What if, true crime nem a
postagem atual. Reaproveita ideias e, quando chegar a Fase 5, o cliente Upload-Post existente por
adaptador, sem editar `auto/postagem.py`.

## Mapa da documentação
| Doc | Conteúdo |
|---|---|
| 01 | Pesquisa de mercado, ferramentas, OSS, APIs, políticas (resumo + links para `research/`) |
| 02 | Arquitetura |
| 03 | Descoberta de tendências e Trend Score |
| 04 | Transcrição (medições reais nesta máquina) |
| 05 | Seleção de cortes e Viral Score |
| 06 | Processamento de vídeo |
| 07 | Legendas |
| 08 | Publicação |
| 09 | Analytics e aprendizado |
| 10 | Infraestrutura (hardware real, GPU, disco) |
| 11 | Custos |
| 12 | Segurança |
| 13 | Direitos autorais e conformidade |
| 14 | Testes |
| 15 | Roadmap |
| 16 | Registro de decisões (ADRs) |
| `../backlog/BACKLOG.md` | Épicos e issues com critérios de aceitação e status |
| `../PROGRESS.md` | Diário de progresso entre sessões |

## Como rodar
```bash
cd c:/MoneyPrinterTurbo/cortes
.venv/Scripts/python.exe -m pytest -q          # testes
.venv/Scripts/python.exe -m cortes.cli --help  # operação
```
Variáveis: `CORTES_DATA_DIR` (pasta de dados; usar disco com espaço), `CORTES_DATABASE_URL`
(vazio = SQLite em `data/`), `CORTES_YOUTUBE_API_KEY`, `CORTES_ALLOW_AUTO` (padrão 0).
