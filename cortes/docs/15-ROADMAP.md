# 15 — Roadmap

| Fase | Escopo | Estado (2026-12-24) |
|---|---|---|
| 1 Fundação | pesquisa, arquitetura, banco, fila, workers, canais, fontes, licenças | ✅ concluída (ver backlog FND-*, exceto FND-08/09/10) |
| 2 Descoberta | monitoramento, snapshots, Trend Score, cota, TTL | 🟡 código + testes unitários; **bloqueada para teste real: falta chave da API** |
| 3 Inteligência | transcrição, diarização, candidatos, Viral Score, 2ª avaliação, camada LLM | ⏳ próxima; viabilidade de transcrição medida |
| 4 Produção | reenquadramento, legendas, render, QA, dedup | ⏳ |
| 5 Operação | API + painel, aprovação, agendamento, publicação em ambiente de teste | ⏳ |
| 6 Otimização | analytics, experimentos, calibração, custos | ⏳ (precisa de publicações reais) |
| 7 Escala | multicanal operacional, workers remotos, automação controlada | ⏳ |

## Bloqueios que dependem do usuário
1. **Chave da YouTube Data API** (projeto no Google Cloud) para validar a Fase 2.
2. **Espaço em disco** (C: 7 GB livres, E: 23 GB) antes de processar vídeos reais.
3. **GPU:** instalar cuBLAS/cuDNN (~1 GB) para transcrever na 1050 Ti, ou continuar na CPU.
4. **Fontes autorizadas:** qual criador/canal, com que autorização escrita. Sem isso, as Fases 3–4 são testadas
   só com mídia própria.
5. **Modelo de negócio:** canal oficial do criador vs campanha licenciada vs canal transformativo (ver 13).
