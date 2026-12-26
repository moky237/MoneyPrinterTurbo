# Diário de progresso

Leia isto primeiro ao retomar o trabalho. Depois: `backlog/BACKLOG.md` (status por issue) e `docs/16-DECISIONS.md`.

## Como retomar
```bash
cd c:/MoneyPrinterTurbo/cortes
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m cortes.cli --help
```
Ambiente próprio em `cortes/.venv` (não usar o `.venv` da raiz, que é dos pipelines em produção).
Dependências fixadas em `requirements.txt` (atenção: `imageio-ffmpeg==0.6.0`, ver ADR-018/doc 06). Chaves em
`cortes/.env` (fora do git): `CORTES_YOUTUBE_API_KEY`, `CORTES_GEMINI_API_KEY`, `CORTES_DATA_DIR=E:/cortes-data`.
Painel: `.venv/Scripts/python.exe -m cortes.cli panel` → http://127.0.0.1:8765 (só local).
Demo: `ingest` → `transcribe` → `analyze` → `render` (ver "Demo ponta a ponta" abaixo).
Desde a sessão 4: o painel pede login (o 1º administrador é criado na própria tela, só a partir do 127.0.0.1, ou
`cli user-add`); o painel já sobe o worker junto (`panel --no-worker` para não subir); esquema do banco por Alembic
(`init-db` faz upgrade/stamp sozinho; mudou modelo → `alembic revision --autogenerate` + o teste de paridade acusa).

## 2026-12-25 — Sessão 4 (operação pelo painel, publicação simulada, radar externo, parceiros, IA gratuita)

### Feito (tudo com teste; suíte: 183 passed)
- **Radar sem emenda (DISC-13/16, ADR-021, R6).** Pesquisa na política oficial: sem a emenda de métricas derivadas
  é permitido ordenar/mostrar contas simples só com dados do YouTube (views, views ganhas, média por hora); proibido
  nota/ranking próprio, inferir assunto e misturar com outras fontes. O radar ganhou ordenação por essas contas e uma
  seção separada com **indicador próprio de fontes externas** (Google Trends RSS BR, top podcasts Apple BR; Wikimedia
  precisa de contato no User-Agent). A emenda tem caminho formal (formulário de auditoria, seção 5) — pendente do
  usuário (política de privacidade, página, screencast).
- **Painel completo (UI-02).** Login com papéis (admin/revisor/leitura), CSRF por sessão, bloqueio após 5 falhas,
  auditoria com o usuário real. Abas novas: Mídia, Publicações, Parceiros, Canais/admin. Editor de corte: prévia,
  bordas por palavra, transcrição clicável, títulos/descrição/hashtags, correção de legenda palavra por palavra,
  5 estilos (por canal ou por corte), renderizar de novo (versão nova do arquivo), aprovar só depois de renderizar
  o que foi editado, checklist de referência por corte. Licenças com arquivo de evidência e revogação pelo painel.
- **Publicação (PUB-01..04, CPY-04, ADR-023)** em modo SIMULADO: fila por rede, agenda, limites, retentativa,
  idempotência, "incerto" nunca reenviado sem conferir, pausa automática e alerta crítico em reivindicação,
  revogação cancela a fila. Cliente Upload-Post próprio (padrões copiados de `app/` e `auto/`, sem tocar neles),
  testado só com dublê HTTP. Envio real exige `CORTES_PUBLISH_ENABLED=1` + `CORTES_UPLOADPOST_API_KEY` + canal habilitado — nada disso feito.
- **Parceiros (PART-01, ADR-026):** fatos + critérios (frequência, engajamento, crescimento, sem canal de cortes,
  duração, idioma), sem nota; nenhum contato automático.
- **IA gratuita (LLM-02, ADR-025, R7):** cadeia com Groq/OpenRouter/Cloudflare/llama.cpp/Ollama (ficam fora sem
  chave), teto diário e limite de tamanho por provedor, `gemini-3.5-flash` bloqueado no código, licença decide se a
  transcrição pode ir para IA externa (`allow_external_ai`).
- **Infra (DISC-08, FND-08, FND-10):** Alembic; agendador do Windows preparado e simulado (não registrado);
  `schedule-plan` com cota real; limpeza/retenção/limite de disco; worker com trava de instância única.
- **Segurança:** filtro que remove chaves/tokens/senhas de qualquer log (o log do httpx tinha exposto a chave do
  YouTube — trocar a chave é pendência do usuário); revisão independente (ver abaixo).
- **QA com checklist do mercado (R8):** cada render ganha 12 critérios mensuráveis (1ª palavra, frase inteira,
  duração, palavras por página, tamanho da letra, pausas, loudness, área segura, título/crédito, gancho) com origem
  [OBS]/[DOC]/[NOSSO]. Legenda padrão passou para 4 palavras por página (era 5).

### Revisão independente de segurança (subagente, sem acesso ao meu raciocínio) — 13 achados, todos corrigidos
Cada um com teste de regressão em `tests/test_ops.py` (seção "revisão de segurança").
1. **Alto (reproduzido):** cancelar/pausar durante um lote de envio não parava o item seguinte (sessão com estado
   velho). → reivindicação atômica `UPDATE ... WHERE status=anterior`, sessão nova por publicação, canal relido antes
   do POST, cancelamento atômico.
2. **Alto:** dois workers (o do painel e o do agendador) podiam enviar a mesma linha. → reivindicação atômica +
   trava de processo "publisher" + não enfileira lote novo da rede com um aberto.
3. **Médio-alto:** envio incerto podia ser reenviado (erro 5xx na consulta virava "não saiu"; após 6 h reenviava).
   → 401/429/5xx = sem sinal; nada reenvia sozinho: alerta e botão "Saiu / Não saiu" no painel; coluna
   `maybe_live` impede reagendar sem conferência (migração 0002).
4. Revisor podia repetir/cancelar tarefas e disparar análise por IA. → só administrador.
5. Licença criada pelo painel liberava IA externa sem perguntar. → padrão NÃO (pelo painel e `--allow-external-ai`
   na CLI); vale a licença ativa mais restritiva.
6. Tempo de login revelava se o usuário existe. → hash fictício com as mesmas iterações.
7. Bloqueio de login burlável (pedidos paralelos, troca de IP, X-Forwarded-For do uvicorn) e primeiro acesso por
   proxy local. → login serializado, bloqueio por usuário em qualquer IP, `proxy_headers=False`, primeiro acesso
   exige o código de uso único de `E:/cortes-data/setup-token.txt` (também impresso no terminal do painel).
8. Sem como desativar usuário/derrubar sessão. → `PATCH /api/users/{id}` + botões (desativar, nova senha).
9. Editar o texto depois de aprovar não pedia nova aprovação. → tira a aprovação; texto montado na hora do envio.
10. Limites contavam `updated_at` e dia UTC. → `sent_at` e dia/mês no fuso de São Paulo (`CORTES_TZ`).
11. `--host 0.0.0.0` quebrava o filtro de Host. → `--allowed-host`.
12. Caminho UNC na entrada de mídia faria o Windows contatar outro servidor. → recusado antes de resolver.
13. Erros de tarefa/publicação sem filtro de segredos na API; link do Trends sem codificação. → corrigidos.

### Rodada de qualidade com material autorizado
- 4 entrevistas CC BY 3.0 da TV Brasil/EBC via Wikimedia Commons (licenças #2–#5, evidência em
  `E:/cortes-data/evidence/commons/`): Verissimo, café x morfina, Matheus Leitão, Kasuo Okubo.
- Tempos reais: transcrição CPU small 761–2243 s por vídeo de 25–29 min; análise 621–840 s; render 1558–2143 s
  (11–12 cortes, NVENC, ~1,5–2 min por corte). 63 cortes renderizados; QA técnico 92–100.
- **Publicação REAL autorizada pelo usuário no chat (2026-12-25)**: canal `conta3` = YouTube "pirok moky"
  (perfil Conta3 do Upload-Post), público, sem monetização, regra de consentimento (NOSSO) desligada nesse canal
  por decisão dele, aprovação em lote por ele. 10 no ar (links em Publicações). 17 barrados: 9 pela cota diária do
  projeto Google do Upload-Post (status "retryable": a doc não diz se ele reenvia sozinho) e 8 pelo limite do canal
  novo. O usuário vai postar à mão: lista em `E:/cortes-data/ops/postagem-manual.md` (ordem alternada, 6 cortes
  marcados para NÃO postar). Script de levas: `E:/cortes-data/ops/pub_batch.py` (sem agendamento ativo).
- **Retorno do usuário**: "os vídeos ficaram muito repetidos, alguns não deram pra entender, só entendi por ter
  lido o contexto". Causa: deduplicação só por sobreposição/texto; juiz deixava passar "faz sentido sozinho" 3;
  8 dos 10 publicados eram da mesma entrevista. Correções (viral-v2): agrupamento de assunto repetido (IA + regra)
  com o melhor de cada assunto; `max_clips`=6 por vídeo; juiz vê o gancho da tela, rubrica explícita de contexto,
  `missing_context`, corte só com nota ≥ 4; gancho deve situar quem fala; fila com no máximo 2 cortes do mesmo vídeo
  de origem por dia (`CORTES_PUB_MAX_PER_VIDEO_DAY`/`max_per_source_video_per_day`). 201+ testes passando.
- Limite conhecido: o juiz atual (gemini-3.1-flash-lite) ainda dá 5 a quase tudo; na reavaliação dos 17 pendentes
  só pegou 2 sem contexto. Juiz mais forte depende da chave Groq (gpt-oss-120b) ou de modelo maior. Falta comparar
  com OpusClip/Captions/Submagic e cobrir os 5 tipos pedidos com avaliação humana.

## 2026-12-24 — Sessão 3 (seleção evita inserções de terceiros; bordas; plano aberto)

### Feito
- **SEL-10 — seleção evita inserções.** Varredura do vídeo inteiro a 2 qps (YuNet + barras pretas), em cache por
  sha256 (`E:/cortes-data/vision/`). Trechos ≥ 3 s **sem ninguém em cena** ou **em outro formato** (barras pretas:
  imagem de arquivo 4:3, cinema) viram aviso no prompt e trava no código (proposta e ajuste do avaliador; tolerância
  de 1 s somada). Vídeo real: 7 trechos sem gente (vinheta, livro com ilustração de terceira, animação do curta,
  créditos) e 1 com barras (109,5–139,5 s: trecho de outro programa, com criança, que o detector de rosto não pegava).
  Conferido quadro a quadro: nenhum falso positivo.
- **SEL-09 — bordas.** Marcador de discurso inicial cortado ("E você…" → "você…"; "É" verbo não); a borda com
  problema é procurada em ±2 unidades, a outra fica; ≥ 50% do trecho mantido e ≤ 50% novo.
- **Câmera no plano aberto (EDT-03).** Faixas por distância (38 → 12 num corte real), split com zoom até 1,8× com dois
  rostos pequenos, recorte de grupo só com ≥ 2 pessoas vistas. Fit sobra só no plano muito aberto com alguém de perfil.
- **Bug de áudio anterior encontrado e corrigido:** a última palavra com duração ~0 no whisper era engolida (medido:
  "mar." com 0,018 s). Render agora tem respiro (0,05/0,30 s) limitado pelas palavras vizinhas fora do corte.
- **Revisão independente** (subagente): nenhum caminho deixava trecho proibido passar; 7 problemas de borda, todos
  corrigidos com teste (o principal: palavras do 2º passo filtradas só por tempo perdiam a 1ª/última palavra — agora
  ancoradas pelo texto). Testes: **134 passed**.

### Rodada real (mesmo vídeo CC BY da TV Brasil)
- Análise 4 (antes das barras): a IA **ignorou o aviso** e propôs de novo o trecho da animação; o código encurtou.
- Análise 5 (final): varredura 96,6 s; seleção 118 s no total; 3 chamadas Gemini (3.7-flash recusou por cota,
  3.5-flash-lite e 3.1-flash-lite responderam; nenhum uso do `gemini-3.5-flash` da produção). Proposta sobre o
  trecho de arquivo **rejeitada pelo código** ("30s em outro formato (barras pretas)").
- Render dos 5 selecionados (cortes 19–23): **QA 100 nos cinco, sem alerta**, h264_nvenc, −14,0 a −14,1 LUFS,
  pico −0,9 a −1,4 dBTP, 54–95 MB, 101–196 s por corte (refino medium 50–105 s), pico de memória 2,4 GB.
  `E:/cortes-data` 1,4 GB; livres C: 22,9 GB, E: 20,2 GB.
- Cortes antigos (8–11, 13–17) continuam renderizados no banco; o 14 contém o trecho de arquivo e o 11 a animação:
  **não aprovar** (o painel mostra o alerta do QA no 11; no 14 o alerta só existe para renders novos).

### EDT-08 — multiescala no plano muito aberto (mesma sessão, depois do commit d8ac5cf)
- Sem API, chave ou modelo novo: o mesmo YuNet roda de novo em 1920 px só nos planos sem pessoa enquadrável estável.
- Medido: as duas pessoas apareciam em 0/13 e 2/18 quadros a 640 px; 13/13 e 18/18 a 1920 px; nenhum rosto falso em
  close, animação ou imagem de arquivo.
- Re-render dos cortes 21–23: **fit 76/45/61 amostras → 0** (viraram split com zoom, as duas pessoas em quadro),
  QA 100 nos três, passe extra 3,2–4,5 s por corte (11–19 quadros), pico de memória 1,6 GB. 135 testes.

### SEL-11 — terceiros com rosto no mesmo formato (depois do commit 47fbe6f)
- **Modelo novo, leve:** SFace (OpenCV Zoo, Apache-2.0, 38,7 MB, CPU) em `assets/models/`, **fora do git**
  (download e sha256 em `assets/models/README.md`). Sem API, chave ou GPU.
- Varredura v3 (`people-v3`, uma passada só): + identidade dos rostos de frente + cor do cenário sem as pessoas.
  Elenco = ≥ 15 s espalhado por ≥ 2 min. Bloqueia trecho ≥ 3 s com gente, sem o elenco, em cenário < 0,75 parecido
  com qualquer quadro do elenco. Na seleção (prompt + código) e no QA do render (`longest_third_party_s`).
- Calibrado no vídeo real: 1ª versão errou duas vezes (grupo "lixo" de perfis/nucas/desenhos virava elenco;
  cenário dominado por barras e tons sem cor) — corrigido com filtro de rosto de frente e nova assinatura.
  Medido: estúdio 0,82–0,90; reportagem de outro programa 0,31–0,72.
- **Teste real:** cópia do vídeo CC com o trecho de arquivo (109,5–139,5 s) recortado em tela cheia, sem barras
  (`E:/cortes-data/test-media/curta_terceiros_tela_cheia.mp4`, 828 MB, só teste): barras → nada; nova checagem →
  109,5–140,0. Vídeo original: 0 falso alarme. `visual_check` e a checagem do render rodaram nos dois arquivos reais.
  Corte 21 re-renderizado: QA 100, `third_party_check: ativo`, nenhum trecho. Custo da varredura: 97 → 129 s.
- União dos trechos bloqueados: um "sem ninguém" dentro de "gente de fora" não conta duas vezes. Testes: **146**.

### Ciclo de descoberta real e correção de segurança (depois do commit 8e983e3)
- `discover auto`: 3 buscas + 2 mostPopular → 224 vídeos (115 novos), 95 canais novos perfilados. `discover due`:
  186 vídeos re-medidos (~9,8 h depois do 1º ciclo). Banco: 340 vídeos, 553 snapshots, 61 vídeos ≥ 10 min.
  Cota do dia: search 9, default 19, stats 5. Derivadas desligadas (ADR-011): só dados brutos.
- **Segurança:** o log INFO do httpx imprimia a URL inteira, com a chave da YouTube API na query. Corrigido: chave
  no cabeçalho `x-goog-api-key` (testado contra a API real no `discover due`) e httpx/httpcore em WARNING na CLI.
  Nenhum arquivo de log em `E:/cortes-data` continha a chave; ela apareceu na saída do terminal desta sessão e das
  anteriores. Recomendação ao usuário: gerar chave nova e restringi-la à YouTube Data API.
- Observação: buscas com `regionCode=BR` e `relevanceLanguage=pt` trazem muito conteúdo estrangeiro (Argentina,
  Indonésia, EUA, Índia) e a maior parte é Short; filtro por idioma do áudio/título ainda não existe.

### DISC-15 — filtro de idioma no radar (2026-12-25)
- `trends/language.py` (sem dependência nova, sem IA): idioma declarado pelo YouTube (base) conferido com o título.
  Fora do idioma do perfil → `off_language`: sem medição, sem perfil de canal, fora dos assuntos e oculto no painel
  (opção "Outros idiomas"; coluna Idioma com o porquê). `discover lang` reclassifica sem API.
- Banco real: colunas `declared_language` e `language_check` (migração aditiva via `init-db`), cópia de segurança
  antes em `E:/cortes-data/cortes.antes-idioma.db`. Resultado: 150 vídeos pt + 1 desconhecido no radar, 189 fora,
  147 acompanhados, 27 longos (≥ 10 min) em pt. Conferido no painel reiniciado. Testes: **163**.

### Limites honestos
- Terceiros com rosto no mesmo formato **num cenário parecido com o do elenco**, ou com o próprio elenco (ex.: o
  apresentador num trecho de outro programa), ainda passam; a revisão humana continua.
- Plano muito aberto com uma pessoa só ou com alguém que nem em 1920 px aparece: continua fit.
- O corte 19 foi escolha da IA começando em "É, eu apresente isso…" (depende do contexto); o avaliador deu 85.

## 2026-12-24 — Sessão 2 (Fase 2 concluída no código, Fases 3 e 4, painel, radar autônomo)

### Feito
- **Commit `3b8e730`** na branch `feat/cortes-platform` (fundação + núcleo da Fase 2). Sem push nem merge.
  **Achado:** o `.gitignore` da raiz ignora `test_*.py` e esse commit saiu **sem os arquivos de teste** (só o
  `conftest.py`). Corrigido com exceção em `cortes/.gitignore`; os testes entram no commit desta sessão.
- **YouTube API real** (chave do usuário): mostPopular, search, videos, channels, `videos:batchGetStats`
  (confirmado; aceita `part=snippet,statistics,contentDetails`). 1º ciclo `discover auto`: 224 vídeos, 208 canais
  perfilados, 12 unidades do balde geral + 6 de busca. 2º ciclo (`discover due`, ~1,2 h depois): 28 vídeos com
  2 snapshots, 1 unidade do balde `stats` (ex.: entrevista de 141 min ganhou 93 152 views em 1,21 h).
- **Conformidade:** a pesquisa R5 achou a proibição de métricas derivadas (Developer Policies III.E.4.h) →
  trava `CORTES_YT_DERIVED_METRICS=0` por padrão (ADR-011). Radar autônomo completo depende da emenda (DISC-13).
- **Radar autônomo** (mensagem 3 do usuário, ADR-012): perfis de descoberta, buscas em rodízio, em alta por
  categoria, perfil de canal, linha de base pelo histórico do canal, Trend Score trend-v2, assuntos em ascensão
  com saturação, promoção/rebaixamento automáticos, expansão por canais em destaque, frequência adaptativa por
  qualidade aprendida, canais pequenos viralizando, aprendizado pela revisão humana no painel. Descoberta nunca
  autoriza: `can_process` na ingestão e em **cada** etapa de produção.
- **Direitos:** revisão oficial × licença × projeto com fontes (R5, doc 13); etiquetas `[oficial|licenca|projeto:regra]`
  nos motivos; políticas do projeto configuráveis por canal; consentimento movido para a publicação (ADR-016).
- **Fase 3:** ingestão autorizada; transcrição em 2 passos com cache; unidades de frase; TextTiling; camada de IA
  (Gemini real; Anthropic/OpenAI/Ollama por contrato) com cadeias reserva, cache, orçamento; mapa → propostas →
  ajuste determinístico → dedup → avaliador independente com veto (ADR-017); defesa contra injeção.
- **Fase 4:** visão (YuNet), troca de plano, falante ativo, câmera single/split/fit com suavização de fase zero e
  rosto sempre dentro do recorte, remoção de pausas, loudnorm 2 passos, legendas ASS por palavra, render NVENC, QA
  com alerta de possível material de terceiros (trecho sem ninguém em cena).
- **Painel** (subagente; revisado): FastAPI + JS puro, só 127.0.0.1, CSRF/CSP/Host, radar com gráfico de
  crescimento, fontes, assuntos, cortes com preview/notas/justificativa/QA, aprovar/rejeitar, tarefas, recursos.
- **Revisão independente** (subagente sem o meu raciocínio): 13 achados, **todos corrigidos com teste**. Os mais
  graves: licença só era checada na ingestão (revogada depois, transcrever/analisar/renderizar seguiam e o texto ia
  para a IA externa); contexto do mapa entrava na IA sem a marcação de não confiável; cortes 17+ escapavam do veto
  do avaliador; nota 0 do avaliador era "completada" como selecionada; orçamento em US$ ignorava modelos sem preço;
  layout fit quebrava com fonte vertical; render podia dessincronizar com fonte VFR.
- **Testes: 101 passed** (19 s) (`pytest -q -W error::DeprecationWarning`).

### Demo ponta a ponta (real, medida nesta máquina: i5-7500, GTX 1050 Ti, 12 GB)
Arquivo: entrevista "Curta em Cena — Dileia Frate" (TV Brasil/EBC, **CC BY 3.0**, Wikimedia Commons), 13 min 15 s,
1080p, 293 MB, licença #1 com evidência (só teste interno: há trechos de terceiros embutidos e não há
consentimento das pessoas → a publicação seria bloqueada mesmo se estivesse ligada).
| Etapa | Resultado real |
|---|---|
| Ingestão | SHA-256, `can_process` ok, referência no lugar (sem cópia) |
| Transcrição (small int8, CPU) | 795 s de áudio em 470 s (RTF 0,59), pico 1,1 GB, 2 099 palavras → 102 unidades, 7 assuntos |
| IA (gemini-3.7-flash + avaliador gemini-3.1-flash-lite) | 3 chamadas, 19,3 s, 11 509 + 2 984 tokens, estimativa US$ 0,0101 (real US$ 0, nível gratuito); 5 propostas, 1 descartada pelo código (143 s), 4 selecionadas, 1 vetada pelo avaliador (nota 40) |
| Render por corte (NVENC, refino medium sem cache) | 163–183 s no total: refino 79–92 s, visão 13–17 s, áudio 6–8 s, render 51–75 s, QA 8–12 s |
| Saída | 4 cortes 1080×1920, 55–70 s, pausas removidas 2,1–2,6 s, −14,0 a −14,1 LUFS, pico −1,0 a −1,4 dBTP, 65–98 MB cada (~10 Mb/s) |
| Memória | pico do processo + filhos 2,5 GB |
| Disco | `E:/cortes-data` 605 MB no total (vídeo fonte referenciado, não copiado) |
Cortes (Viral final / avaliador): #8 "O que todo conteúdo infantil deveria ter, segundo diretora" 80,2/85;
#9 "O mar como metáfora para a primeira menstruação" 76,0/85; #10 "Misturar animação e documentário para crianças
dá certo?" 75,4/85; #11 "Como adaptar um livro infantil para o cinema em 3 minutos" 68,5/77,5.
**QA final** (render com o código final; refino já em cache, total 87–128 s por corte, pico 1,65 GB):
#8 100; #9 84 (começa com palavra que depende de contexto anterior e não termina em fim de frase: o avaliador
deu 85, o QA discorda; vale revisão humana); #10 92 (começo dependente de contexto); #11 95 com **alerta de
8,5 s sem ninguém em cena** (a animação do filme comentado: material de terceiros). Arquivos em
`E:/cortes-data/renders/media-1/` e no painel (aba Cortes).
**Problemas encontrados olhando os quadros e corrigidos:** (1) troca de plano não detectada em estúdio de fundo
verde → câmera parada no meio do cenário num plano aberto; (2) câmera atrasada em virada de cabeça; (3) NVENC caiu
para libx264 sem aviso (ffmpeg 9 × driver 560); (4) alerta de terceiros com falso positivo em plano muito aberto.
**Limites honestos:** o enquadramento de plano aberto com duas pessoas distantes usa "fit" (quadro inteiro com
fundo desfocado), menos dinâmico que um split; o corte 11 contém ~10 s de animação de terceiros (filme comentado)
que a IA não vê (só lê a transcrição); o QA agora alerta, mas a seleção ainda não evita esses trechos.

### Gemini e a produção (atenção)
A chave é do nível gratuito (20 req/dia por modelo) e compartilhada com os pipelines. Hoje houve 429 diário em
3.8, 3.6 e 3.5 Flash; **2 chamadas minhas usaram `gemini-3.5-flash`, o modelo de roteiros da produção**, antes de
eu excluí-lo das cadeias. Pode ter reduzido a cota da produção hoje.

### Não feito / bloqueado (decisões do usuário)
- DISC-13: emenda de métricas derivadas do YouTube (sem ela o radar autônomo completo fica desligado).
- Chave Gemini própria e paga (ADR-015). INF-04: disco externo (doc 10). TRX-03: cuBLAS/cuDNN.
- TRX-05: token do Hugging Face para pyannote. ANL-01/PUB-*: OAuth dos canais. DISC-08: registrar o `tick` no
  Agendador do Windows. Driver NVIDIA ≥ 610 (opcional: permitiria ffmpeg 9).
- Nada publicado, nenhum serviço contratado, nada em `auto/` ou `app/` alterado.

### Próximos passos
1. Seleção evitar trechos sem ninguém em cena (inserções) além de alertar; split com zoom para plano aberto.
2. Presets de legenda por canal; ajuste de timestamps e cadastro de licença pelo painel.
3. Fase 5 (publicação com Upload-Post, ainda desligada) só depois das decisões acima.

## 2026-12-24 — Sessão 1

### Feito
- Inspeção do ambiente (docs/10): **1× GTX 1050 Ti 4 GB** (a 1070 não está nesta máquina), i5-7500, 12,8 GB RAM,
  **C: 99% cheio (7,2 GB livres)**, E: 23 GB livres; ffmpeg 7.1 com NVENC H.264/HEVC **testado OK**; libass,
  loudnorm, scdet, silencedetect, blackdetect disponíveis; Docker, Node 24, Tailscale instalados; sem Postgres/Redis.
- Whisper medido (docs/04): CPU small int8 RTF 0,53; medium int8 RTF 1,48 (áudio próprio, 65 s, pt-BR).
  GPU falha: `cublas64_12.dll` ausente (CTranslate2 vê a placa, tipos int8/float32).
- Pesquisa (3 agentes em paralelo) → `docs/research/R1..R3` + resumo `docs/01`.
- Docs 00–16, backlog, este diário.
- Código (Fase 1 + núcleo da Fase 2): `config`, `models`, `db`, `rights`, `jobs`, `worker`, `quota`, `youtube`,
  `trends/{score,scheduler,discovery}`, `handlers`, `cli`.
- **Bug encontrado pelos testes e corrigido:** a fila permitia claim duplicado sob concorrência (comparava com
  valores lidos antes). Agora o predicado é reavaliado dentro do UPDATE. Estresse: 80 tarefas × 6 threads e
  8 rodadas de 20 × 4, sem duplicatas.
- Testes: **44 passed** (`pytest -q -W error::DeprecationWarning`).
- **Revisão independente de código** (agente sem o meu raciocínio) achou 13 problemas; corrigidos 12 com teste de
  regressão cada, o 13º (relógio entre máquinas) foi para INF-02. Os mais graves eram **brechas na trava de direitos**:
  licença ampla da fonte passava por cima de licença do vídeo restritiva ou revogada; corte sem duração pulava a regra
  dos 60 s; "YouTube" com maiúscula escapava da regra; licença "own" em fonte de terceiros liberava tudo. Na fila:
  falha transitória matava o batimento; tarefas de CPU ficavam escondidas atrás de 50 de GPU; complete/fail
  verificava o dono e depois gravava (corrida); erro permanente com lease perdido derrubava o worker. Também:
  overflow na sigmoide, vídeo com views ocultas ficava vencido para sempre, reserva de cota comitava a sessão alheia,
  `--valid-until` sem fuso.
- Smoke da CLI em banco temporário: init-db, channel-add (`--mode auto` → efetivo `semi`), source-add, listas,
  `discover purge`; `discover due` sem chave falha com mensagem clara.

### Não feito / bloqueado
- DISC-06/07: teste real da descoberta — **falta chave da YouTube Data API**.
- TRX-03: GPU para Whisper — precisa instalar cuBLAS/cuDNN (~1 GB), sem espaço no C:.
- Nada foi publicado, nenhum serviço pago contratado, nada em `auto/` ou `app/` foi alterado.
- Arquivos novos **não foram commitados** (aguardando o usuário).

### Próximos passos (em ordem)
1. Com a chave: DISC-06, DISC-07, DISC-08 (descoberta agendada).
2. FND-10 (gestão de disco) antes de qualquer mídia real.
3. Fase 3: TRX-01, TRX-02 (mídia própria de `storage/narrado/` para testes), SEL-01, SEL-02, SEL-06.
