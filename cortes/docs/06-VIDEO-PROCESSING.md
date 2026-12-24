# 06 — Processamento de vídeo

**Estado:** desenho (Fase 4). Verificado: ffmpeg 7.1 com NVENC H.264/HEVC, libass, loudnorm, afftdn, scdet,
silencedetect, blackdetect funcionando nesta máquina.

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
