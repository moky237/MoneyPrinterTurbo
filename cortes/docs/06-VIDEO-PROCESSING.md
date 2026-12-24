# 06 — Processamento de vídeo

**Estado (2026-12-24, sessão 2):** implementado em `cortes/edit/` (ADR-018) e rodado em vídeo licenciado real.
- Visão: YuNet a 8 fps em 640 px; troca de plano por histograma **ou** diferença de pixels (corrigido após erro
  real em estúdio de fundo verde); faixas por IoU; falante ativo pelo movimento da boca.
- Câmera: single (segue o rosto; zoom até 1,25 em plano aberto), split (só com alternância rápida real), fit
  (sem rosto ou rostos pequenos e distantes: quadro inteiro sobre fundo desfocado). Zona morta + suavização de
  **fase zero** (sem atraso, possível porque é offline) + trava que mantém o rosto inteiro no recorte.
- Pausas > 0,45 s viram 0,20 s; loudnorm 2 passos; legendas ASS por palavra; render ffmpeg → OpenCV → NVENC.
- **ffmpeg fixado em 7.1** (`imageio-ffmpeg==0.6.0`): o 9.0.2 exige driver NVIDIA ≥ 610 para NVENC e esta máquina
  tem 560.94. O motivo de qualquer queda para libx264 fica em `render_info.encoder_fallback_reason`.
- QA: alerta de revisão humana para trecho ≥ 3 s sem rosto (possível material de terceiros embutido).
O que segue é o desenho original, mantido como referência.

## Pipeline por corte
1. **Proxy de análise:** 640 px de largura, 10 fps, só o trecho ± margem (barato em disco e CPU).
2. **Cenas:** `scdet` (ffmpeg) ou PySceneDetect → cada plano é reenquadrado de forma independente.
3. **Rostos:** YuNet (OpenCV, MIT) ou MediaPipe Tasks a cada N frames + tracker (IoU/centro), por plano.
4. **Falante ativo:** diarização (quem fala quando) × rosto com mais movimento labial/energia, ou atribuição
   rosto↔falante pela correlação entre abertura da boca (landmarks) e energia do áudio. TalkNet/Light-ASD só se
   a licença dos pesos for compatível (não encontrada em R1).
5. **Câmera virtual 9:16:** alvo = centro do rosto ativo; suavização por filtro (One-Euro/Kalman) + zona morta
   (não move se o deslocamento for pequeno) + velocidade máxima → nada de tranco (o usuário já rejeitou movimento
   com tranco em outros canais).
6. **Layouts:** 1 pessoa (crop seguindo); 2 pessoas falando alternado (corte seco no plano do falante, com
   histerese mínima de ~1,5 s); 2 pessoas em cena (split vertical 50/50); grupo (plano aberto com blur de fundo).
7. **Áudio:** `afftdn` leve, `loudnorm` para −14 LUFS integrado / −1 dBTP (padrão dos canais existentes);
   remoção de silêncios > X ms só entre frases, nunca dentro da fala.
8. **Render final:** 1080×1920, 30 fps, H.264 (NVENC p5 para preview; libx264 no final se houver tempo), legendas
   ASS queimadas pela libass, marca do canal, título visual opcional nos 3 primeiros segundos.
Evitar: zoom aleatório, transição a cada frase, efeitos "de template".
