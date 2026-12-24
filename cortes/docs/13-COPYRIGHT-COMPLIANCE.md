# 13 — Direitos autorais e conformidade

> Não é aconselhamento jurídico. Fontes e datas em `research/R3-politicas-e-viralizacao.md`.

## Oficial × licença × projeto (revisão de 2026-12-24, fontes em `research/R5-fontes-das-regras-de-direitos.md`)
Cada motivo de bloqueio que `cortes/rights.py` devolve começa com uma etiqueta:
- `[oficial:regra]`: exigência de lei ou de política escrita da plataforma (fonte e trecho no R5). Não é configurável.
- `[licenca:regra]`: termo da própria licença (rede, canal, monetização, duração, validade, revogação). A Lei 9.610,
  art. 4º, manda interpretar a licença de forma restritiva. Não é configurável.
- `[projeto:regra]`: escolha conservadora **nossa**, sem exigência oficial direta. É configurável por canal em
  `channel.settings["rights_policy"]` e vem **ligada por padrão**.

| Regra (`RULES` em rights.py) | Tipo | Onde vale | Fonte |
|---|---|---|---|
| `no_license`: sem licença ativa → bloqueado | oficial | processar e publicar | Lei 9.610 art. 29; YouTube answer/2797449 |
| `license_terms`: rede, canal, monetização e duração da licença | licença | publicar | Lei 9.610 art. 4º |
| `attribution`: crédito obrigatório | oficial | publicar | Lei 9.610 art. 24 II e 108; CC BY 3(a)(1) |
| `consent_commercial`: consentimento de imagem e voz em canal monetizado | oficial (na prática) | publicar | CC art. 20; STJ Súmula 403 |
| `consent_unmonetized`: consentimento em canal não monetizado | projeto (`require_consent_unmonetized`) | publicar | boa prática (R5 §9) |
| `yt_short_claim_60s`: Short > 60 s exige allowlist de Content ID | projeto (`youtube_allowlist_over_60s`) | publicar no YouTube | o bloqueio de Short > 1 min com reivindicação é oficial (answer/15424877); exigir allowlist é nosso. **Duração desconhecida continua bloqueando.** |
| `editorial_value`: canal monetizado + fonte de terceiros exige valor editorial marcado por humano | projeto (`editorial_value_monetized`) | publicar | derivada de answer/1311392 ("applies even if you have permission") |
| `evidence`, `own_requires_owned`, `paused` | projeto | ambos | coerência interna |
| Originalidade na Meta e no TikTok | **aviso**, não bloqueio | publicar | Meta 2026-03 e Instagram 2026-04: legenda e borda não bastam; TikTok: For You |

**Mudança feita na revisão:** o consentimento das pessoas saiu de `can_process` e foi para `check_publication`.
Processar internamente (transcrever, analisar, renderizar para revisão) não divulga a imagem de ninguém. A lei trata
da divulgação (CC art. 20). Exigir consentimento antes de processar era mais restritivo que a lei.

**O que continua rígido em todas as situações:** licença ativa, termos da licença, crédito, consentimento em uso
comercial, nada de baixar do YouTube (ADR-004), TTL de 30 dias para métricas de terceiros e a trava de métricas
derivadas da API (ADR-011).

## Regras que o software impõe (`cortes/rights.py`, testes em `tests/test_rights.py`)
1. **Descoberto ≠ autorizado.** O radar encontra oportunidades em qualquer canal público. Cadastrar ou descobrir
   uma fonte não autoriza nada. A autorização é uma `License` com evidência, criada numa etapa separada.
2. **Fail-closed:** sem licença ativa (não revogada, dentro da validade) → bloqueado. Isso vale para `ingest`
   (`media/ingest.py` chama `can_process` e audita a recusa) e, de novo, para a publicação.
3. A licença precisa de `allow_reuse`, de evidência registrada (texto ou arquivo com SHA-256), para CC BY de uma cópia
   da página da licença com hash, e de texto de crédito quando a licença exige atribuição.
4. Na publicação: rede autorizada, canal autorizado, monetização autorizada (se o canal é monetizado), duração
   máxima da licença, consentimento (regras acima).
5. **Precedência estrita:** se existe qualquer licença específica do vídeo (mesmo revogada ou vencida), a licença da
   fonte inteira é ignorada para esse vídeo. Ela não amplia nem ressuscita o que a específica restringiu.
6. A rede é normalizada e validada (youtube, tiktok, instagram, facebook). Licença `own` exige fonte marcada como
   nossa (`Source.owned`).
7. Canal pausado (por exemplo, por strike) bloqueia tudo.
8. Revogação: `license-revoke` bloqueia publicações futuras na hora (a checagem é refeita no envio). Retirar do ar
   o que já foi publicado fica com o job de revogação (CPY-04, Fase 5).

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
