# 03 — Descoberta de tendências e Trend Score

**Estado:** implementado (`cortes/trends/`, `cortes/youtube.py`, `cortes/quota.py`) e coberto por testes
unitários. **Não testado contra a API real** (falta `CORTES_YOUTUBE_API_KEY`): issue DISC-06.

## Pipeline
1. **Fontes monitoradas** (`sources.monitored`): `channels.list` 1 vez (guarda a playlist de uploads) →
   `playlistItems.list` (1 unidade) para achar uploads novos → `videos` com `next_poll_at = agora`.
2. **Snapshots:** vídeos vencidos (`next_poll_at <= agora`), ordenados por vencimento e nota, em lotes de 50 por
   `videos.list` (1 unidade/lote). Cada lote grava `video_snapshots`, recalcula o score e reagenda.
3. **Intervalo adaptativo** (`scheduler.py`): < 6 h → 30 min; < 24 h → 1 h; < 72 h → 3 h; < 7 d → 12 h; depois
   24 h; nota ≥ 70 divide por 2, < 25 multiplica por 2; limites 15 min–48 h; sai do radar após 14 dias.
4. **Descoberta de canais novos** (`search_channels`): cara; uso manual/limitado (DISC-04).
5. **Expurgo:** métricas de terceiros com mais de 30 dias são apagadas (`discover purge`).

## Orçamento de cota (balde geral de 10.000/dia, 10% reservado para uso manual)
Exemplo: 200 fontes × 1 consulta/h = 4.800 unidades; 2.000 vídeos ativos com média de 1 snapshot/2h = 24.000
leituras = 480 lotes = 480 unidades. Sobra folga grande; o gargalo é a busca (descoberta de canais), não o
monitoramento. Se `videos.batchGetStats` for confirmado (DISC-07), os snapshots saem do balde geral.

## Trend Score `trend-v1` (previsão experimental)
Componentes 0–1, pesos padrão por canal sobrescrevíveis (`TrendParams`):
| Componente | Cálculo | Peso |
|---|---|---|
| velocity | views/h entre os 2 últimos snapshots, escala log (1,0 = 20 mil/h) | 0,18 |
| growth | sigmoide(2·log2(vph atual / vph médio da vida)) — ganhando tração agora? | 0,12 |
| acceleration | sigmoide(4 · Δvph/Δt / vph anterior) | 0,10 |
| engagement | (likes + 3·comentários)/views ÷ 5% | 0,10 |
| freshness | exp(−idade/48 h) | 0,12 |
| outperformance | alcance ajustado pela idade (views/idade^0,5) ÷ mediana do canal (≥ 3 vídeos), sigmoide do log2 | 0,20 |
| niche_relevance | 0–1 vindo do classificador de nicho (DISC-05) | 0,10 |
| reuse_potential | 0–1: existe licença? formato conversa/rosto? duração longa? (DISC-05) | 0,08 |
`score = 100 × média ponderada dos componentes disponíveis × (1 − 0,6 × saturação)`, com
`saturação = max(saturação do assunto, 1 − e^(−cortes semelhantes/5))`.
`confidence` = fração do peso que tinha dado. Tudo é gravado em `trend_scores.components` para calibração.

**Não é critério:** views absolutas (teste `test_not_absolute_views_young_fast_beats_old_big`).

## Limitações conhecidas
- Pesos e constantes são chute informado, não ajustados com dados (Fase 6 calibra).
- "Cortes semelhantes já publicados" depende de fonte de dados que ainda não temos (busca é cara).
- `mostPopular` não serve de radar geral desde 2025-07.
