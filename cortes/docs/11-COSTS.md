# 11 — Custos

**Estado:** levantamento. Nenhum serviço pago foi contratado.

| Item | Custo | Observação |
|---|---|---|
| Transcrição local (faster-whisper) | R$ 0 (energia) | CPU: ~0,5–1,5× o tempo do áudio (medido) |
| Render local (NVENC/libx264) | R$ 0 (energia) | |
| YouTube Data/Analytics API | R$ 0 | limitado por cota |
| Upload-Post | US$ 24–438/mês conforme plano | plano atual do usuário não verificado |
| LLM (seleção de cortes) | variável | estimativa a medir na Fase 3: ~1 chamada de mapa + 1 de propostas + 1 de 2ª avaliação por vídeo |
| VPS 16 GB | já existente | |
| Disco | **necessário** | C: com 7 GB livres; recomenda-se liberar espaço ou disco dedicado |

## Controles a implementar (COST-*)
- Cache de transcrições e análises por hash (já previsto pela idempotência das tarefas).
- Análise em baixa resolução/modelo pequeno; render e modelo grande só nos selecionados.
- Orçamento diário/mensal por canal (`channels.daily_budget_usd`/`monthly_budget_usd`), contabilidade de tokens
  por chamada na camada `llm/`, bloqueio ao estourar.
- Estimativa de custo por vídeo exibida antes de processar.
- Limpeza automática de temporários e de mídia sem candidatos aprovados após N dias.
