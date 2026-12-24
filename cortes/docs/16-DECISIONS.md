# 16 — Registro de decisões (ADRs)

Formato: contexto → decisão → consequências. Decisões reversíveis foram tomadas de forma autônoma; as que
dependem do usuário estão marcadas **[PENDENTE: usuário]**.

## ADR-001 — Projeto separado dentro do repositório, com ambiente próprio (2026-12-24)
**Contexto:** o repositório roda pipelines em produção (Shorts, What if, true crime, postagem). Regra: não modificar
sistemas existentes sem autorização. O `.venv` atual não tem SQLAlchemy/pytest.
**Decisão:** `cortes/` com pacote próprio e `cortes/.venv` (67 MB, criado com `--no-cache-dir`). Nada em `auto/`
ou `app/` foi alterado.
**Consequências:** dependências pesadas (OpenCV, MediaPipe, cuDNN) entram só no ambiente dos workers que precisam.

## ADR-002 — SQLite (WAL) no desenvolvimento, PostgreSQL na VPS, via SQLAlchemy 2 (2026-12-24)
**Contexto:** Postgres/Redis não estão instalados; disco C: tem ~7 GB livres; Docker existe.
**Decisão:** código só com SQL portável; `CORTES_DATABASE_URL` troca para Postgres sem mudar código.
Migrações com Alembic quando o esquema estabilizar (issue FND-08); até lá, `create_all`.
**Consequências:** um único escritor por vez no SQLite; suficiente para 1 PC + poucos workers.

## ADR-003 — Fila no próprio banco, sem Redis nesta fase (2026-12-24)
**Contexto:** volume previsto é baixo (dezenas a centenas de tarefas/dia); Redis é mais um serviço para operar e
proteger; precisamos de idempotência e histórico auditável, que o banco já dá.
**Decisão:** tabela `jobs` com claim por UPDATE condicional que **reavalia o predicado de elegibilidade dentro do
próprio UPDATE**, lease com heartbeat, backoff exponencial com jitter, `dead` após N tentativas, checkpoint JSON.
**Achado durante a implementação:** a primeira versão comparava com valores lidos antes e permitiu claims
duplicados sob concorrência (teste com 4 threads). Corrigido; teste de estresse (80 tarefas × 6 threads, e 8
rodadas extras de 20×4) sem duplicatas.
**Reavaliar quando:** > ~5 workers simultâneos ou > 10k tarefas/dia → Postgres `FOR UPDATE SKIP LOCKED` ou Redis.

## ADR-004 — Sem baixador de YouTube; mídia vem de meios autorizados (2026-12-24)
**Contexto:** Developer Policies III.E.1 e ToS do YouTube vedam baixar/guardar vídeos sem autorização escrita.
**Decisão:** a ingestão aceita arquivo entregue pelo criador/licenciante (upload, link do Drive/Dropbox do
criador, pasta compartilhada) ou mídia dos nossos próprios canais. Cada arquivo guarda SHA-256 e origem.
**Consequências:** o fluxo depende de parceria com criadores; é o modelo que R3 recomenda.

## ADR-005 — Licença protege direitos autorais, não monetização: valor editorial obrigatório (2026-12-24)
**Contexto:** a política de conteúdo reutilizado do YouTube vale mesmo com permissão; Meta considera legenda/borda
baixo valor; o usuário recebeu avisos de direitos autorais em 2026-12-23 em outros canais.
**Decisão:** `check_publication` exige, para canal monetizado com fonte de terceiros, a marcação humana de
`editorial_value` (contexto/comentário/análise originais). YouTube > 60 s exige allowlist de Content ID.
**Consequências:** o modo automático não consegue publicar cortes "crus" de terceiros em canal monetizado.

## ADR-006 — Modo automático desligado por padrão e com dupla trava (2026-12-24)
Canal pode pedir `mode=auto`, mas só vale com `CORTES_ALLOW_AUTO=1`; senão cai para `semi`.

## ADR-007 — Trend Score heurístico, versionado e com componentes gravados (2026-12-24)
**Decisão:** `trend-v1` = média ponderada de componentes 0–1 (velocidade, crescimento, aceleração, engajamento,
frescor, desempenho relativo ao canal ajustado pela idade, relevância de nicho, potencial de reaproveitamento) ×
penalidade de saturação. Componentes ausentes saem e os pesos são renormalizados (`confidence`).
**Hipóteses explícitas a calibrar:** alcance ~ idade^0,5; janela de oportunidade com τ = 48 h.

## ADR-008 — Retenção de 30 dias para métricas de terceiros (2026-12-24)
`purge_third_party_metrics` apaga snapshots e notas de vídeos de fontes não próprias com mais de 30 dias.
Agregados anônimos para calibração (ex.: "vídeos com componente X > 0,8 tiveram mediana Y") são derivados
antes do expurgo e não guardam dados por vídeo (FND-09).

## ADR-009 — Transcrição: faster-whisper; GPU depende de instalar cuBLAS/cuDNN **[PENDENTE: usuário]**
**Medido em 2026-12-24 nesta máquina:** CTranslate2 4.9.2 vê a GTX 1050 Ti e aceita `int8`/`float32` (sem `float16`,
esperado na Pascal), mas falha com `cublas64_12.dll não encontrada`. CPU (i5-7500): small int8 RTF 0,53;
medium int8 RTF 1,48. Instalar `nvidia-cublas-cu12` + `nvidia-cudnn-cu12` custa ~1 GB de disco, que hoje não há.
**Decisão provisória:** CPU com `small` para análise preliminar e `medium` só nos trechos candidatos.

## ADR-010 — Painel: API FastAPI + Next.js (Fase 5)
FastAPI já é usado no repositório; Node 24 está instalado. O painel só começa quando houver dados reais para exibir.
