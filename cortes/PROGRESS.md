# Diário de progresso

Leia isto primeiro ao retomar o trabalho. Depois: `backlog/BACKLOG.md` (status por issue) e `docs/16-DECISIONS.md`.

## Como retomar
```bash
cd c:/MoneyPrinterTurbo/cortes
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m cortes.cli --help
```
Ambiente próprio em `cortes/.venv` (não usar o `.venv` da raiz, que é dos pipelines em produção).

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
