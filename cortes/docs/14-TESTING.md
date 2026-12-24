# 14 — Testes

`cd cortes && .venv/Scripts/python.exe -m pytest -q`

## Situação em 2026-12-24
Resultado da última execução está em `../PROGRESS.md`. Cobertura atual:
| Arquivo | O que prova |
|---|---|
| `test_rights.py` (18) | fail-closed, rede/canal/monetização, revogação/validade, evidência, CC BY com hash, regra dos 60 s, valor editorial, conteúdo próprio, canal pausado, precedência da licença por vídeo, modo auto desligado |
| `test_jobs.py` (11) | idempotência, prioridade + capacidades, **concorrência (80 tarefas × 6 threads sem duplicata)**, lease vencido + dono antigo perde, backoff → dead, worker (sucesso, falha temporária, falha permanente, checkpoint) |
| `test_trends.py` (13) | velocidade, score não depende de views absolutas, desempenho relativo ao canal, saturação, dados faltando, baseline, agendador, cota atômica + virada de dia no Pacífico, parse de duração, pipeline de descoberta, expurgo de 30 dias respeitando fontes próprias |

| `test_storage.py` (2) | proteção de espaço em disco, limpeza só de temporários antigos dentro de `tmp/` |

Total em 2026-12-24: **44 testes passando**, incluindo uma regressão para cada achado da revisão independente.

## Regras
- **Dublês só em teste unitário e sempre identificados.** `test_discovery_pipeline_with_fake_transport` usa
  `httpx.MockTransport`: prova parsing e contabilidade de cota, **não** prova que a API real responde assim.
  A integração real fica em DISC-06 até rodar com chave.
- Testes audiovisuais (Fase 3+) só com mídia própria do usuário (ex.: gravações em `storage/narrado/`) ou gerada
  sinteticamente (`ffmpeg -f lavfi testsrc2/sine`).
- Issue só fecha com os critérios de aceitação cumpridos e o teste correspondente passando.

## Atualização 2026-12-24 (sessão 2): 101 testes
| Arquivo | O que prova |
|---|---|
| `test_autodiscover.py` | radar autônomo com dublê da API: buscas em rodízio, perfil de canal, histórico pela tração real, Trend Score com linha de base do canal, saturação, promoção, modo conforme (derivadas desligadas), assuntos exigem 2 canais, tick periódico idempotente, aprendizado/rebaixamento/canal pequeno viralizando, **regressão do autobloqueio do SQLite com cliente real + MockTransport** |
| `test_phase3.py` | unidades de frase, fronteira de assunto, sinais, `untrusted`, roteador (cache, orçamento em chamadas e em US$ com preço conservador, reparo em cache, queda para o próximo modelo), seleção com transcrição maliciosa, contexto do mapa embrulhado como não confiável, veto e corte sem veredito, ajuste do avaliador não entra em trecho de terceiros, **licença rechecada em analisar e renderizar** |
| `test_edit.py` | EDL na grade de quadros, legendas na área segura, câmera (turnos, split, rosto dentro do recorte em virada brusca), troca de plano com fundo igual, layout fit para qualquer proporção, render sintético ponta a ponta com áudio e QA (incluindo o alerta de trecho sem rosto), detecção de NVENC pelo stderr |
| `test_api.py` | painel: visão geral, radar nos dois modos, snapshots, fontes, aprovar/rejeitar com auditoria, aprendizado da fonte uma vez por transição, CSRF, Host desconhecido, path traversal, Range |
Material audiovisual dos testes: só sintético (lavfi do ffmpeg). O teste com vídeo real usa o arquivo CC BY da TV Brasil
registrado com licença e evidência (PROGRESS), fora da suíte automática.
