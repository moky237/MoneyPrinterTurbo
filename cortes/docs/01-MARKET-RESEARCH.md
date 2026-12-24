# 01 — Pesquisa de mercado, ferramentas, APIs e políticas

**Data da pesquisa:** 2026-12-24. Relatórios completos com todas as URLs e marcação
[V] verificado na fonte / [T]/[S] fonte de terceiros / [I] inferência / [F] folclore de criadores:

- `research/R1-ferramentas-e-open-source.md` — OpusClip, Vizard, Klap, Captions, Submagic, concorrentes; OSS.
- `research/R2-apis-cotas-custos.md` — YouTube Data/Analytics, TikTok, Instagram/Facebook, Upload-Post, fontes de tendência.
- `research/R3-politicas-e-viralizacao.md` — YPP/conteúdo reutilizado/inautêntico, TikTok, Meta, licenças, Lei 9.610; sinais de ranking.

> Limitação: a pesquisa foi feita por agentes com ferramenta de extração de páginas. Números que viram
> limites no código (cotas, limites de postagem) devem ser conferidos à mão antes de entrar em produção
> (issue DISC-07). Itens marcados "não encontrado" nos relatórios continuam em aberto.

## 1. Ferramentas comerciais: o que aprendemos
- **Nenhuma publica a fórmula nem validação do "virality score".** A OpusClip documenta só uma escala 0–99 e
  quatro fatores qualitativos (hook, flow, value, trend). O único teste público achado (de um concorrente,
  portanto enviesado) não encontrou relação entre score e desempenho real. [R1]
- Reclamações recorrentes: corte no meio do raciocínio, reenquadramento que falha com 2 pessoas ou orador em
  movimento, legendas com 85–90% de precisão, cobrança por minuto de entrada pesando em podcasts longos. [R1]
- Preços (páginas oficiais, dez/2026): OpusClip US$15–29/mês; Klap US$29–189; Submagic US$19–69; Descript
  US$16–50 (anual). [R1]

**Onde dá para superar** (decisões no código e no backlog):
1. Score calibrado com o **resultado real de cada canal** (Fase 6), com previsões registradas antes da publicação.
2. **Fronteiras de frase garantidas** pela transcrição palavra a palavra (cortes nunca começam/terminam no meio da fala).
3. **Gestão de direitos embutida** (nenhuma ferramenta tem): trava fail-closed na publicação.
4. **Descoberta antes da saturação** (Trend Score relativo ao histórico do canal), que as ferramentas de corte não fazem.
5. Custo marginal ~zero por minuto processado (local), útil para podcasts longos.

## 2. Open-source adotado / evitado (licença e manutenção verificadas no GitHub em 2026-12-24)
| Uso | Adotar | Licença | Observação |
|---|---|---|---|
| Transcrição | faster-whisper | MIT | já instalado no ambiente atual (1.1.0) |
| Timestamps por palavra / alinhamento | WhisperX | BSD-2 | testar precisão em PT com áudio próprio |
| Diarização | pyannote.audio 4.x + community-1 | MIT (código), CC-BY-4.0 (modelo, gated, exige atribuição) | precisa de token HF |
| Cenas | PySceneDetect | BSD-3 | ou `scdet` do ffmpeg (já disponível) |
| Rosto | MediaPipe Tasks API ou YuNet (OpenCV) | Apache-2.0 / MIT | **não** usar Solutions legado/AutoFlip (EOL 2023) |
| Silêncio | auto-editor (CLI) ou `silencedetect` do ffmpeg | Unlicense | reescrito em Nim: usar como CLI |
| Dedup visual | imagehash | BSD-2 | pHash de keyframes |
| Legendas | gerador ASS próprio + libass (ffmpeg) | — | karaokê `\k`/`\kf`, animação `\t` |

**Evitar:** stable-ts (arquivado 2026-05), whisper-timestamped (AGPL), InsightFace (pesos não comerciais),
ClipsAI (abandonado), TransNetV2/videohash (parados), pycaps (alpha), Autocrop-vertical (sem licença), clones AGPL.

## 3. APIs, cotas e custos (resumo de R2)
- **YouTube Data API:** 10.000 unidades/dia no balde geral; `videos.list`/`playlistItems.list`/`channels.list` = 1.
  R2 relata (páginas oficiais) que desde 2026-06 `search.list` e `videos.insert` têm baldes próprios de 100
  chamadas/dia e que existe `videos.batchGetStats` (50 ids, balde próprio). **Não conferido à mão**: o código
  trata `search.list` como 100 unidades no balde geral até a confirmação (DISC-07).
- **`mostPopular`** deixou de ser um radar geral (página Trending removida em 2025-07). Não serve de base.
- **Regra dos 30 dias:** métricas de vídeos de terceiros não podem ser guardadas mais de 30 dias → TTL implementado.
- **Baixar vídeos do YouTube é vedado** (Developer Policies III.E.1 + ToS) salvo autorização escrita → o sistema
  não tem baixador do YouTube; a mídia vem do criador/licenciante (ver 13).
- **YouTube Analytics:** `engagedViews`, `averageViewPercentage`, `audienceWatchRatio`, `subscribersGained`, `shares`,
  dimensão `creatorContentType=SHORTS`; latência 48–72h. A contagem de views de Shorts mudou várias vezes
  (2025-03-31, 2026-08-27, 2026-11-16): calibrar com `engagedViews` e retenção, não com `views`.
- **TikTok:** app não auditado só posta privado; ~15 posts/dia/criador via API; Research API indisponível para nós.
- **Instagram:** conta profissional; ~50 posts/24h (doc contraditória: consultar `content_publishing_limit`).
- **Facebook Reels:** só Páginas, 30/24h por Página, 3–90 s.
- **Upload-Post:** status assíncrono, histórico, agendamento, analytics; limites diários por conta
  (TikTok 15, YouTube 30, IG 50, FB 25); planos US$24–438/mês. **Reaproveitar** (Fase 5).
- **Tendências:** Google Trends API em alpha por convite; pytrends arquivado (não usar); Reddit exige contrato comercial.

## 4. Políticas (resumo de R3): o que o software precisa impor
1. **Permissão não garante monetização no YouTube** (política de conteúdo reutilizado: "applies even if you have
   permission"). Avaliação é do canal inteiro.
2. Em 2026-10 o YouTube anunciou (via Creator Insider, fonte secundária) redução de alcance para Shorts de clipes
   re-enviados/agregados; narração que só descreve, edição técnica mínima e alterações em molde não contam.
3. "Conteúdo repetitivo" virou **"conteúdo inautêntico"** (2025-07-15): estrutura em molde e produção em massa →
   variar estrutura/abertura/texto e **limitar volume diário por canal**.
4. Meta (2025-07, 2026-03): legenda, borda e mudança de velocidade são consideradas baixo valor; reposts perdem
   distribuição e monetização em toda a conta.
5. TikTok: conteúdo não original fica fora do For You.
6. **Qualquer reivindicação de Content ID bloqueia no mundo todo um Short > 60 s** → sem allowlist do licenciante,
   cortes para YouTube ≤ 60 s (implementado em `rights.py`).
7. 3 strikes em 90 dias = encerramento (e canais vinculados) → pausar canal automaticamente em strike; nunca
   contestar automaticamente.
8. Lei 9.610 (art. 29: autorização prévia e expressa; art. 4: interpretação restritiva; art. 46 não cobre canal
   monetizado de cortes). **Não é aconselhamento jurídico.**
9. Modelo recomendado: **canais oficiais de cortes do próprio criador** ou campanhas de clipping licenciadas,
   sempre com transformação real (contexto/comentário/análise originais).

## 5. Estratégias de viralização: o que é declarado pelas plataformas vs folclore
- Declarado: YouTube usa "viewed vs swiped away" e engaged views; TikTok dá peso a assistir até o fim e não usa
  nº de seguidores diretamente; Instagram (Mosseri): watch time, likes/alcance e **envios/alcance** (mais peso para
  não seguidores); Reels com marca d'água ou já publicados em outro lugar são menos mostrados.
- **Nenhuma plataforma publica duração ideal nem frequência ideal**: esses números são folclore. O sistema
  **não fixa duração**; testa por experimento (Fase 6).
