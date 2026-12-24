# 13 — Direitos autorais e conformidade

> Não é aconselhamento jurídico. Fontes e datas em `research/R3-politicas-e-viralizacao.md`.

## Regras que o software impõe (implementado em `cortes/rights.py`, testado em `tests/test_rights.py`)
1. **Descoberto ≠ autorizado.** Cadastrar fonte não autoriza nada; a autorização é uma `License` com evidência.
2. **Fail-closed:** sem licença ativa (não revogada, dentro da validade) → bloqueado.
3. A licença precisa: `allow_reuse`; evidência registrada (texto/arquivo com SHA-256); para CC BY, cópia da página
   da licença com hash; consentimento de imagem/voz das pessoas (Código Civil art. 20) quando não é conteúdo
   próprio; texto de crédito quando exige atribuição.
4. Na publicação: rede autorizada, canal autorizado, monetização autorizada (se o canal é monetizado), duração
   máxima da licença.
5. **YouTube > 60 s sem allowlist de Content ID do licenciante → bloqueado** (claim bloqueia Short > 60 s no mundo todo).
6. **Canal monetizado + fonte de terceiros exige valor editorial próprio marcado por humano** (a política de
   conteúdo reutilizado vale mesmo com permissão).
7. **Precedência estrita:** se existe qualquer licença específica do vídeo (mesmo revogada/vencida), a licença da
   fonte inteira é ignorada para esse vídeo: ela não amplia nem ressuscita o que a específica restringiu.
7b. Rede é normalizada e validada (youtube/tiktok/instagram/facebook); duração desconhecida é negada onde importa
   (YouTube sem allowlist, licença com duração máxima); licença `own` exige fonte marcada como nossa (`Source.owned`).
8. Canal pausado (ex.: strike) bloqueia tudo.
9. Revogação: `license-revoke` bloqueia publicações futuras na hora (a checagem é refeita no envio). Retirar do ar
   o que já foi publicado: job de revogação (CPY-04, Fase 5).

## Tipos de licença
`own` (conteúdo nosso), `written_license` (autorização escrita do titular), `creator_program` (programa oficial de
clipping do criador), `cc_by` (Creative Commons BY verificado), `public_domain`.

## O que a autorização escrita deve conter (checklist para o usuário)
Titular e quem assina; obras/canais cobertos; redes e contas nossas autorizadas; permissão de editar (e limites);
**permissão de monetizar**; formato do crédito; compromisso de allowlist no Content ID (se o titular usa Content ID);
autorização de imagem/voz das pessoas que aparecem; prazo; como revogar e prazo para retirar do ar; foro.

## Modelos de operação recomendados (R3)
1. **Canal oficial de cortes do criador** (o YouTube aceita explicitamente canal que "primarily features the
   uploading creator"): menor risco.
2. **Campanha de clipping licenciada** + transformação real (contexto, comentário, análise originais).
3. Evitar: canal só de cortes crus de vários criadores, mesmo com permissão (risco de "conteúdo reutilizado",
   redução de alcance anunciada em 2026-10 e regras da Meta para reposts).

## Música e outros elementos
Mesma regra dos canais existentes: só trilhas com licença comprovada (incompetech/CC BY com crédito via
`auto/musica.py`), nunca `resource/songs`. Avisos de direitos autorais por música já ocorreram em 2026-12-23.
