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

### FND-08 Migrações com Alembic — `done` (SQLite) · P1
`alembic.ini` + `migrations/` (baseline 0001 explícito, `render_as_batch` p/ SQLite). `init_db`: banco novo → upgrade;
banco antigo → stamp (ADR-024). Teste `test_migrations_match_models` (migrações == modelos) e de stamp. Banco real
marcado em 0001 (cópia antes: `cortes.antes-alembic.db`). Falta: rodar contra Postgres (só na VPS, INF-01).

### FND-09 Agregados anônimos para calibração antes do expurgo de 30 dias — `todo` · P2
Dep.: DISC-03. Critérios: agregados sem id de vídeo de terceiros; teste prova que nada por vídeo sobrevive ao TTL.

### FND-10 Gestão de disco: pasta de dados fora do C:, limpeza de temporários, cota de disco — `partial` · P0
Feito: `cortes/storage.py` + teste; `CORTES_DATA_DIR=E:/cortes-data`; a ingestão checa espaço livre antes de copiar e
aceita referência no lugar (`--in-place`). Sessão 4: `maintenance.py` — retenção (render de rejeitado > 7 dias, versões
antigas órfãs, tmp > 24 h; nunca mídia de origem nem nada fora do data_dir, teste com arquivo fora), limite
`CORTES_DATA_MAX_GB` com alerta, uso por pasta no painel, limpeza simulada/real pelo painel e tarefa diária.
Renders com versão no nome (o player do painel segura o arquivo antigo no Windows). Status: `done` exceto mover a
mídia para outro disco (INF-04, decisão do usuário). Alternativas de armazenamento: docs/10.
Critérios: recusa iniciar tarefa de mídia se o espaço livre < limite; limpeza de temporários > N h; teste com pasta temporária.
Riscos: disco atual 99% cheio.

---------------------------------------------------------------------------------------------------
## Épico DISC — Descoberta e radar autônomo (Fase 2)

Requisito de 2026-12-24 (radar autônomo): o painel deve mostrar oportunidades sem pesquisa manual. Descoberta é
independente da autorização (ADR-012). Quase tudo que "pontua" depende da emenda de métricas derivadas (ADR-011).

### DISC-01 Cliente YouTube Data API com cota — `done` · P0
channels, playlistItems, videos, search (vídeos), mostPopular, `videos:batchGetStats`, channelSections; reserva antes
da chamada; erros classificados. **Testado contra a API real** em 2026-12-24 (mostPopular BR, search, videos,
channels, batchGetStats). Testes com transporte simulado e regressão do autobloqueio do SQLite.

### DISC-02 Snapshots + Trend Score trend-v2 — `done` · P0
Linha de base por formato (Short ≤ 180 s × longo), do radar ou do histórico do canal; componentes e confiança gravados;
saturação por assuntos parecidos. Calibração com dados reais: ANL-04.

### DISC-03 Intervalos adaptativos e TTL de 30 dias — `done` · P0
Expurgo também limpa TopicSnapshot e perfis de canal com mais de 30 dias.

### DISC-04 Descoberta de canais novos por perfil de nicho — `done` · P1
`profile-add`, buscas em rodízio com orçamento por execução, vídeos em alta por categoria, perfil de canal em lote
(50 por unidade). Real: 3 buscas + 2 mostPopular → 224 vídeos e 208 canais perfilados (12 + 6 unidades).

### DISC-05 Relevância de nicho, potencial de reaproveitamento e saturação — `done` · P1
`trends/signals.py` (determinístico, sem IA: termos do perfil, termos negativos, duração, categoria, sinais de
conversa no título, proporção de vídeos longos do canal). Saturação = canais diferentes falando do mesmo assunto.

### DISC-06 Teste real da descoberta — `partial` · P0
Feito: 1º ciclo real (acima). Falta: 2º ciclo de snapshots ~1 h depois (`discover due`) para medir crescimento real, e
conferir a cota contabilizada com o Cloud Console.

### DISC-07 Confirmar baldes de cota de 2026 e `videos.batchGetStats` — `partial` · P1
`batchGetStats` confirmado (aceita `part=snippet,statistics,contentDetails`). Falta o usuário conferir no Cloud
Console os limites dos baldes `search` e `stats` (o código usa 100 e 10 000).

### DISC-08 Agendamento recorrente — `partial` · P1
`trends/periodic.py` + `cli tick`: chaves idempotentes por janela (due 15 min, sources 60, auto 360, purge 1440).
Sessão 4: `scripts/agendador.ps1` (só mostra o plano; registra com `-Registrar`) + `scripts/tick.cmd` (tick + `worker
--drain` com trava de instância única); `cli schedule-plan` simula tarefas/dia e cota por balde com os números do
banco (real: stats 288/9.000, geral 20/9.000, busca 12/90 por dia). Tarefas de publicação só entram na fila quando há
envio vencido. Falta: o usuário autorizar o registro (`-Registrar`).

### DISC-09 Assuntos e personalidades em ascensão — `done` (código) · P1
`trends/topics.py`: termos de títulos recentes, exige ≥ 2 canais, momentum, crescimento, saturação, marca "cedo"
(antes da saturação). Só roda com derivadas ligadas. Personalidades: entram como termos (nomes próprios); NER
dedicado fica para DISC-13.

### DISC-10 Aprendizado por fonte e frequência adaptativa — `done` · P1
`trends/sources.py`: qualidade EMA vinda dos Trend Scores e da revisão humana no painel; intervalo de checagem por
qualidade; `discover sources` só checa fontes vencidas. Testes em `test_autodiscover.py` e `test_api.py`.

### DISC-11 Promoção, rebaixamento e expansão automática da lista monitorada — `done` · P1
Promove candidatos (nota ≥ 45, teto do perfil); rebaixa promovidas fracas (≥ 5 amostras, qualidade < 25), nunca as
manuais; expande pelos canais em destaque das melhores (channelSections). Exige derivadas ligadas.

### DISC-12 Canais pequenos viralizando — `done` · P1
`small_channel_viral` (< 50 mil inscritos e ≥ 3× a linha de base) nas métricas e bônus na nota do candidato.

### DISC-16 Indicador próprio de assuntos com fontes externas + ordenação por contas simples — `done` · P0
ADR-021 / R6. `trends/external.py`: Google Trends RSS BR e top de podcasts da Apple BR funcionando (coleta real em
2026-12-25: 10 assuntos, 100 podcasts); Wikimedia responde 403 sem contato no User-Agent (falta `CORTES_HTTP_CONTACT`,
decisão do usuário). Nota própria = posição na fonte + momento contra a nossa série; seção separada no painel com o
aviso "não é do YouTube". Termos externos podem virar busca no YouTube (`state.external_searches`). Radar sem emenda
ordena por média de views/h, views/h recentes, views ganhas, views, comentários ou data (permitido pelo guia oficial).

### DISC-13 Emenda de métricas derivadas do YouTube — `blocked` · P0 (para o radar autônomo completo)
Atualizado em 2026-12-25 (R6): existe caminho formal desde 2026-06-01 (Developer Policies III.L, formulário de
auditoria, Seção 5 "Analytics & Reporting"; aceita pessoa física; pede política de privacidade publicada, página com
link para ela, capturas/screencast do painel e "significant independent value"). Prazo/custo/chance: NÃO CONFIRMADOS.
Bloqueio: decisão e pedido do usuário (formulário de auditoria, caso "Analytics & Reporting"). Afeta DISC-02, 09,
10, 11, 12 em produção. Até lá: `CORTES_YT_DERIVED_METRICS=0`, radar com dados brutos.

### DISC-15 Filtro de idioma no radar — `done` · P1
Idioma = o declarado pelo YouTube (`defaultAudioLanguage`/`defaultLanguage`, só o idioma-base: "pt-PT" = "pt")
conferido com o título e as tags (escrita não latina; palavras funcionais; ã/õ × ñ/¿/¡). O texto só contraria o
declarado com sinal forte. Fora do idioma do perfil: `status=off_language`, sem medições (não gasta cota), canal
não é perfilado, fora dos assuntos; desconhecido NÃO é filtrado. Painel: coluna Idioma (com o porquê) e opção
"Outros idiomas". `discover lang` refaz a decisão sem API (perfil com "pt,en" aceita os dois). Real: 340 vídeos →
150 em pt + 1 desconhecido no radar, 189 fora; 2 vídeos brasileiros declarados "ja"/"en-US" recuperados pelo texto;
nenhum vídeo declarado pt tirado. Limite: título só com nomes próprios fica com o declarado; cirílico vira "ru".

### DISC-14 NER de personalidades e agrupamento semântico de assuntos — `todo` · P2
Hoje assuntos são termos; juntar variações ("Milei", "Javier Milei") com embeddings locais ou IA barata.

---------------------------------------------------------------------------------------------------
## Épico TRX — Transcrição (Fase 3)
- **TRX-01** Ingestão de mídia autorizada — `done` P0. `media/ingest.py`: `can_process` obrigatório (recusa
  auditada), SHA-256 idempotente, probe, checagem de disco, cópia ou referência no lugar. CLI `ingest`. Real: mídia #1.
- **TRX-02** Transcrição em 2 passos com cache — `done` P0. `small` no vídeo inteiro (cache por mídia+modelo, parcial
  a cada 60 s, retomada); `medium` só na janela do corte antes do render. Real: 795 s em 470 s (RTF 0,59), pico 1,1 GB.
- **TRX-03** GPU para Whisper — `blocked` P1. Precisa de autorização para instalar cuBLAS/cuDNN e de espaço; a 1070
  ainda não está instalada. A config já aceita `CORTES_WHISPER_DEVICE=cuda`.
- **TRX-04** Timestamps por palavra — `done` P1 (faster-whisper `word_timestamps`). Medir erro contra referência
  manual e avaliar WhisperX PT: `todo` P2.
- **TRX-05** Diarização — `partial` P1. Hoje: falante ativo pela boca no vídeo (EDT-03) e participantes pelo mapa da IA.
  pyannote community-1 precisa de token do Hugging Face (usuário) e de PyTorch (~2 GB, autorização).
- **TRX-06** Pausas e silêncios — `done` P2 (unidades fecham em pausa ≥ 0,85 s; EDL remove pausas > 0,45 s). Risadas: `todo`.
- **TRX-07** Mudança de assunto — `done` P2 (TextTiling léxico, `analysis/segment.py`). Embeddings: `todo` P2.

## Épico SEL — Seleção de cortes (Fase 3)
- **SEL-01** Camada de provedores de IA — `done` P0. Gemini (REST, JSON schema), Anthropic, OpenAI-compatível e
  Ollama; cadeia reserva, cache, orçamento, custo estimado, registro em `llm_calls`. Real: Gemini. Anthropic, OpenAI e
  Ollama só com testes de contrato (sem chave/servidor). Chave própria: ADR-015.
- **SEL-02** Unidades de frase e janelas sem cortar fala — `done` P0.
- **SEL-03** Mapa do vídeo + propostas validadas — `done` P0 (pydantic; teste garante campos `title` no schema).
- **SEL-04** Viral Score viral-v1 — `done` P0 (rubrica + ajuste determinístico, componentes gravados).
- **SEL-05** 2ª avaliação independente com veto — `done` P1.
- **SEL-06** Defesa contra injeção de prompt — `done` P0 (delimitadores, preâmbulo de segurança, flag no mapa,
  teste com transcrição maliciosa).
- **SEL-07** Contexto para quem nunca viu o original — `done` P1 (`context_note`, hook, critério "autossuficiente" na
  rubrica e na avaliação). Medir com espectadores reais: ANL.
- **SEL-08** Calibração da rubrica e dos limiares — `todo` P1 (precisa de publicações; ANL-04).
- **SEL-09** Bordas determinísticas — `done` P1. Marcador de discurso no começo ("E", "Então", "Só que") é cortado;
  busca perto da escolha da IA mexe só na borda com problema, mantém ≥ 50% do trecho e ≤ 50% de material novo.
  Real: o corte da menstruação ganhou fim em final de frase sem perder a pergunta de abertura (avaliador 85 → 100).
- **SEL-10** Seleção evita trechos sem ninguém em cena — `done` P0. Varredura do vídeo inteiro a 2 qps (YuNet, em
  cache por sha256; 120 s num vídeo de 13 min, VP9 na CPU); trechos ≥ 3 s sem gente viram restrição no prompt e no
  código (proposta e ajuste do avaliador); proposta que encosta é encurtada ou rejeitada. Real: a IA propôs de novo
  o trecho com a animação do curta e o código cortou fora. Desliga sozinho em vídeo de formato sem rosto (< 15%).
  Mesma varredura pega **inserção em outro formato** (barras pretas laterais ou em cima/embaixo): real, um trecho de
  arquivo 4:3 de outro programa, com criança em cena (109–139 s), que o detector de rosto não pegava. Desliga se a
  fonte inteira tem barras. Terceiros com rosto no MESMO formato: SEL-11. "Sem rosto" pode ser B-roll próprio
  (aí a revisão humana libera).
- **SEL-11** Terceiros com rosto no mesmo formato — `done` P1. A mesma varredura tira a identidade de cada rosto de
  frente (SFace, OpenCV Zoo, Apache-2.0, 38,7 MB, CPU; só compara rostos do próprio vídeo, não identifica ninguém)
  e uma assinatura de cores do cenário sem as pessoas. Elenco = quem aparece ≥ 15 s espalhado por ≥ 2 min. Trecho
  ≥ 3 s com gente, sem o elenco, num cenário onde o elenco nunca aparece → bloqueado (prompt + código) e alerta no
  QA do render. Real: no vídeo original, 0 falso alarme em 13 min; numa cópia de teste com o arquivo de outro
  programa recortado em tela cheia (sem barras), as barras não pegam nada e a nova checagem marca 109,5–140,0 s
  (a inserção é 109,5–139,5). Custo: varredura 97 → 129 s. Sem o modelo, fica "indisponível" e as outras seguem.

## Épico EDT — Produção (Fase 4)
- **EDT-01** Análise de vídeo + troca de plano — `done` P0 (histograma + diferença de pixels, calibrado em vídeo real).
- **EDT-02** Rosto + rastreamento + câmera suavizada — `done` P0.
- **EDT-03** Falante ativo e layouts single/split/fit — `done` P1 (heurística de boca; diarização de áudio: TRX-05).
  Plano aberto: faixas por distância (rosto pequeno não fragmenta mais: 38 → 12 faixas num corte real), split com
  zoom até 1,8× quando os dois rostos são pequenos, recorte de grupo no plano muito aberto só com ≥ 2 pessoas vistas.
- **EDT-08** Detecção multiescala no plano muito aberto — `done` P2. Plano sem pessoa enquadrável estável ganha um
  2º passe na resolução original (1920 px, 2 qps, até 16 quadros por plano). Medido no vídeo real: as duas pessoas
  apareciam em 0/13 e 2/18 quadros a 640 px e em 13/13 e 18/18 a 1920 px, sem rosto falso em close, animação ou
  imagem de arquivo. Duas pessoas distantes → split com zoom; juntas → recorte de grupo; uma só → fit. Custo real:
  +2,8 a 5,6 s por corte. Sem API nem modelo novo (o mesmo YuNet).
- **EDT-04** Áudio: loudnorm 2 passos −14 LUFS, pausas removidas — `done` P1. Denoise: `todo` P2.
- **EDT-05** Legendas ASS por palavra, destaque, área segura, hook e crédito — `done` P0. Presets por canal: `todo` P1.
- **EDT-06** Render 1080×1920 NVENC (libx264 reserva) — `done` P0.
- **EDT-07** B-roll, emojis, zoom de ênfase — `todo` P2 (R4: ganho incerto; avaliar com dados).
- **QA-01** Quality Score — `done` P0 (loudness, pico, frames pretos, silêncios, duração, cobertura de rosto, legendas
  na área segura, começo/fim de frase).
- **DUP-01** Deduplicação — `partial` P1. Feito: sobreposição de tempo e similaridade de texto entre cortes do mesmo
  vídeo; SHA-256 de mídia. Falta: pHash e duplicados entre vídeos diferentes.

## Épico PUB — Operação (Fase 5)
- **PUB-01** Tabela `publications` + adaptador Upload-Post — `done` (simulado; envio real NÃO testado) P0. ADR-023.
  `publishing/uploadpost.py` (padrões copiados de `app/services/upload_post.py` e `auto/postagem.py`, sem importar nem
  alterar) e `publishing/queue.py`: filas por rede, agendamento, retentativas com espera exponencial, idempotência
  (único por corte/canal/rede + request_id antes do envio + "sending" antes do POST), incerto nunca reenviado sem
  conferir. Testado com `httpx.MockTransport` (dublê): cabeçalho Apikey, request_id no formulário, sucesso, timeout →
  incerto → conferência sem reenvio. Envio REAL ao Upload-Post: nunca feito (publicação desligada).
- **PUB-02** Direitos no envio + limites — `done` P0. Trava na criação e de novo antes do envio; corte aprovado e sem
  edição posterior; por canal/rede/dia, intervalo mínimo, cota mensal configurável.
- **PUB-03** Títulos/descrições/hashtags/crédito — `done` P1. Editáveis no painel; montagem por rede com limites
  (TikTok/Instagram: legenda única; YouTube: título 100 + descrição); crédito da licença sempre incluído.
- **PUB-04** Alertas e pausa automática — `done` P1. Erro com cara de reivindicação/strike → canal pausado + alerta
  crítico; registro manual de reivindicação pelo painel; despausar exige motivo.
- **CPY-04** Revogação — `done` P1. Revogar cancela a fila da licença e lista o que já saiu (alerta crítico).
- **PART-01** Possíveis parceiros — `done` P1. ADR-026. Fatos e critérios, sem nota; painel com link, nicho,
  frequência, justificativa, status/notas manuais; nenhum contato automático. Real (cópia do banco): 8 criadores.
- **UI-01** API FastAPI local — `done` P0 (`cortes/api/app.py`, 13 testes, ADR-013).
- **UI-02** Painel — `done` P0 (sessão 4). Login (ADR-022); mídia (pasta de entrada, dar entrada, transcrever,
  analisar); cortes com filtros (status, nicho, fonte, assunto, texto, QA) e editor (prévia renderizada + origem,
  bordas com "posição do vídeo", transcrição clicável, título/gancho/descrição/hashtags, correção de legenda palavra
  por palavra, estilo, canal, enquadramento, renderizar de novo, aprovar com "valor editorial", agendar publicação);
  publicações; parceiros; assuntos externos; fontes + licenças (com arquivo de evidência e revogação); canais (estilo
  de legenda, contas, limites, despausar, reivindicação), usuários, disco e auditoria; tarefas com cancelar/repetir e
  "rodar agora". O painel inicia o worker junto. Falta: calendário visual de publicações.

## Épico ANL — Otimização (Fase 6)
- **ANL-01** Coleta de métricas (YouTube Analytics, Upload-Post, IG Insights) — `todo` P0 (precisa de OAuth dos canais).
- **ANL-02** Relatórios de correlação com intervalo de confiança — `todo` P1.
- **ANL-03** Experimentos A/B controlados — `todo` P1.
- **ANL-04** Calibração do Viral/Trend Score — `todo` P1 (precisa de ≥ ~50 publicações por canal).
- **COST-01** Orçamento diário/mensal por canal e estimativa por vídeo — `partial` P1 (orçamento diário de IA e custo
  estimado por chamada já existem).

## Épico SEC / INF — transversais
- **SEC-01..07** ver docs/12 — `partial`. Feito: conteúdo externo como não confiável (SEL-06), segredos só em `.env`
  ignorado pelo git, painel com login/papéis/CSRF por sessão/CSP/Host (ADR-022), auditoria com o usuário da sessão,
  filtro que tira chaves/tokens/senhas de todo log (`logsafe.py`, depois do vazamento pelo log do httpx), chave do
  YouTube e do Upload-Post só em cabeçalho. Revisão independente de segurança: ver PROGRESS (sessão 4).
- **LLM-02** Cadeia de IA gratuita com fallback — `done` P1. ADR-025 / R7. Groq, OpenRouter, Cloudflare, llama.cpp
  (Vulkan) e Ollama; provedor sem chave fica fora; teto local por provedor; limite de tamanho; `gemini-3.5-flash`
  bloqueado no código; licença decide se a transcrição pode sair da máquina. Chaves gratuitas: decisão do usuário.
- **INF-01** Docker Compose da VPS (postgres, api, worker-vps) — `todo` P1.
- **INF-02** Protocolo HTTP para workers remotos (mesma semântica de lease) — `todo` P1. Incluir: lease calculado com o relógio do servidor/banco (`func.now()`), não do worker, para tolerar diferença de relógio entre máquinas (achado da revisão de 2026-12-24).
- **INF-03** Conferir PyTorch/CUDA compatível com sm_61 antes de instalar pyannote/WhisperX — `todo` P1.
- **INF-04** Armazenamento: mover mídia e renders para disco com espaço — `blocked` P1 (decisão do usuário; docs/10).
