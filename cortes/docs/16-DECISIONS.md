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
**Atualizado em 2026-12-24 (sessão 2):** substituído pelo ADR-013.

## ADR-011 — Trava de métricas derivadas da YouTube API, desligada por padrão **[PENDENTE: usuário]** (2026-12-24)
**Contexto:** a pesquisa R5 achou na política III.E.4.h das Developer Policies a proibição de "create new or derived
data or metrics" com dados da API, salvo para quem aderiu à emenda de métricas derivadas ("Analytics & Reporting",
via formulário de auditoria). O guia oficial cita como inaceitável "Calculate and assign custom scores to channels".
O Trend Score, a comparação com o histórico do canal, a saturação e a pontuação de candidatos são exatamente isso.
**Decisão:** `CORTES_YT_DERIVED_METRICS` (padrão `0`). Desligada, o radar só usa dados brutos e cálculos simples
que o guia lista como aceitáveis (views ganhas, média de views por hora, gráfico de crescimento). Também não cria
assuntos, não pontua candidatos e não promove fontes sozinho. Ligada, tudo funciona e o painel marca as notas como
"métrica própria, não é do YouTube". Os testes rodam com a trava ligada (fixture `_derived_on`) para cobrir o código.
**Consequências:** o radar autônomo completo (aprender fontes, promover, rebaixar, achar assuntos) só opera de
verdade depois que o usuário pedir a emenda e ela for aprovada. Até lá, o radar descobre e mostra dados brutos.
Retenção: mesmo com a emenda, o TTL de 30 dias continua para dados de terceiros obtidos sem OAuth.

## ADR-012 — Radar autônomo: descoberta separada da autorização (2026-12-24)
**Contexto:** o usuário quer abrir o painel e achar oportunidades sem pesquisar. "O sistema pode identificar
oportunidades em qualquer canal público, mas somente produzir e publicar cortes de fontes devidamente autorizadas."
**Decisão:** quatro etapas sem atalhos entre si:
1. **Descoberta** (`trends/autodiscover.py`, `trends/sources.py`): perfis de descoberta (nicho, palavras, região,
   categorias) rodam buscas em rodízio e vídeos em alta. Canais encontrados entram como candidatos, com perfil
   (inscritos, proporção de vídeos longos) e nota de candidato. Promoção automática a "monitorado" exige
   derivadas ligadas e nota ≥ 45, até o teto de fontes do perfil. Expansão pelos canais em destaque das melhores
   fontes (channelSections, 1 unidade). Frequência de checagem adaptativa pela qualidade aprendida da fonte (3 h
   sem histórico; 1 h boa; 6 h média; 24 h fraca). Fontes promovidas automaticamente com ≥ 5 amostras e qualidade
   < 25 são rebaixadas; fontes cadastradas à mão nunca são rebaixadas sozinhas. Canal pequeno (< 50 mil inscritos)
   com vídeo ≥ 3× a própria linha de base ganha sinal `small_channel_viral` e bônus de 10.
2. **Autorização** (`rights.py`, `license-add`): humana, com evidência. Nenhum código de descoberta cria licença.
3. **Produção** (`media/ingest.py`): `can_process` é obrigatório na ingestão; sem licença, nem o arquivo entra.
4. **Publicação** (Fase 5): `check_publication` refeito no envio; publicação externa desligada nesta fase.
**Aprendizado:** a qualidade da fonte (EMA 0,25) vem dos Trend Scores dos vídeos dela e da revisão humana dos cortes
(aprovar = 100 com peso 2; rejeitar = 20), contada uma vez por transição de status.
**Cota:** buscas em balde próprio (`youtube.search`, 100/dia), estatísticas em lote (`youtube.stats`,
`videos:batchGetStats`, confirmado com a chave real), resto no balde geral de 10 mil.

## ADR-013 — Painel em FastAPI + JavaScript puro, sem Next.js (2026-12-24)
**Contexto:** ADR-010 previa Next.js. O disco C: tem ~10 GB livres e `node_modules` de um app Next passa de 300 MB;
o painel é de uso interno e local.
**Decisão:** `cortes/api/app.py` (FastAPI) serve a API e `cortes/web/` (HTML, CSS e JS sem build, sem CDN). Escuta
só em 127.0.0.1 por padrão, rejeita Host desconhecido (DNS rebinding), exige JSON e mesma origem em POST (CSRF),
CSP estrita, todo dado entra no DOM por `textContent`, arquivos servidos só dentro de `data_dir`.
**Consequências:** sem login nesta fase. Acesso remoto exige VPN (Tailscale já instalado) e um mecanismo de
autenticação antes de abrir para outra rede. Reavaliar Next.js se o produto virar SaaS (Fase 7).

## ADR-014 — Transcrição: áudio decodificado pelo ffmpeg (2026-12-24)
**Contexto:** faster-whisper 1.2.1 chama PyAV com `metadata_errors`, que o PyAV 19 não aceita mais (TypeError).
**Decisão:** `transcribe/whisper.py` decodifica com o ffmpeg do imageio-ffmpeg direto para numpy float32 16 kHz mono
e passa o array ao modelo. Também permite transcrever só uma janela (refino dos candidatos com `medium`).
**Consequências:** não depende da versão do PyAV; o PyAV fica só para `probe`.

## ADR-015 — Camada de IA: cadeias de modelos, cache determinístico e chave compartilhada **[PENDENTE: usuário]** (2026-12-24)
**Contexto:** a única chave disponível é a do Gemini em `config.toml`, do nível gratuito e compartilhada com os
pipelines em produção. O nível gratuito dá **20 requisições por dia por modelo e por projeto**
(`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, medido pelo erro 429 real) e pode usar o conteúdo enviado
para melhorar os produtos do Google.
**Decisão:** `llm/router.py` com papéis (`main`, `judge`) e cadeia de modelos reserva por papel; 429 diário passa
ao próximo modelo; 429 com `retryDelay` ≤ 90 s espera; 503 tenta 1 vez de novo; 404 pula. Cache por hash do pedido
consultado em toda a cadeia (delimitadores do conteúdo não confiável derivados do sha256, para o cache funcionar).
Orçamento diário (`CORTES_LLM_MAX_CALLS_DAY` = 80, `CORTES_LLM_MAX_USD_DAY` = 2). O avaliador usa um modelo diferente
do proponente. **`gemini-3.5-flash` fica fora das cadeias**, porque é o modelo de roteiros da produção; houve 2
chamadas a ele antes dessa exclusão.
**Pendente:** chave própria e paga para a plataforma (separa a cota da produção e evita o uso de conteúdo de
parceiros para treino). Sem isso, não enviar material licenciado de parceiros pela chave gratuita.

## ADR-016 — Consentimento de imagem só na publicação (2026-12-24)
**Contexto:** a v1 exigia consentimento das pessoas em `can_process`. A lei (CC art. 20) trata de divulgação; R5.
**Decisão:** `can_process` exige só licença de reutilização válida. O consentimento é checado em `check_publication`:
obrigatório em canal monetizado (`[oficial:consent_commercial]`); política do projeto em canal não monetizado.
**Consequências:** dá para transcrever, analisar e renderizar para revisão interna material licenciado mesmo antes de
reunir os consentimentos; nada sai sem eles.

## ADR-017 — Seleção de cortes: mapa → propostas → regras → avaliador independente com veto (2026-12-24)
**Contexto:** pesquisa R4 (OpusClip, Vizard, Klap, estudos de retenção, LLM-as-judge).
**Decisão:** frases com tempo por palavra viram unidades `[uN mm:ss]`; fronteiras de assunto por TextTiling. Uma
chamada faz o mapa do vídeo (resumo, participantes, capítulos, trechos de terceiros, tentativa de injeção). Outra
propõe cortes por IDs de unidade (o corte nunca parte uma frase), com análise antes da nota da rubrica 1–5. O código
aplica ajuste determinístico (−15 a +5: duração, começo no meio de raciocínio, final sem conclusão) e deduplica
(sobreposição > 0,5 ou texto > 0,6). O avaliador vê os cortes embaralhados, sem as notas, e responde manter,
ajustar ou descartar. Nota do avaliador < 50 descarta mesmo com Viral alto. Nota final = 0,6 Viral + 0,4 avaliador.
**Hipóteses a calibrar** com dados de publicação (ANL-04): pesos da rubrica, limiar de 58, veto em 50.

## ADR-018 — Edição: visão leve na CPU, render com NVENC (2026-12-24)
**Decisão:** YuNet (OpenCV, 230 KB, MIT) a 8 fps em 640 px; troca de plano por histograma **ou** diferença de pixels
(o 2º sinal entrou depois de um erro real: fundo verde igual no close e no plano aberto); faixas por IoU; falante pelo
movimento da boca. Câmera com histerese (tomada ≥ 1,5 s, novo falante ≥ 0,8 s), zona morta e suavização; layouts
single, split (só com alternância rápida real) e fit (sem rosto ou plano largo). Pausas > 0,45 s viram 0,20 s, na
grade de quadros. Loudnorm em 2 passos (−14 LUFS, −1,5 dBTP). Legendas ASS por palavra (Montserrat, OFL) na área
segura. Render: ffmpeg decodifica → OpenCV compõe → ffmpeg codifica com NVENC (libx264 se não houver).
**Hardware:** CPU para Whisper e visão; a GTX 1050 Ti só codifica. Quando a GTX 1070 for instalada: NVENC igual;
Whisper na GPU depende de cuBLAS/cuDNN (TRX-03), que exigem autorização e espaço em disco.

## ADR-019 — Seleção evita trechos sem ninguém em cena; bordas corrigidas pelo código (2026-12-24)
**Contexto:** o corte 11 da demo levou 8,5 s da animação do curta comentado. A IA só lê a transcrição e não vê a
imagem; o QA só alertava depois do render. Dois cortes começavam com "E"/"Então" e um terminava no meio da frase.
**Decisão:** antes da seleção, o vídeo inteiro é amostrado a 2 qps com o mesmo detector do render; trechos ≥ 3 s sem
ninguém em cena viram (a) aviso no prompt de propostas, fora do bloco não confiável porque vem do código, e (b) trava
no código: nenhum corte, nem o ajustado pelo avaliador, contém ≥ 1 s deles. A trava é do código, não do prompt (na
rodada real a IA ignorou o aviso). Marcador de discurso inicial é cortado; a borda com problema é procurada em ±2
unidades, a outra fica (é escolha editorial: ex. a pergunta que abre o tema). Desligado em vídeo com < 50% de gente
em cena (tela, slides), registrado em `analysis.stats.visual_check`. A mesma varredura marca trechos ≥ 3 s com
barras pretas (imagem de arquivo 4:3, cinema), porque inserção de terceiros COM gente passava (caso real). Barras em
mais de 50% do vídeo = formato da fonte, não inserção. Render com respiro de 0,05 s/0,30 s em volta das palavras,
limitado pelas palavras vizinhas que ficaram fora (a última palavra com duração ~0 do whisper era engolida).
**Adendo (EDT-08):** plano sem pessoa enquadrável estável recebe 2º passe do mesmo detector na resolução original
(só nesses planos, por custo: ~240 ms/quadro contra ~46 ms a 640 px).
**Adendo (SEL-11, terceiros com rosto no mesmo formato):** a varredura passa a guardar a identidade de cada rosto
de frente e com detecção confiável (SFace; perfil, nuca e desenho ficam de fora porque dão vetores parecidos entre si
e formavam uma "pessoa" que aparecia no vídeo todo — caso real) e a cor do cenário sem as pessoas (matiz×saturação +
brilho dos tons sem cor, sem pixels escuros; a 1ª versão, histograma H-S com correlação, achava a reportagem da praia
0,7–0,93 parecida com o estúdio por causa das barras e dos tons sem cor). Trecho bloqueado = gente em cena, nenhum
rosto do elenco, cenário com semelhança < 0,75 a qualquer quadro do elenco. Medido: estúdio 0,82–0,90, inserção
0,31–0,72. Identidade sozinha erraria com o elenco de perfil; cenário sozinho erraria em vídeo com troca de lugar.
Limites: inserção de terceiros num cenário parecido com o do elenco, ou com o próprio elenco (ex.: o apresentador em
outro programa), passa; trecho de terceiros com > 15 s de uma pessoa espalhada por > 2 min vira "elenco".
**Regra do projeto, não exigência oficial:** "sem rosto", "barras" e "gente de fora do elenco" são só indício de material de terceiros; a decisão de
direitos continua com a licença (ADR-013) e a revisão humana. O QA do render mantém o alerta.

## ADR-020 — Filtro de idioma do radar: declarado conferido com o texto (2026-12-25)
**Contexto:** a busca com `regionCode=BR` e `relevanceLanguage=pt` e o mostPopular do Brasil trazem muito conteúdo
estrangeiro (no radar real: 189 de 340 vídeos). O idioma declarado pelo criador ajuda mas falha: "pt-PT" em quase
todo vídeo brasileiro (padrão do canal), vlog brasileiro declarado "ja", vídeo brasileiro declarado "en-US".
**Decisão:** sem dependência nova nem IA. Vale o idioma-base declarado; o texto (escrita, palavras funcionais,
ã/õ, ñ/¿/¡) só o contraria com ≥ 3 pontos e 3× o 2º idioma. Desconhecido fica no radar (filtrar no escuro esconde
oportunidade). Fora do idioma: sem medições e sem perfil de canal (economia de cota), reversível por `discover
lang` se o perfil mudar. Vídeo já licenciado/baixado nunca muda de status por idioma.
**Regra do projeto, não exigência oficial.** Título e tags continuam sendo dados não confiáveis (só contados).
