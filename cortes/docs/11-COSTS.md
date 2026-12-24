# 11 — Custos

**Estado:** levantamento. Nenhum serviço pago foi contratado.

| Item | Custo | Observação |
|---|---|---|
| Transcrição local (faster-whisper) | R$ 0 (energia) | CPU: ~0,5–1,5× o tempo do áudio (medido) |
| Render local (NVENC/libx264) | R$ 0 (energia) | |
| YouTube Data/Analytics API | R$ 0 | limitado por cota |
| Upload-Post | US$ 24–438/mês conforme plano | plano atual do usuário não verificado |
| IA (seleção de cortes) | **medido:** 3 chamadas por vídeo (mapa, propostas, avaliação); vídeo de 13 min = 11 509 tokens de entrada + 2 984 de saída | custo **estimado** a preço de tabela: US$ 0,0101 por vídeo; custo **real** US$ 0 (chave do nível gratuito, 20 req/dia por modelo, compartilhada com a produção). Ver abaixo |
| VPS 16 GB | já existente | |
| Disco | **necessário** | C: ~20 GB e E: ~21 GB livres; alternativas em docs/10 |

## Controles a implementar (COST-*)
- Cache de transcrições e análises por hash (já previsto pela idempotência das tarefas).
- Análise em baixa resolução/modelo pequeno; render e modelo grande só nos selecionados.
- Orçamento diário/mensal por canal (`channels.daily_budget_usd`/`monthly_budget_usd`), contabilidade de tokens
  por chamada na camada `llm/`, bloqueio ao estourar.
- Estimativa de custo por vídeo exibida antes de processar.
- Limpeza automática de temporários e de mídia sem candidatos aprovados após N dias.

## Medições reais (2026-12-24)
- **Transcrição** (CPU i5-7500, small int8): 795 s de áudio em 470 s (RTF 0,59), pico de 1,1 GB de RAM. Custo: energia.
- **Seleção por IA**: 3 chamadas, 19,3 s, 11 509 + 2 984 tokens, estimativa de US$ 0,0101 (gemini-3.7-flash
  e gemini-3.1-flash-lite a preço de tabela). Reexecução pelo cache: 0 chamadas, 2 s.
- **YouTube Data API**: 1 ciclo de descoberta = 12 unidades do balde geral + 3 de busca (de 10 000 e 100 por dia).
- **Render**: ver PROGRESS (tempos por etapa gravados em `clips.render_info`).

## Por que a chave atual não serve para operar (ADR-015)
O nível gratuito do Gemini: 20 requisições/dia por modelo e projeto, compartilhadas com os pipelines em produção
(um vídeo gasta 2 do modelo principal e 1 do avaliador); o conteúdo pode ser usado pelo Google para melhorar
produtos. Para operar com material de parceiros: chave própria em projeto pago. Com os preços da tabela usada no
código (`llm/providers.py: PRICES`), 100 vídeos de 1 h/mês ficariam na casa de poucos dólares de IA; conferir a
tabela oficial antes de contratar. Nada foi contratado.
