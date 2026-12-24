# 09 — Analytics e aprendizado contínuo

**Estado:** desenho (Fase 6).

- **Coleta:** YouTube Analytics API (`engagedViews`, `averageViewDuration`, `averageViewPercentage`,
  `audienceWatchRatio`, `subscribersGained`, `shares`, filtro `creatorContentType=SHORTS`; D+2/3), Upload-Post
  analytics (TikTok/IG), Instagram Insights (`views`, `reach`, `shares`, `saved`, `ig_reels_avg_watch_time`,
  `reels_skip_rate`). Snapshots públicos nas primeiras horas para o sinal rápido.
- **Mudanças de contagem de views** (2025-03-31, 2026-08-27, 2026-11-16): séries não comparáveis; usar
  `engagedViews` e retenção como alvo.
- **Vínculo:** cada publicação guarda as variáveis do corte (Viral Score e componentes, tipo de conteúdo, tema,
  duração, estilo de edição, tipo de gancho, preset de legenda, horário, canal, rede, fonte).
- **Análise inicial:** estatística descritiva + correlações com intervalo de confiança; **nunca apresentadas como
  causa**. Causa só com experimento.
- **Experimentos:** atribuição aleatória de uma variável por vez (ex.: preset de legenda A/B) entre cortes
  comparáveis do mesmo canal; tamanho de amostra calculado antes; resultado com efeito e intervalo.
- **Calibração:** ver 05. Modelo de ML próprio só quando houver volume (centenas de publicações por canal).
- **Nada de aprendizado fictício:** sem dados reais, o painel mostra "sem dados", não números inventados.
