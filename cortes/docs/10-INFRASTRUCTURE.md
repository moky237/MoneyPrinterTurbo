# 10 — Infraestrutura

## Hardware real verificado em 2026-12-24 (esta máquina)
| Item | Valor | Fonte |
|---|---|---|
| GPU | **1× GTX 1050 Ti 4 GB** (Pascal, compute 6.1), driver 560.94, CUDA 12.6 | `nvidia-smi` |
| GPU em uso por outros apps | ~2,1 GB ocupados (OBS, Chrome, PowerToys) | `nvidia-smi` |
| CPU | Intel i5-7500, 4 núcleos / 4 threads | `wmic` |
| RAM | 12,8 GB | `wmic` |
| Disco C: | **7,2 GB livres de 479 GB (99% cheio)** | `wmic` |
| Disco E: | 23 GB livres de 479 GB | `wmic` |
| ffmpeg | 7.1 (imageio-ffmpeg) com h264/hevc/av1_nvenc, libx264, libass, loudnorm, afftdn, scdet, silencedetect, blackdetect | `-encoders/-filters` |
| NVENC | **H.264 e HEVC funcionando** (teste de 5 s 1080p) | teste real |
| Docker 29.5, Node 24.20, Python 3.12.4 | instalados | |
| Tailscale | instalado | PATH |

A GTX 1070 8 GB e a segunda 1050 Ti citadas no pedido **não estão nesta máquina**. As decisões abaixo valem para
o que existe; quando as outras placas forem instaladas, cada uma vira um worker separado.

## Limites e consequências
- **Disco é o gargalo nº 1.** Um podcast de 1 h em 1080p tem 1–3 GB. Com 7 GB livres no C:, o processamento
  precisa ir para outro disco (`CORTES_DATA_DIR`), com limpeza automática de temporários (FND-10) e política de
  "só a mídia dos vídeos com candidatos aprovados fica". Recomendação ao usuário: liberar espaço ou disco dedicado.
- **VRAM de 4 GB com ~2 GB já ocupados** por OBS/Chrome: modelos de GPU precisam caber em ~1,8 GB, ou rodar com
  esses apps fechados. Whisper medium int8 (~1,5 GB) caberia apertado; large-v3 não.
- **VRAM não se soma entre placas.** Distribuição por tarefa: GPU 8 GB → transcrição/diarização; 4 GB → detecção
  facial e NVENC (o NVENC é um bloco separado, com pouca VRAM).
- **Pascal:** sem Tensor Cores; `float16` lento ou ausente no CTranslate2 → usar `int8`/`int8_float32`. PyTorch atual
  ainda distribui builds CUDA 12 com sm_61, mas é preciso conferir a versão exata antes de instalar (pyannote/WhisperX)
  — issue INF-03.
- **NVENC Pascal:** H.264/HEVC sim; AV1 não (o encoder aparece no ffmpeg, mas a placa não tem; não usar). Qualidade
  NVENC Pascal < libx264 slow: usar NVENC para preview e `libx264 -preset medium` no render final se o tempo permitir.

## Distribuição VPS × PC (desenho)
| VPS (16 GB) | PC local |
|---|---|
| PostgreSQL, API, painel | transcrição, diarização |
| descoberta + agendamento (só HTTP/API) | detecção facial, render, QA visual |
| publicação, analytics, backups | inferência local, se houver |
Rede privada via Tailscale (já instalado); nenhum serviço interno exposto publicamente.

## Docker Compose (Fase 5/7)
`postgres`, `api`, `worker-vps`, `minio` (opcional). Workers de GPU rodam nativos no Windows (passar GPU para
Docker no Windows exige WSL2 + driver; avaliar depois). Não subir containers neste PC enquanto o disco estiver cheio.
