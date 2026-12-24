# 08 — Publicação

**Estado:** desenho (Fase 5). Nenhuma publicação real foi feita nem será feita sem autorização do usuário.

## Reaproveitamento do que existe
- `app/services/upload_post.py` (cliente Upload-Post com status assíncrono) e `auto/postagem.py` (estados por rede:
  feito / no_servico / incerto / falhou / desistiu; consulta histórico antes de qualquer reenvio; trava de processo).
- Decisão: **não editar esses arquivos.** Criar `cortes/publish/upload_post.py`, um adaptador que reutiliza a
  mesma lógica (porta testada do algoritmo de `postagem.py`) sobre a tabela `publications` do novo banco.

## Modelo
`publications(clip_id, channel_id, platform, account_id, status, idempotency_key, provider_request_id,
scheduled_for, published_url, attempts, last_error, rights_decision JSON, created_at, ...)`
- Uma linha e uma tarefa por (corte, rede, conta). Falha no YouTube não bloqueia as outras redes.
- `idempotency_key = publish:<clip>:<platform>:<account>`; estado `uncertain` (conexão caiu durante o envio) só
  reenvia depois de consultar status/histórico do provedor; sem resposta do provedor → não reenvia.
- Imediatamente antes do envio: `rights.check_publication` de novo; se negar, a publicação vira `blocked` com
  os motivos, e nada é enviado.
- Limites diários: por canal (`max_publications_per_day`) e por rede/conta (Upload-Post: TikTok 15, YouTube 30,
  IG 50, FB 25; TikTok via API direta: ~15 e só privado sem auditoria).
- Título, descrição e hashtags gerados por LLM com regras: sem promessa que o corte não entrega; crédito da fonte
  (`attribution_text`) obrigatório quando a licença exige; créditos de música quando houver (regra do incompetech).
- Divulgação de conteúdo alterado: `containsSyntheticMedia` só quando houver voz/imagem sintética realista.

## Modos
1. **manual:** nada é agendado; o humano publica.
2. **semi:** o sistema agenda só o que foi aprovado na tela de aprovação.
3. **auto:** só fonte autorizada + QA aprovado + `CORTES_ALLOW_AUTO=1`. Desligado por padrão.

## Alertas
Falha definitiva, strike/claim e licença revogada com publicação ativa → alerta (e-mail/Telegram a definir) e
pausa automática do canal em caso de strike.
