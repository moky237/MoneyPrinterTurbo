# 04 — Transcrição

**Estado:** viabilidade medida; módulo `cortes/transcribe` ainda não implementado (Fase 3, issues TRX-*).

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
