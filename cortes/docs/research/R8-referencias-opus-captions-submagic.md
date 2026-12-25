# R8 — Referências: OpusClip, Captions (Mirage) e Submagic

Pesquisa feita em 2026-12-25. Objetivo: checklist objetivo para comparar os cortes do nosso pipeline.
Legenda de confiabilidade usada em todo o documento:
- **[DOC]** consta na documentação oficial/central de ajuda (descreve o produto, não prova qualidade).
- **[ALEG]** alegação de marketing do fornecedor, sem verificação independente.
- **[OBS]** relatado por reviews de terceiros/usuários (amostra autosselecionada; alguns são concorrentes).
- **[NOSSO]** limiar proposto por nós (heurística, a calibrar).

Preços mudam com frequência; conferir antes de citar.

## 1. OpusClip (opus.pro)

- **Seleção / virality score** [DOC]: nota 0–99 por clipe, clipes ordenados pela nota. Fatores: *Hook*
  (abertura chama atenção e se liga ao tema), *Flow* (progressão lógica, final satisfatório), *Value*
  (valor/ressonância emocional), *Trend* (aderência a tendências). Pesos e sub-notas não são publicados.
  Só planos Starter/Pro veem a nota. Com ClipAnything, também mede relevância ao prompt.
  A nota é relativa aos outros clipes do mesmo vídeo [OBS]. "Treinado em centenas de milhares de pares
  clipe/desempenho" é [ALEG].
- **Hook/abertura** [DOC]: "Auto headline" = overlay de texto de uma linha no início dos 10 melhores
  clipes. "Viral Hook" = texto animado + zoom + efeito sonoro sobre a abertura existente, sem reordenar
  a filmagem nem alongar o clipe.
- **Duração** [DOC]: padrão "Auto (0m–3m)"; seleção por dropdown. Pode limitar a um intervalo do vídeo.
- **Reenquadramento** [DOC]: falante ativo detectado por pistas de voz e movimento; rastreio automático
  pensado para **um** falante principal; troca entre sujeitos exige rastreio manual por cena. Layouts:
  Fill (padrão), PIP, Split (falante + B-roll, ou dois falantes — só funciona se ambos aparecem juntos
  no quadro original), Three/Four para painéis; IA escolhe layout por clipe no Brand Kit padrão.
  "Nº 1 em reframe" vem de benchmark **autopublicado** (301 testes, juiz automático, critérios
  Active Speaker Focus 35% / Information Capture 30% / Layout Aesthetics 35%) [ALEG].
- **Legendas** [DOC]: legendas com emoji e destaque de palavras-chave (incluso no Free); fonte, tamanho,
  cor, contorno, sombra, caixa alta; posição arrastável. A doc não define palavras por linha; avisa para
  reduzir a fonte quando quebra em 2 linhas e corta. Vocabulário de marca para nomes próprios.
- **B-roll/zoom** [DOC]: AI B-roll (Pro), PIP/Split com B-roll; zooms no Viral Hook.
- **Áudio** [DOC]: Speech Cleanup remove fillers ("um", "uh", "you know", gaguejos), **pausas com limiar
  padrão de 0,5 s** (ajustável) e "bad takes" (retomadas, autocorreções). Speech Enhancement separado.
  Sem menção a normalização de loudness.
- **Título/descrição** [DOC]: geração de copy social e agendamento (Starter+ / API).
- **Free** [DOC]: 60 créditos/mês (1 crédito ≈ 1 min de vídeo enviado [OBS]), marca d'água, exportação
  até 1080p, mídia expira em 3 dias, sem virality score. Pagos: Starter US$15/mês, Pro US$29/mês.
- **Fraquezas relatadas** [OBS]: perde contexto — corta antes da piada fechar ou omite a frase que
  explica o trecho; não capta ironia/timing cômico; clipes com nota baixa às vezes performam melhor;
  legendas com erros e editor trabalhoso; sobrepõe legendas a vídeos que já têm legenda queimada;
  reframe bom só em talking-head simples; instabilidade/lentidão e cobrança pós-cancelamento.

## 2. Captions / Mirage (captions.ai — empresa renomeada Mirage em set/2025)

- **Seleção** [DOC]: recurso "Clips" (substituiu "AI Shorts") analisa o vídeo inteiro buscando
  *hooks, picos e punchlines* em vez de cortes em intervalos fixos; corta enrolação e ar morto; prompt
  opcional ("the Q&A"); lote de até 30+ clipes ranqueados com virality score (critérios não publicados).
  "Clips Chat" pede clipes diferentes do mesmo vídeo.
- **Duração** [DOC]: padrão "cerca de 30 s", ajustável; varia porque início/fim seguem o momento natural.
- **Reenquadramento** [DOC]: mantém falantes centralizados, evita cortar texto na tela; layouts de
  gaming (split/facecam), webinar (slide em cima, apresentador embaixo); multi-falante com cortes limpos
  nas trocas de falante [ALEG quanto à qualidade]. Detecta legenda já queimada e não duplica.
- **Legendas** [DOC]: 30+ templates; "Split Words" define palavras por linha e linhas por página
  (sem valores publicados); cor da palavra ativa e fundo da palavra ativa; cor de ênfase; emojis
  automáticos (iOS) com tamanho/tempo/posição; AI Emphasis (sublinhar/aumentar); transições por palavra.
- **B-roll/zoom** [DOC]: zoom, mídia, eye contact (correção de olhar).
- **Áudio** [DOC]: Denoise remove eco, vento, multidão (força não ajustável). Sem doc de loudness.
- **Título** [DOC]: título de introdução opcional por clipe.
- **Free/preço** [DOC]: Free = 60–200 créditos vitalícios, 1 template. **Clips só no plano Max**
  (500 créditos/mês); Max ≈ US$29,99/mês desde dez/2026 [OBS, rastreadores de preço].
- **Fraquezas relatadas** [OBS]: bugs/instabilidade, suporte e reembolso; transcrição elogiada
  (Whisper, segundo review), saída final às vezes fraca. Poucos relatos específicos sobre Clips.

## 3. Submagic (submagic.co)

- **Seleção** [DOC/ALEG]: "Magic Clips" lê a transcrição buscando abertura forte, pensamento completo e
  motivo para compartilhar; cada clipe deve "fazer sentido sozinho". Virality score com 4 partes:
  força do hook, impacto emocional, qualidade da história, compartilhabilidade — "não é promessa de views".
- **Duração** [DOC]: Auto 15–80 s; <30 s; 30–59 s; 60–89 s. Quantidade alvo: ~6 clipes (vídeo ≤3 min),
  ~10 (≤5), ~20 (≤10), ~25 (≤30), ~30 (maior). Vídeos até 3 h; processamento 10–25 min.
- **Hook** [DOC]: "um hook por clipe"; 100+ hooks prontos na tela de publicação.
- **Reenquadramento** [DOC]: 9:16 seguindo o rosto do falante; com duas pessoas "pode mostrar ambas"
  (sem detalhe de split). No benchmark da OpusClip, Submagic teve 1,25/3 em webinar [ALEG de concorrente].
- **Legendas** [DOC]: 35+ estilos animados (highlight, bounce, fade palavra a palavra); emojis, cores e
  palavras-chave destacadas; linhas curtas, editáveis; posição "em zonas seguras" com slider vertical
  (sem movimento horizontal); tamanho P/M/G por linha. Palavras de baixa confiança em vermelho para
  revisão. "98,8% de precisão em áudio limpo, 118 idiomas" [ALEG].
- **B-roll/zoom/transições** [DOC]: Magic Zoom (smooth, crash, expo, linear); Magic B-rolls (Pexels/
  Giphy) com transições e SFX; slider de frequência de B-roll.
- **Áudio** [DOC]: Auto-Cut de silêncios; Smart Trim remove silêncios, fillers e bad takes (modos
  Natural/Fast/Extra Fast); remoção de ruído em 1 clique. Sem doc de loudness.
- **Título/descrição** [DOC]: título por clipe; descrição + hashtags a partir da transcrição.
- **Free/preço** [DOC]: Free = 15 créditos/mês (1 rodada de Magic Clips = 8 créditos), mas **exportar
  exige plano pago**. Starter US$19, Pro US$39, Business US$69/mês (anual mais barato). Magic Clips
  também vendido como add-on (US$12–19/mês) em páginas antigas — fontes divergem.
- **Fraquezas relatadas** [OBS]: B-roll que não combina com a fala; nomes/números/termos técnicos
  errados nas legendas (review de concorrente); reclamações de cobrança/sem reembolso.

## 4. Padrões convergentes (o "estado da arte" observado)

1. Seleção por LLM sobre transcrição + ranqueamento; todos admitem que a nota é estimativa.
2. Critério comum declarado: abertura forte nos primeiros segundos + ideia completa + final que fecha.
3. Duração típica: ~30 s padrão (Captions), 15–90 s (Submagic), até 3 min (Opus Auto).
4. Reframe por rosto/falante ativo; split só quando os dois estão no mesmo quadro de origem.
5. Legendas animadas palavra a palavra, palavra ativa destacada, emojis opcionais, caixa alta comum.
6. Remoção de pausas (Opus: 0,5 s padrão) e fillers; denoise. **Nenhum documenta alvo de LUFS.**
7. Fraqueza universal: fronteiras do corte (contexto perdido, piada cortada) e erros de nomes próprios.

## 5. Zonas seguras e loudness — o que há de "oficial"

- **Zonas seguras**: TikTok, Meta e Google só publicam zonas para **anúncios**; não há números oficiais
  para orgânico. Valores mais citados (1080×1920):
  - Meta Reels ads: topo 14% (~270 px), base 35% (~670 px), laterais 6% (~65 px) — atribuído ao Ads
    Guide da Meta por terceiros; não confirmei na página da Meta.
  - YouTube/Google vertical ads: topo 288 px, base 672 px, esq. 48 px, dir. 192 px — via terceiros.
  - TikTok: modelos para download no Ads Manager, variam por formato e tamanho da legenda; terceiros
    citam ~140–192 px de UI na direita e 370–480 px na base.
  - Caixa comum recomendada por vários guias: **~900×1400 px centrada** (sobrevive às três apps).
- **Loudness**: YouTube **não publica** alvo oficial; -14 LUFS integrado é o valor amplamente medido
  pela comunidade (YouTube só *abaixa* áudio mais alto, não sobe o mais baixo). AES TD1004/TD1008
  recomendam -16 a -20 LUFS para streaming (fala ~-18) com pico ≤ -1 dBTP. TikTok/Instagram: sem doc.
- **Legibilidade**: guias da Netflix: máx. 2 linhas, ~42 caracteres/linha, ~17 caracteres/s (adulto).
  Shorts usam blocos bem menores (1–4 palavras) por estilo, não por norma.

## 6. Checklist mensurável para os nossos renders

| # | Critério | Como medir no render | Limiar | Base |
|---|---|---|---|---|
| C1 | Primeira palavra falada cedo | 1º timestamp de palavra (ASR) − início do clipe | ≤ 0,5 s (máx 1,0 s) | [NOSSO]; Opus/Captions cortam ar morto [DOC] |
| C2 | Início em começo de frase | 1ª palavra segue pausa ≥ 0,25 s ou pontuação final na transcrição do original | 100% dos clipes | [OBS] queixa nº 1 dos usuários |
| C3 | Fim em fim de frase / payoff | última palavra precede pontuação final; sem palavra cortada (≥ 0,15 s de cauda) | 100% | Flow da Opus [DOC]; [OBS] |
| C4 | Hook nos primeiros 3 s | revisão humana/LLM: os 3 s iniciais anunciam conflito/pergunta/surpresa | ≥ 80% dos clipes | Hook = fator em todas as notas [DOC] |
| C5 | Clipe autossuficiente | LLM/humano: entende-se sem o vídeo original (sem "como eu disse") | ≥ 90% | Submagic "faz sentido sozinho" [DOC] |
| C6 | Duração | ffprobe | 30–90 s (aceitar 15–120) | Captions ~30 s, Submagic 15–89 s [DOC] |
| C7 | Rosto do falante no centro | % de frames com bbox do rosto ativo dentro da faixa central de 60% da largura | ≥ 90% do tempo | [NOSSO]; Captions "mantém centralizado" [DOC] |
| C8 | Rosto inteiro no quadro | % frames sem rosto cortado pela borda / sem cabeça cortada no topo | ≥ 98% | [NOSSO] |
| C9 | Dois falantes | split com ambos visíveis **ou** troca para falante ativo | latência ≤ 0,5 s após início da fala; sem troca < 1 s após a anterior | [NOSSO]; Opus split [DOC] |
| C10 | Reframe suave | deslocamento máx. do crop por frame / sem jitter | ≤ 2% da largura/frame fora de cortes de cena | [NOSSO] |
| C11 | Palavras por bloco | contar no .ass | ≤ 4 palavras/linha, ≤ 2 linhas, ≤ ~20 caract./linha | estilo observado [OBS]; Netflix 2 linhas [DOC] |
| C12 | Palavra ativa destacada | estilo karaokê/cor sincronizado | erro de sincronia ≤ 100 ms | todos oferecem [DOC]; limiar [NOSSO] |
| C13 | Legenda na zona segura | bbox da legenda em 1080×1920 | dentro de x 65–888, y 288–1248 (topo 288, base 672, dir. 192) | ads Meta/Google via terceiros [OBS] |
| C14 | Tamanho da fonte | altura das maiúsculas | ≥ 60 px (≈ 70–90 pt) e contorno ≥ 4 px | [NOSSO]; legível no celular |
| C15 | Precisão da legenda | WER vs transcrição revisada; nomes próprios | WER ≤ 5%; 0 nome próprio errado | Submagic alega 98,8% [ALEG]; erros [OBS] |
| C16 | Sem legenda duplicada | detectar texto queimado na origem (OCR) | 0 sobreposições | Captions detecta [DOC]; Opus falha [OBS] |
| C17 | Silêncios removidos | silencedetect -35 dB | nenhuma pausa > 0,5 s (exceto pausa dramática marcada) | Opus padrão 0,5 s [DOC] |
| C18 | Fillers | contagem de "é…", "tipo", "né", "ãh" no ASR | ≤ 1 por 15 s | Opus/Submagic removem [DOC]; limiar [NOSSO] |
| C19 | Loudness | ffmpeg ebur128/loudnorm | -14 LUFS ±1, true peak ≤ -1 dBTP | -14 = comunidade [OBS]; AES -16/-18 alternativo |
| C20 | Corte de áudio limpo | clique/pop nas junções | fade 10–30 ms em toda junção | [NOSSO] |
| C21 | Título/descrição | presença, ≤ 100 caract. título, crédito da fonte | 100% | todos geram [DOC]; crédito = nossa regra |
| C22 | Overlay de hook | texto curto no início, fora da zona da legenda | ≤ 8 palavras, ≤ 3 s | Opus Auto headline/Viral Hook [DOC] |

Notas: C1, C7–C10, C14, C18, C20 são limiares nossos, a calibrar comparando com 5–10 clipes de
referência das ferramentas. C13 usa a zona mais restritiva (Google/Meta ads) como proxy do orgânico.

## Fontes

- OpusClip: https://help.opus.pro/docs/article/virality-score · https://help.opus.pro/docs/article/select-clip-length.md
  · https://help.opus.pro/docs/article/subject-tracking.md · https://help.opus.pro/docs/article/apply-the-layouts.md
  · https://help.opus.pro/docs/article/layout-and-reframing.md · https://help.opus.pro/docs/article/speech-cleanup.md
  · https://help.opus.pro/docs/article/change-captions.md · https://help.opus.pro/docs/article/add-a-viral-hook.md
  · https://help.opus.pro/docs/article/auto-headline.md · https://help.opus.pro/docs/article/plans-and-credits.md
  · https://www.opus.pro/pricing · https://www.opus.pro/blog/the-reframe-benchmark (autopublicado)
- Captions/Mirage: https://captions.ai/help/docs/project/clips.md · https://captions.ai/help/docs/captions/styles
  · https://captions.ai/help/guides/creators/caption-styles-by-platform · https://captions.ai/help/docs/audio/denoise
  · https://captions.ai/help/docs/subscriptions · https://pricingsaas.com/news/article/captions-raised-its-max-plan-price
- Submagic: https://www.submagic.co/features/magic-clips · https://www.submagic.co/llms-full.txt
  · https://care.submagic.co/en/category/fonts-captions-16gu1vw/
- Reviews [OBS]: https://www.eesel.ai/blog/opusclip-reviews · https://www.eesel.ai/blog/captions-ai-review
  · https://www.unite.ai/submagic-review · https://sonix.ai/resources/submagic-review/ · https://www.g2.com/products/opusclip
- Zonas seguras: https://ads.tiktok.com/help/article/video-ads-specifications · https://blog.adnabu.com/meta-ads/meta-safe-zones/
  · https://www.socialync.io/tools/safe-zones/youtube-shorts · https://reap.video/blog/short-form-video-safe-zones
- Loudness/legibilidade: https://productionadvice.co.uk/youtube-loudness/ · https://productionadvice.co.uk/td1008/
  · https://backlothelp.netflix.com/hc/en-us/articles/215758617
