# R1 — Ferramentas comerciais de cortes e projetos open-source reaproveitáveis

- **Data da pesquisa:** 2026-12-24 (todas as URLs foram acessadas nesta data, salvo indicação contrária)
- **Escopo:** ferramentas que transformam vídeos longos (podcasts, entrevistas, palestras) em clipes verticais; bibliotecas OSS para transcrição, diarização, detecção de cena/rosto, reenquadramento, legendas e deduplicação.
- **Legenda:** **[V]** = verificado na fonte primária (página oficial, docs, repositório, API do GitHub). **[T]** = fonte de terceiros (review/agregador, muitas vezes concorrente, com possível viés). **[I]** = inferência nossa.
- Métricas do GitHub (estrelas, licença, último commit, última release) foram coletadas via API do GitHub (`gh api repos/...`) em 2026-12-24. Estrelas mudam diariamente; servem só como ordem de grandeza.

---

## 1. Ferramentas comerciais

### 1.1 OpusClip (opus.pro)

**Seleção de cortes.**
- Modo clássico: ranqueia destaques por "viralidade esperada"; o modo **ClipAnything** aceita prompts em linguagem natural [T: Fast Company, https://fastcompany.com/91178960/opusclip-ai-videos-social-media].
- ClipAnything é descrito como "multimodal", usando pistas visuais, de áudio e de sentimento, inclusive em vídeos com pouco diálogo. Segundo a página do produto, ele "integra texto, voz, emoção e visual" e faz "raciocínio multimodal profundo" [V, mas é texto de marketing, sem arquitetura técnica: https://opus.pro/clip-anything, https://help.opus.pro/docs/article/clipanything-qa].

**Virality Score: o que está documentado** [V: https://help.opus.pro/docs/article/virality-score, sem data na página]
- Escala de 0 a 99, com um score por clipe. Por padrão, os clipes são ordenados do maior para o menor.
- Quatro fatores declarados:
  - **Hook:** a introdução prende a atenção?
  - **Flow:** há progressão lógica até uma conclusão?
  - **Value:** o clipe entrega valor, emoção ou conexão?
  - **Trend:** está alinhado a tendências atuais?
- No ClipAnything, a aderência ao prompt também entra no score.
- **Não documentados:** fórmula, pesos, base de treino e qualquer validação contra desempenho real. A página não traz disclaimer de precisão.
- Disponível só nos planos Starter e Pro; o plano Free não exibe o score.

**Virality Score: o que se observou na prática**
- O teste de 30 dias da ScaleReach (concorrente), citado pela BIGVU (publicado em 2026-11-05), gerou 76 clipes: 47 publicáveis como estavam, 19 com ajuste leve e 10 inutilizáveis.
- O clipe de **melhor** desempenho real tinha score 64, e o de **pior** desempenho tinha 87. Ou seja, o score não acompanhou o resultado real.
- No mesmo teste, 4 de 11 inserções de B-roll estavam fora de contexto [T: https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/].
- **[I]** O score serve como ordenação para revisão, não como preditor de desempenho.

**Edição** [V: https://www.opus.pro/pricing]
- AI reframe: 9:16 no Free; 9:16, 1:1 e 16:9 nos planos pagos.
- Legendas animadas.
- AI B-roll: imagens de IA e clipes de estoque; B-roll em vídeo de IA só no Pro.
- Agendador social, Video Editing API, Scheduler API e conector MCP só no Pro.

**Preços** [V: página de preços, sem data]
- Free US$ 0 (com marca d'água), Starter US$ 15/mês, Pro US$ 29/mês, Business sob consulta.
- A página não informa a franquia de créditos por plano.
- Terceiros relatam cobrança de cerca de 1 crédito por minuto de vídeo de origem: um podcast de 2 h consome 120 créditos [T: https://www.eesel.ai/blog/opusclip-reviews, https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/].

**Reclamações recorrentes** [T: G2/Product Hunt/eesel, links acima e https://www.g2.com/products/opusclip/reviews]
- Reenquadramento falha com orador em movimento e com o split-screen de dois oradores ("não detecta o segundo orador").
- Legendas com cerca de 85–90% de precisão e palavras que não estão no áudio.
- Clipes terminam de forma abrupta.
- Créditos são consumidos rápido em vídeos longos; há queixas de cobrança e de suporte.
- A ferramenta favorece trechos "altos/emocionais" e lida mal com conteúdo de construção lenta.
- O "Reframe Benchmark" publicado pela própria Opus é marketing, não evidência independente (https://www.opus.pro/blog/the-reframe-benchmark).

### 1.2 Vizard (vizard.ai)

- **Seleção:** "IA encontra destaques com um clique". **Não há critério de seleção publicado** [V: site; T: G2].
- **Virality score:** há informação conflitante. O G2 menciona um "viral score" [T: https://www.g2.com/products/vizard-corp-vizard], mas a página oficial de preços não o lista [V: https://vizard.ai/pricing], e a Quso (concorrente) afirma que ele não existe [T].
- **Recursos** [V: pricing]:
  - auto reframe, face tracking e legendas automáticas;
  - export SRT nos planos pagos;
  - agendamento social em todos os planos;
  - Clipping API e conector MCP, com rate limits documentados: Free 1/min e 10/h; Business e Studio 10/min e 60/h.
- **Preços** [V parcial]:
  - Free: 60 créditos/mês, 720p.
  - Creator e Business: 600 a 6.200 créditos/mês. O preço em US$ não foi extraível da página; terceiros citam valores entre US$ 14,50 e US$ 39, de forma inconsistente.
  - Studio: US$ 800/mês por 10.000 créditos.
  - Desconto de 50% no plano anual.
- **Reclamações** [T: G2]: seleção imprecisa; perda de contexto, com clipes que começam ou terminam no meio do raciocínio; preço mensal alto.

### 1.3 Klap (klap.app)

**Preços** [V: https://klap.app/pricing, "last updated on December 7, 2026"]

| Plano | Mensal | Anual (por mês) | Clipes/mês |
|---|---|---|---|
| Basic | US$ 29 | US$ 14,50 | 100 |
| Pro | US$ 59 | US$ 29,50 | 300 |
| Pro+ | US$ 189 | US$ 94,50 | 1.000 |

- Cobrança **por clipe gerado**, não por minuto de entrada. Vídeos de origem podem ter até 3 h.
- Todos os planos incluem score de viralidade, reframe por orador ativo, legendas animadas, publicação em TikTok, YouTube, Instagram, LinkedIn e Facebook, e analytics.
- A API é cobrada à parte: US$ 0,44 por vídeo de entrada, US$ 0,32 por short e US$ 0,48 por export.
- A metodologia do score **não foi encontrada**.

### 1.4 Captions / Mirage (captions.ai → mirage.app)

- **Planos** [V: https://captions.ai/help/docs/subscriptions.md, sem data]: Free (60 a 200 créditos vitalícios), Basic (200/mês), Max (500/mês, inclui "Clips" e "AI Edit"), Frontier (1.400/mês), Frontier 2x e Frontier 4x.
- Os preços não aparecem na documentação. Terceiros citam Max a US$ 24,99/mês e dizem que o tier de US$ 9,99 sumiu entre junho e agosto de 2026 [T: https://www.hooked.so/compare/captions-ai-pricing].
- **[I]** O foco do produto é edição e avatares de IA (Mirage); o clipping é um recurso secundário. Os critérios de seleção **não foram encontrados**.

### 1.5 Submagic (submagic.co)

- **Preços** [V: https://www.submagic.co/pricing, sem data]:
  - Starter US$ 19/mês (US$ 144/ano), Pro US$ 39/mês (US$ 276/ano), Business US$ 69/mês (US$ 492/ano).
  - "Magic Clips" de vídeos longos: 5, 15 e 37 por mês, respectivamente.
  - Duração máxima do vídeo legendado: 2, 5 e 30 min.
  - API: 10, 10 e 100 min/mês.
- **Recursos:** o forte é a legendagem estilizada (templates), B-roll (Storyblocks no Pro), auto-zoom e "hook title". A disponibilidade de cada recurso por plano não ficou clara.
- Score de viralidade documentado: **não encontrado**.

### 1.6 Concorrentes adicionais

- **Descript** [V: https://www.descript.com/pricing; https://www.descript.com/ai/find-good-clips]
  - Planos: Hobbyist US$ 16 (anual) / US$ 24 (mensal) com 600 min de mídia; Creator US$ 24 / US$ 35 com 1.800 min; Business US$ 50 / US$ 65 com 2.400 min.
  - O recurso "Create Clips / Find Good Clips" usa o agente Underlord, "treinado no que funciona no social" (marketing). Aparece como "Limited" em todos os planos.
  - **[I]** O diferencial é editar por transcrição, não clipping em massa.
- **Riverside Magic Clips** [V: https://support.riverside.com/hc/en-us/articles/12124048765981-AI-Magic-Clips]
  - Gera automaticamente cerca de 2 clipes a cada 5 min de conversa, com 30 a 90 s cada, a partir de conteúdo com mais de 3 min e com transcrição.
  - O próprio help center chama o recurso de **"experimental"**.
  - Reviews apontam seleção fraca e pouca customização de legenda [T: https://blitzcutai.com/blog/riverside-magic-clips-review-2026].
- **Quso.ai (ex-vidyo.ai)**
  - Score de 0 a 100 por clipe [T], sem metodologia publicada.
  - Preços citados: Lite US$ 29, Essential US$ 39, Growth US$ 49 [T: https://toolradar.com/tools/vidyo-ai.md, verificado por eles em 2026-12-18].
- **2short.ai**
  - Focado em YouTube: exige que o vídeo tenha legendas. O face tracking mantém o orador ativo centralizado.
  - Preços citados: Lite US$ 9,90, Pro US$ 19,90, Premium US$ 49,90 [T: https://quso.ai/alternative/2short-ai-alternative, verificado pela Quso em outubro de 2026].
- **Munch**
  - Aparentemente pivotou para "Munch Studio" (gestor social com IA); getmunch.com redireciona [T: https://openclip.app/alternatives/munch-alternatives, https://makerstack.co/reviews/munch-review/].
  - Anúncio oficial **não encontrado**. **[I]** É sinal de que o clipping puro virou commodity.
- **Gling**
  - Ferramenta desktop de *rough cut* para YouTubers: remove takes ruins, silêncios e muletas de fala, e exporta XML para Premiere, Resolve e FCP [T: https://filmora.wondershare.com/video-editor-review/gling-ai-review.html].
  - Não é um gerador de shorts.

### 1.7 Síntese do mercado

- **[V]** Nenhuma ferramenta pesquisada publica a fórmula, os pesos ou uma validação do score de viralidade. A mais transparente é a OpusClip, que lista os 4 fatores qualitativos.
- **[T]** O único teste encontrado que confronta score e desempenho real mostrou correlação nula ou inversa.
- **[I]** As fraquezas se repetem entre ferramentas:
  1. limites de clipe que cortam o raciocínio;
  2. reframe com múltiplos oradores e com movimento;
  3. erros de ASR, sobretudo com sotaque e em idiomas fora do inglês;
  4. preço por minuto de entrada, que penaliza podcasts longos;
  5. score genérico, não calibrado por canal.

---

## 2. Open-source reaproveitável

Tabela de metadados [V: API do GitHub, 2026-12-24].

| Projeto | Licença (código) | Estrelas | Último commit (branch padrão) | Última release | Status |
|---|---|---|---|---|---|
| SYSTRAN/faster-whisper | MIT | ~27,7k | 2026-12-21 | v1.2.1 (2025-10-31) | Ativo |
| m-bain/whisperX | BSD-2-Clause | ~27,1k | 2026-11-21 | v3.8.6 (2026-05-25) | Ativo, 262 issues abertas |
| ggml-org/whisper.cpp | MIT | ~56,4k | 2026-12-11 | — | Ativo |
| linto-ai/whisper-timestamped | **AGPL-3.0** | ~2,9k | 2026-09-28 | v1.15.9 (2025-09) | Manutenção lenta |
| jianfch/stable-ts | MIT | ~2,3k | 2026-05-30 | — | **Arquivado em 2026-05-30**, "desenvolvimento pausado indefinidamente" |
| pyannote/pyannote-audio | MIT | ~10,9k | 2026-12-03 | 4.2.0 (2026-12-03) | Ativo |
| NVIDIA NeMo (repo redireciona para NVIDIA-NeMo/Speech) | Apache-2.0 | ~18,9k | 2026-12-24 | — | Ativo |
| Breakthrough/PySceneDetect | BSD-3-Clause | ~5,9k | 2026-12-23 | v0.7.4 (2026-12-05) | Ativo |
| soCzech/TransNetV2 | MIT | ~1,1k | push em 2023-12-04 | — | Parado desde 2023 |
| google-ai-edge/mediapipe | Apache-2.0 | ~38,3k | 2026-12-24 | — | Ativo (Tasks API) |
| deepinsight/insightface | MIT (código) / **modelos não comerciais** | ~30,5k | 2026-12-17 | — | Ativo |
| opencv/opencv_zoo (YuNet) | Apache-2.0 (repo); diretório do YuNet declara MIT | ~1,2k | push em 2026-10-20 | — | Ativo |
| WyattBlue/auto-editor | Unlicense | ~6,6k | 2026-12-23 | 31.13.0 (2026-12-19) | Muito ativo; agora em Nim |
| ClipsAI/clipsai | MIT | ~0,9k | push em 2024-01-17 | — | **Abandonado** |
| modelscope/FunClip | MIT | ~6,7k | 2026-12-21 | v2.2.2 (2026-12-21) | Ativo, foco em mandarim |
| Anil-matcha/AI-Youtube-Shorts-Generator | MIT | ~6,9k | 2026-12-18 | — | Ativo; protótipo |
| francozanardi/pycaps | MIT | ~240 | 2026-09-30 | v0.3.0 (2026-09-30) | **Alpha** |
| libass/libass | ISC | ~1,2k | push em 2026-12-20 | — | Ativo |
| JohannesBuchner/imagehash | BSD-2-Clause | ~3,9k | 2026-12-13 | v4.1.0 (2021) | Estável |
| akamhy/videohash | MIT | ~0,4k | push em 2024-07-12 | — | Parado |
| TaoRuijie/TalkNet-ASD | MIT | ~0,5k | push em 2023-10-23 | — | Parado |
| Junhua-Liao/Light-ASD | MIT | ~0,2k | push em 2025-03-23 | — | Pouco ativo |
| mutonby/shortcast | Apache-2.0 | ~0,4k | push em 2026-06-04 | — | Só macOS (Swift/MLX) |
| kamilstanuch/Autocrop-vertical | **sem licença** | ~0,5k | push em 2026-02-15 | — | Não reutilizável legalmente |

### 2.1 Transcrição e timestamps por palavra

- **faster-whisper** (CTranslate2) é o motor base mais seguro: licença MIT e manutenção ativa [V].
- **WhisperX** [V: https://github.com/m-bain/whisperX]
  - Combina inferência em lote sobre faster-whisper, VAD, alinhamento forçado com wav2vec2 (timestamps por palavra) e diarização pyannote.
  - O README alega "70x realtime" com large-v2, com menos de 8 GB de VRAM. É alegação do autor.
  - Para **português**, o alinhamento usa o modelo HF `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese` [V: `whisperx/alignment.py`, linha 76].
  - Limitações declaradas: números e símbolos fora do dicionário ficam sem timestamp (ex.: "2014.", "£13.60"); fala sobreposta é mal tratada; a diarização é "far from perfect".
  - Já usa por padrão o modelo `speaker-diarization-community-1`.
- **stable-ts:** evitar, pois foi arquivado. **whisper-timestamped:** evitar por ser AGPL-3.0, que contamina um serviço web.
- **whisper.cpp:** alternativa para CPU/edge (MIT).

### 2.2 Diarização

- **pyannote.audio 4.x:** o código é MIT [V].
- **Modelo `speaker-diarization-community-1`** [V: https://huggingface.co/pyannote/speaker-diarization-community-1]
  - Licença **CC-BY-4.0** (uso comercial permitido com atribuição).
  - É **gated**: exige conta no Hugging Face, aceite dos termos com compartilhamento de dados da conta, token de acesso, e pode gerar e-mails da pyannote.
  - DER (%), comparando legacy 3.1 → community-1 → precision-2 (pago):
    - AMI-IHM: 18,8 → 17,0 → 12,9
    - VoxConverse: 11,2 → 11,2 → 8,5
    - DIHARD3: 21,4 → 20,2 → 14,7
- **Modelo legado `speaker-diarization-3.1`:** MIT, também gated [V: https://huggingface.co/pyannote/speaker-diarization-3.1].
- O pago `precision-2` roda na API da pyannoteAI. O preço **não foi encontrado** na página do modelo.
- **NeMo Streaming Sortformer v2** [V: https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2]
  - Licença CC-BY-4.0, **máximo de 4 oradores** (o desempenho degrada com 5 ou mais).
  - DER de 9,54% no CALLHOME-part2 e 18,85% no DIHARD III.
  - **[I]** É uma boa alternativa para podcasts com até 4 pessoas, mas traz a dependência pesada do NeMo.

### 2.3 Cenas, rostos e reenquadramento

- **PySceneDetect** [V]: maduro, BSD-3, release de 2026-12. É a primeira escolha para detectar cortes de câmera.
- **TransNetV2** [V: https://github.com/soCzech/TransNetV2]
  - Licença MIT; F1 de 77,9 no ClipShots e 96,2 no BBC Planet Earth (números dos próprios autores).
  - Tem port de inferência em PyTorch, mas o projeto está parado desde 2023.
  - **[I]** Usar só se o PySceneDetect falhar em transições suaves.
- **MediaPipe** [V: https://developers.google.com/edge/mediapipe/solutions/guide]
  - O suporte às **Legacy Solutions terminou em 2023-03-01**. Face Detection migrou para a task "Face Detector" e Face Mesh para "Face Landmarker" (478 landmarks e 52 blendshapes).
  - **AutoFlip** (reenquadramento automático do Google) teve o **suporte encerrado**. O código antigo segue disponível "as-is".
  - Usar **apenas a Tasks API** (`mediapipe.tasks.python.vision.FaceDetector` / `FaceLandmarker`), não `mp.solutions.*`.
- **YuNet (OpenCV)** [V: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet]
  - O diretório do modelo declara MIT. AP no WIDER Face: 0,884 (easy) e 0,750 (hard).
  - O modelo `2026may` tem entrada dinâmica e mira o OpenCV 5.x; o `2023mar` roda no OpenCV 4.x DNN.
  - **[I]** Detector leve e com licença limpa, bom candidato principal.
- **InsightFace / SCRFD** [V: README]: o código é MIT, mas os **modelos pré-treinados são "non-commercial research only"**, e o `buffalo_l` exige contato para licenciamento. **Não usar em produção comercial.**
- **Detecção de orador ativo (ASD):**
  - TalkNet-ASD e Light-ASD têm código MIT, mas estão parados.
  - A licença dos pesos e do dataset de treino (AVA-ActiveSpeaker) não foi verificada.
  - **[I]** Alternativa pragmática: diarização + rosto com maior movimento labial (landmarks de boca do Face Landmarker) + suavização temporal (filtro de Kalman/EMA) + histerese para trocas de plano.
- **Clones de reenquadramento:**
  - `Autocrop-vertical` não tem licença, portanto não pode ser copiado.
  - `KazKozDev/auto-vertical-reframe` (MIT, cerca de 30 estrelas) e `mutonby/shortcast` (Apache-2.0, só macOS/Apple Vision) servem como referência de design, não como dependência.

### 2.4 Silêncio, legendas e deduplicação

- **auto-editor** [V: https://github.com/WyattBlue/auto-editor]
  - Cortes por limiar de áudio (`--edit audio:threshold=0.04`) e de movimento, com margem padrão de 0,2 s.
  - Exporta para Premiere, Resolve, FCP, Kdenlive e EDL.
  - Foi reescrito em **Nim**, portanto deve ser usado como CLI externo, não como biblioteca Python. Licença Unlicense.
- **pycaps** [V: https://github.com/francozanardi/pycaps]
  - Legendas estilizadas por CSS, renderizadas via Playwright/Chromium (ou `Pictex`, mais leve e com CSS parcial), com animação por palavra e templates.
  - Os próprios autores o descrevem como **"very alpha"** e ele ainda **não está no PyPI**.
  - **[I]** Serve de inspiração; arriscado como dependência central e mais lento que ASS.
- **ASS/libass (recomendado)** [V: https://aegisub.org/docs/latest/ass_tags/]
  - Tags de karaokê `\k`, `\kf`/`\K` e `\ko`, com duração em **centissegundos**.
  - Animação via `\t(t1,t2,accel,...)` em **milissegundos**, combinada com `\fscx`/`\fscy` para o efeito "pop", `\move` e `\fad`.
  - Renderização pelo filtro `subtitles`/`ass` do FFmpeg (libass, licença ISC).
  - **[I]** É o caminho mais barato e determinístico para a legenda palavra a palavra: um evento ASS por palavra ou grupo de palavras, gerado a partir dos timestamps do WhisperX.
- **imagehash** (BSD-2) [V]: pHash, dHash e wHash, estável. **videohash** está parado desde 2024. **[I]** Para deduplicação de vídeo, calcular pHash de keyframes amostrados (por exemplo, um a cada 1 s) e comparar por distância de Hamming, sem depender do videohash.

### 2.5 "Clones de OpusClip" open-source

- **ClipsAI** [V]
  - Seleção baseada na transcrição (WhisperX) e resize centrado no orador via pyannote.
  - **Abandonado desde janeiro de 2024** e preso ao pyannote 3.0. O site não nomeia o algoritmo de segmentação; afirmações de que ele usa TextTiling **não foram verificadas**.
- **AI-Youtube-Shorts-Generator** (MIT) [V]
  - O LLM classifica o tipo de conteúdo e pontua segmentos de 0 a 100 (hook, pico emocional, revelação, conflito, frase citável).
  - Vídeos com mais de 30 min são divididos em blocos de 20 min com sobreposição; candidatos com mais de 50% de sobreposição são deduplicados.
  - O crop usa face tracking do OpenCV com suavização.
  - Depende de LLM pago (OpenAI ou Gemini) ou da MuAPI.
  - **[I]** Útil como referência do prompt de ranqueamento; o resto é protótipo.
- **FunClip** (MIT, Alibaba) [V]
  - ASR Paraformer/SenseVoice, clipping por LLM, diarização CAM++ e UI Gradio.
  - Suporte a português **não documentado**.
- **Novos e muito recentes:** `ColinGPT9/clips-studio` (Apache-2.0, cerca de 0,9k estrelas), `xixihhhh/hotclip` (**AGPL-3.0**) e `openclaw-easy/ViralMint` (**AGPL-3.0**). **[I]** Ainda imaturos; os AGPL devem ser evitados se formos oferecer o sistema como serviço.

---

## 3. Oportunidades para uma ferramenta self-hosted

Todas as oportunidades abaixo são **[I]**, ancoradas nas lacunas verificadas acima.

1. **Score calibrado com dados reais.** Nenhum concorrente publica validação do score, e o único teste encontrado mostra correlação nula ou inversa. Proposta:
   - registrar features de cada clipe (hook nos primeiros 3 s, densidade de palavras, emoção, presença de rosto, duração, tema);
   - cruzar essas features com retenção, views/h e compartilhamentos da YouTube Analytics API do próprio canal;
   - recalibrar os pesos por canal (regressão ou ranking, depois bandit para exploração);
   - **medir** a correlação de Spearman entre score e desempenho real e publicá-la no painel.
2. **Presets por canal:** estilo de legenda (template ASS), duração-alvo, densidade de cortes, palavras proibidas, branding, idioma e tom do hook. Os concorrentes oferecem templates, mas não um aprendizado por canal.
3. **Limites semânticos de clipe.** A queixa nº 1 é o clipe "cortado no meio do raciocínio". Proposta: impor início e fim em fronteira de frase (pontuação do ASR mais pausa maior que X ms), validar com LLM se o clipe tem "setup → payoff" e rejeitar clipes que dependem de contexto anterior.
4. **Reframe com múltiplos oradores:** diarização + landmarks de boca + histerese, além de layouts (split-screen, picture-in-picture) escolhidos pelo número de oradores ativos. É a fraqueza relatada da OpusClip.
5. **Custo:** a concorrência cobra por minuto de entrada (OpusClip) ou por clipe (Klap). Local, o custo marginal é GPU/energia mais o LLM de ranqueamento, que pode ser barato rodando só sobre a transcrição.
6. **Gestão de direitos:** registro de autorização por fonte (contrato, licença, canal parceiro), bloqueio de publicação sem autorização válida, trilha de auditoria e deduplicação por pHash contra o que já publicamos. Nenhuma ferramenta pesquisada oferece isso como recurso de primeira classe.
7. **Descoberta antes da saturação:** os concorrentes processam o vídeo que o usuário fornece; nenhum que pesquisamos faz radar de tendências com snapshots. Combinar Trend Score (views/h, aceleração, desempenho relativo ao canal) com o score de corte é um diferencial real.
8. **QA automático e mensurável:** WER estimado (confiança do ASR), percentual de frames com rosto no crop, legenda fora da safe area, loudness (LUFS), clipe começando no meio de palavra. Hoje, as ferramentas deixam esse controle ao usuário.

---

## 4. Recomendações técnicas (decisões reversíveis)

| Função | Adotar | Evitar | Motivo |
|---|---|---|---|
| ASR | faster-whisper (large-v3/turbo) | stable-ts (arquivado), whisper-timestamped (AGPL) | MIT, ativo |
| Timestamps por palavra | WhisperX (alinhamento wav2vec2, PT suportado) | — | BSD-2; validar a precisão em PT com nosso áudio |
| Diarização | pyannote 4.x + community-1 (CC-BY-4.0, gated) | 3.1 (pior DER) | Atribuição obrigatória; token HF |
| Cortes de cena | PySceneDetect | TransNetV2 (parado), exceto como fallback | BSD-3, ativo |
| Rosto | MediaPipe **Tasks** Face Detector/Landmarker ou YuNet | `mp.solutions` legado, AutoFlip, modelos InsightFace | Suporte encerrado / licença não comercial |
| Silêncio | auto-editor (CLI) | — | Unlicense |
| Legendas | Gerador ASS próprio + libass/FFmpeg | pycaps como núcleo (alpha) | Determinístico e rápido |
| Deduplicação | imagehash (pHash de keyframes) | videohash (parado) | BSD-2 |

**Pendências a verificar:**
- licença dos pesos de TalkNet/Light-ASD;
- preço da pyannoteAI precision-2;
- preços oficiais em US$ do Vizard e da Captions/Mirage;
- precisão real do alinhamento WhisperX em português (testar com áudio próprio ou autorizado).
