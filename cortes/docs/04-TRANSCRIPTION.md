# 04 — Transcrição

**Estado (2026-12-24, sessão 2):** implementado em `cortes/transcribe/whisper.py` (TRX-01, 02, 04 `done`).
- 1º passo: `small` int8 na CPU no vídeo inteiro, cache por mídia+modelo, parcial gravado a cada 60 s (escrita
  atômica), retomada do ponto onde parou. Real: 795 s de áudio em 470 s (RTF 0,59), pico de 1,1 GB, 2 099 palavras.
- 2º passo: `medium` só na janela de cada corte (±0,4 s) antes do render, com cache em `transcripts/windows/`.
  Real: ~115–155 s por janela de ~60–75 s (RTF ~1,6–2,1 na CPU, disputando com o render).
- Áudio decodificado pelo ffmpeg direto para numpy (ADR-014); modelos locais, `local_files_only`.
- GPU: preparado (`CORTES_WHISPER_DEVICE=cuda`), bloqueado por cuBLAS/cuDNN (TRX-03).
- Diarização por áudio ainda não (TRX-05); o falante ativo vem do vídeo (doc 06).

## Medições reais (2026-12-24, esta máquina, áudio próprio do usuário, 65 s, pt-BR)
| Configuração | Carga | Transcrição | RTF | Palavras | Observação |
|---|---|---|---|---|---|
| small int8, CPU | 3,7 s | 34,3 s | 0,53 | 151 | texto correto, "por quê" sem acento |
| medium int8, CPU | 13,8 s | 96,2 s | 1,48 | 152 | texto correto |
| qualquer, CUDA | — | — | — | — | **falha: `cublas64_12.dll` ausente** |
Projeção: 1 h de podcast ≈ 32 min (small) ou ≈ 89 min (medium) na CPU. Não medido em GPU (ADR-009).

## Desenho
1. **Passo barato:** áudio 16 kHz mono (ffmpeg) → faster-whisper `small` int8 com VAD → texto + timestamps
   aproximados do vídeo inteiro. Serve para a seleção de candidatos.
2. **Passo caro só nos candidatos:** `medium` (ou large-v3 em GPU 8 GB) nos trechos escolhidos ± 10 s, com
   `word_timestamps=True`; alinhamento WhisperX (wav2vec2 PT: `jonatasgrosman/wav2vec2-large-xlsr-53-portuguese`)
   se a precisão por palavra do Whisper não bastar para as legendas (medir).
3. **Diarização:** pyannote community-1 (CC-BY-4.0, token HF), só nos vídeos com mais de uma voz.
4. **Eventos:** pausas e silêncios pelos gaps entre palavras + `silencedetect`; risadas: whisper às vezes emite
   "(risos)"; sem garantia → classificador de áudio como melhoria futura (TRX-06); mudança de assunto por
   similaridade de embeddings entre janelas (TRX-07).
5. **Saída** (JSON versionado): idioma + probabilidade, segmentos, palavras {start, end, word, probability,
   speaker}, pausas, confiança média, modelo/versão.
6. **Cache:** chave `sha256(mídia) + modelo + parâmetros`; o arquivo fica em `data/transcripts/` e a tarefa usa
   essa chave como `idempotency_key`.
Idiomas: pt-BR e en no início; o idioma é parâmetro, não código.
