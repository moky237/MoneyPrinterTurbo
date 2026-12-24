# Backlog

Status: `done` (critérios cumpridos e testados) · `partial` · `blocked` · `todo`.
Prioridade: P0 (bloqueia tudo) · P1 · P2. Mantido localmente (o repositório não tem gestor de issues autorizado para este projeto).

---------------------------------------------------------------------------------------------------
## Épico FND — Fundação (Fase 1)

### FND-01 Pesquisa de mercado, APIs e políticas — `done` · P0
Objetivo: base factual para decisões. Contexto: pedido seção 1. Requisitos: ferramentas, OSS, APIs, políticas, com fontes e datas.
Critérios: 3 relatórios com URL e data por afirmação; resumo em docs/01. Testes: n/a. Riscos: extração automática de páginas → conferir números críticos (DISC-07).

### FND-02 Inspeção do ambiente e viabilidade de hardware — `done` · P0
Critérios: GPU/CPU/RAM/disco medidos; NVENC testado; Whisper medido em CPU; falha de GPU diagnosticada (docs/10, docs/04).
Riscos: disco cheio; VRAM disputada com OBS/Chrome.

### FND-03 Esquema do banco multicanal — `done` · P0
Requisitos: canais, contas (sem segredos), fontes, licenças, vídeos, snapshots, scores, jobs, workers, cota, auditoria.
Critérios: `init-db` cria tudo em SQLite; só SQL portável. Testes: todos os testes usam o esquema real em SQLite.
Riscos: esquema vai mudar → FND-08.

### FND-04 Fila de tarefas com lease, idempotência, backoff, checkpoint — `done` · P0
Critérios: mesma chave não duplica; capacidades respeitadas; sem claim duplicado sob concorrência; lease vencido é recuperado e o dono antigo não grava; backoff → dead.
Testes: `tests/test_jobs.py` (7). Riscos: escala > ~5 workers (ADR-003).

### FND-05 Worker genérico com heartbeat e progresso — `done` · P0
Critérios: worker conclui, reagenda falha temporária, mata falha permanente, grava checkpoint; heartbeat em thread.
Testes: `test_worker_runner_success_retry_permanent_and_checkpoint`. Riscos: handler que não chama `ctx.check()` não percebe lease perdido (só não grava resultado).

### FND-06 Cadastro de fontes e licenças + trava de direitos — `done` · P0
Critérios: fail-closed; todos os itens de docs/13 §1–8; CLI `source-add`, `license-add` (hash da evidência), `license-revoke`, `rights-check`.
Testes: `tests/test_rights.py` (12). Riscos: regra de "valor editorial" depende de marcação humana honesta.

### FND-07 CLI de operação — `done` · P1
Critérios: init-db, canais, fontes, licenças, rights-check, discover, radar, jobs, worker; saída UTF-8 no Windows. Testes: smoke manual em banco temporário (registrado em PROGRESS).

### FND-08 Migrações com Alembic — `todo` · P1
Dep.: FND-03. Critérios: `alembic upgrade head` cria o mesmo esquema em SQLite e Postgres; migração de teste. Riscos: tipos JSON/DateTime.

### FND-09 Agregados anônimos para calibração antes do expurgo de 30 dias — `todo` · P2
Dep.: DISC-03. Critérios: agregados sem id de vídeo de terceiros; teste prova que nada por vídeo sobrevive ao TTL.

### FND-10 Gestão de disco: pasta de dados fora do C:, limpeza de temporários, cota de disco — `partial` · P0
Feito: `cortes/storage.py` (require_free_space, job_tmp_dir, cleanup_tmp) + `tests/test_storage.py`. Falta: chamar nas tarefas de mídia (TRX-01) e agendar a limpeza.
Critérios: recusa iniciar tarefa de mídia se o espaço livre < limite; limpeza de temporários > N h; teste com pasta temporária.
Riscos: disco atual 99% cheio.

---------------------------------------------------------------------------------------------------
## Épico DISC — Descoberta (Fase 2)

### DISC-01 Cliente YouTube Data API com cota — `partial` · P0
Critérios: channels/playlistItems/videos/search com reserva de cota antes da chamada; erros classificados.
Feito: código + teste com transporte simulado. Falta: rodar contra a API real (DISC-06).

### DISC-02 Snapshots + Trend Score trend-v1 — `partial` · P0
Critérios: score não usa views absolutas; componentes gravados; confiança; saturação. Feito: `tests/test_trends.py`. Falta: validação com dados reais.

### DISC-03 Intervalos adaptativos e TTL de 30 dias — `done` · P0
Testes: `test_scheduler_adapts`, `test_purge_respects_owned_sources`.

### DISC-04 Descoberta de canais novos por nicho/palavra-chave — `todo` · P1
Dep.: DISC-06. Critérios: orçamento diário de buscas; canais encontrados entram como `discovered_via=search`, não monitorados até revisão.

### DISC-05 Relevância de nicho, potencial de reaproveitamento e saturação — `todo` · P1
Critérios: classificador (embeddings locais ou LLM barato) com saída 0–1 e justificativa; saturação por contagem de vídeos semelhantes recentes.

### DISC-06 Teste real da descoberta — `blocked` · P0
Bloqueio: **falta `CORTES_YOUTUBE_API_KEY`**. Critérios: 1 fonte real, 2 ciclos de snapshot com 1 h de intervalo, cota contabilizada = cota no console do Google.

### DISC-07 Confirmar baldes de cota de 2026 e `videos.batchGetStats` — `blocked` · P1
Dep.: chave. Critérios: chamada real ao `batchGetStats`; se existir, usar para snapshots e mover `search.list` para o balde próprio.

### DISC-08 Agendamento recorrente (descoberta a cada N min) — `todo` · P1
Critérios: tarefas periódicas idempotentes por janela (`discover.due:<janela>`), via Agendador do Windows ou serviço na VPS.

---------------------------------------------------------------------------------------------------
## Épico TRX — Transcrição (Fase 3)
- **TRX-01** Ingestão de mídia autorizada (arquivo/link do licenciante; `can_process` obrigatório; SHA-256; ffprobe) — `todo` P0. Dep.: FND-06, FND-10.
- **TRX-02** Transcrição em 2 passos (small no vídeo, medium nos candidatos), cache por hash — `todo` P0. Teste com `storage/narrado/*/original.wav`.
- **TRX-03** GPU: instalar cuBLAS/cuDNN no ambiente do worker e medir RTF — `blocked` P1 (decisão do usuário + disco).
- **TRX-04** Alinhamento por palavra (WhisperX PT) com medição de erro de timestamp — `todo` P1.
- **TRX-05** Diarização pyannote community-1 (token HF, atribuição) — `todo` P1.
- **TRX-06** Pausas, silêncios, risadas — `todo` P2. **TRX-07** Mudança de assunto por embeddings — `todo` P2.

## Épico SEL — Seleção de cortes (Fase 3)
- **SEL-01** Camada de provedores LLM (Claude/Gemini/OpenAI/local), orçamento, cache, contagem de tokens — `todo` P0.
- **SEL-02** Segmentação em frases e janelas candidatas sem cortar fala — `todo` P0.
- **SEL-03** Mapa do vídeo + propostas com saída validada (pydantic) — `todo` P0.
- **SEL-04** Viral Score viral-v1 com componentes gravados — `todo` P0.
- **SEL-05** 2ª avaliação independente — `todo` P1.
- **SEL-06** Defesa contra injeção de prompt vinda da transcrição (teste com transcrição maliciosa) — `todo` P0.

## Épico EDT — Produção (Fase 4)
- **EDT-01** Proxy de análise + detecção de cenas — `todo` P0.
- **EDT-02** Rosto + rastreamento + câmera virtual suavizada — `todo` P0.
- **EDT-03** Falante ativo e layouts (1, 2, grupo) — `todo` P1.
- **EDT-04** Áudio: denoise leve, loudnorm −14 LUFS, silêncios entre frases — `todo` P1.
- **EDT-05** Motor de legendas ASS com presets por canal e áreas seguras — `todo` P0.
- **EDT-06** Render 1080×1920 (NVENC/libx264) — `todo` P0.
- **QA-01** Quality Score (frames pretos, áudio, legenda fora da área, rosto cortado, corte abrupto) — `todo` P0.
- **DUP-01** Deduplicação (SHA-256, pHash de keyframes, embeddings de transcrição, sobreposição de timestamps) — `todo` P1.

## Épico PUB — Operação (Fase 5)
- **PUB-01** Tabela `publications` + adaptador Upload-Post (porta de `auto/postagem.py`, sem editá-lo) — `todo` P0.
- **PUB-02** Checagem de direitos no envio + limites por canal/rede — `todo` P0.
- **PUB-03** Títulos/descrições/hashtags/crédito — `todo` P1.
- **PUB-04** Alertas e pausa automática em strike — `todo` P1.
- **CPY-04** Job de revogação (retirar do ar cortes de licença revogada) — `todo` P1.
- **UI-01** API FastAPI (rede privada) — `todo` P0. **UI-02** Painel Next.js: radar, fontes, aprovação com preview e ajuste de timestamps/legendas, calendário, filas, logs — `todo` P0.

## Épico ANL — Otimização (Fase 6)
- **ANL-01** Coleta de métricas (YouTube Analytics, Upload-Post, IG Insights) — `todo` P0 (precisa de OAuth dos canais).
- **ANL-02** Relatórios de correlação com intervalo de confiança — `todo` P1.
- **ANL-03** Experimentos A/B controlados — `todo` P1.
- **ANL-04** Calibração do Viral/Trend Score — `todo` P1 (precisa de ≥ ~50 publicações por canal).
- **COST-01** Orçamento diário/mensal por canal e estimativa por vídeo — `todo` P1.

## Épico SEC / INF — transversais
- **SEC-01..07** ver docs/12 — `todo`.
- **INF-01** Docker Compose da VPS (postgres, api, worker-vps) — `todo` P1.
- **INF-02** Protocolo HTTP para workers remotos (mesma semântica de lease) — `todo` P1. Incluir: lease calculado com o relógio do servidor/banco (`func.now()`), não do worker, para tolerar diferença de relógio entre máquinas (achado da revisão de 2026-12-24).
- **INF-03** Conferir PyTorch/CUDA compatível com sm_61 antes de instalar pyannote/WhisperX — `todo` P1.
