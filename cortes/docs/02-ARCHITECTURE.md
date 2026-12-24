# 02 — Arquitetura

**Estado:** núcleo (banco, fila, worker, direitos, descoberta) implementado. Demais módulos: desenho abaixo.

## Visão de componentes
```
                 ┌──────────────────────── VPS (16 GB RAM) ────────────────────────┐
                 │  Painel (Next.js, Fase 5) ──► API (FastAPI) ──► PostgreSQL        │
                 │                                  │                                │
                 │  Workers "vps": descoberta, agendamento, publicação, analytics   │
                 └──────────────────────────────────┼────────────────────────────────┘
                                                    │  rede privada (Tailscale), nada exposto
                 ┌──────────────────── PC local ────┼────────────────────────────────┐
                 │  Workers "gpu"/"cpu": transcrição, análise visual, render, QA      │
                 │  um worker por GPU (CUDA_VISIBLE_DEVICES), VRAM não se soma        │
                 └────────────────────────────────────────────────────────────────────┘
```

## Fluxo de dados e estados
```
Source (cadastrada) ──► Video: discovered ──(License ativa? can_process)──► acquired ──► transcribed
   ──► analyzed (Clip candidates + Viral Score) ──► 2ª avaliação ──► rendered ──► QA (Quality Score)
   ──► aprovação (manual/semi) ──► check_publication (DE NOVO, na hora do envio) ──► Publication por rede
   ──► métricas ──► calibração
```
Cada seta é uma **tarefa da fila** com `idempotency_key` (ex.: `transcribe:<sha256 da mídia>:<modelo>`),
o que dá cache natural: a mesma mídia com o mesmo modelo nunca é transcrita duas vezes.

## Módulos (pacote `cortes`)
| Módulo | Responsabilidade | Estado |
|---|---|---|
| `config.py` | configuração por ambiente, sem config global de canal | ✅ |
| `models.py` | esquema (canais, contas, fontes, licenças, vídeos, snapshots, scores, jobs, workers, cota, auditoria) | ✅ |
| `db.py` | engine (SQLite WAL / Postgres), sessões, auditoria | ✅ |
| `rights.py` | trava de direitos fail-closed, modo efetivo | ✅ testado |
| `jobs.py` + `worker.py` | fila com lease/heartbeat/backoff/idempotência/checkpoint; worker com capacidades | ✅ testado (inclusive concorrência) |
| `quota.py` | reserva atômica de cota por dia no fuso da API | ✅ testado |
| `youtube.py` | cliente Data API v3 (somente leitura) | ⚠️ testado só com transporte simulado; falta chave |
| `trends/score.py`, `scheduler.py`, `discovery.py` | Trend Score, intervalos adaptativos, pipeline e TTL | ✅ unitários; ⚠️ falta dado real |
| `transcribe/` | faster-whisper + alinhamento + diarização | 📐 Fase 3 |
| `select/` | candidatos de corte, Viral Score, 2ª avaliação | 📐 Fase 3 |
| `edit/`, `captions/`, `qa/`, `dedup/` | render 9:16, legendas ASS, auditoria, deduplicação | 📐 Fase 4 |
| `publish/` | adaptadores (Upload-Post primeiro), filas por rede | 📐 Fase 5 |
| `analytics/`, `experiments/` | coleta e calibração | 📐 Fase 6 |
| `llm/` | camada de provedores (Claude, Gemini, OpenAI, local) com orçamento e cache | 📐 Fase 3 |

## Princípios
1. **Fail-closed em direitos**; checagem repetida no instante do envio.
2. **Idempotência em tudo que tem efeito externo** (publicação: chave `publish:<clip>:<rede>:<conta>`; antes de
   reenviar, consultar o status/histórico do provedor, como `auto/postagem.py` já faz).
3. **Isolamento por rede:** cada (corte, rede) é uma tarefa própria; falha no YouTube não afeta TikTok.
4. **Multicanal desde o início:** toda configuração mora em `channels.settings` / contas por canal; tarefas
   carregam `channel_id` para orçamento e limites.
5. **Conteúdo externo é dado, nunca instrução:** transcrições, títulos e descrições entram nos prompts de LLM
   delimitados e marcados como não confiáveis; a saída do LLM é validada por esquema (pydantic) e nunca executada.
6. **Portabilidade SQLite→Postgres:** só SQL portável; a fila não depende de `SKIP LOCKED` (ver ADR-003).
7. **Nada exposto à internet:** API e banco só na rede privada; publicação sai por HTTPS para os provedores.

## Workers remotos (desenho, Fase 7)
Hoje o worker fala direto com o banco (mesma máquina ou rede privada). Para o PC local falar com a VPS sem expor
o Postgres: endpoint HTTP na API (`/workers/claim`, `/heartbeat`, `/complete`, `/fail`, upload de artefatos),
autenticação por token por worker, mesmo protocolo de lease já testado em `jobs.py`. Artefatos grandes (mídia)
trafegam por armazenamento compatível com S3 (MinIO na VPS) ou SMB na rede privada.

## Atualização 2026-12-24 (sessão 2): módulos e fronteiras
Quatro etapas separadas, sem atalho entre elas (ADR-012):
```
DESCOBERTA (qualquer canal público)      AUTORIZAÇÃO (humana)        PRODUÇÃO (só autorizado)              PUBLICAÇÃO (desligada)
trends/autodiscover  perfis → busca,     rights.license-add          media/ingest   can_process + SHA-256   rights.check_publication
  em alta, perfil de canal, histórico    (evidência + hash)          transcribe     assert_can_process      refeita no envio (Fase 5)
trends/sources  qualidade, frequência,                               selection/llm  assert_can_process
  rebaixa, expande, canal pequeno                                    edit/produce   assert_can_process + status
trends/topics  assuntos e saturação                                  edit/qa        alertas para humano
trends/score   Trend Score (trava ADR-011)                           api + web      revisão: aprovar/rejeitar → aprendizado da fonte
```
- `cortes/llm/`: provedores (Gemini real; Anthropic/OpenAI/Ollama por contrato), roteador com cadeias reserva,
  cache, orçamento e log em sessão própria. Todo conteúdo externo passa por `untrusted()`.
- `cortes/analysis/`: unidades de frase e fronteiras de assunto (sem IA).
- `cortes/edit/`: visão, câmera, EDL, áudio, legendas, render, QA, orquestração (`produce.py`).
- `cortes/api/` + `cortes/web/`: painel local (ADR-013), `python -m cortes.cli panel` → http://127.0.0.1:8765.
- Agendamento: `python -m cortes.cli tick` enfileira tarefas periódicas idempotentes; `worker` as executa.
- GPU: o código não assume CUDA. Whisper e visão na CPU; NVENC para codificar. A GTX 1070, quando instalada, entra
  como worker com capacidade `gpu` (Whisper `cuda` exige cuBLAS/cuDNN: TRX-03).
