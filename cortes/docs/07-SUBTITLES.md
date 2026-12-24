# 07 — Legendas

**Estado (2026-12-24, sessão 2):** implementado em `cortes/edit/captions.py`: ASS por palavra com destaque da
palavra falada (amarelo), blocos de até 3 palavras/2 linhas, Montserrat ExtraBold (OFL, em `assets/fonts`),
área segura de Shorts (topo 288, base 672, esquerda 65, direita 192 px), hook no topo nos primeiros segundos,
crédito da licença no topo durante todo o corte. Presets por canal: pendente (EDT-05).

- **Motor próprio gerando ASS** (Advanced SubStation Alpha) renderizado pela libass no ffmpeg. Vantagens: fontes
  próprias, contorno/sombra, karaokê por palavra (`\k`, `\kf`), animação (`\t` para escala/cor), posicionamento
  por evento (`\pos`, `\an`).
- **Blocos:** 1–3 palavras por bloco para Shorts (preset), máximo de caracteres por linha e quebra que não separa
  artigo/preposição do substantivo nem número da unidade.
- **Destaque:** palavra falada no momento muda de cor/escala; palavras-chave (números, nomes, negações, termos
  emocionais) em cor de destaque fixa. O canal Aconteceu já usa palavras em amarelo; cada canal novo terá preset
  próprio, sem copiar identidade visual de terceiros.
- **Áreas seguras:** presets por rede (interface do YouTube/TikTok/Reels cobre base e lateral direita); a legenda
  fica no terço médio-inferior, nunca sobre o rosto (posição dinâmica usando a caixa do rosto do passo 06).
- **Correção ortográfica contextual:** LLM corrige só grafia/pontuação com restrição "não mudar palavras ditas";
  o diff é verificado (distância de edição por palavra) e mudanças de sentido são rejeitadas.
- **Presets por canal** em `channels.settings.captions` (fonte, tamanhos, cores, contorno, animação, palavras/bloco).
