# R2: APIs, cotas, custos e restrições (descoberta, publicação e analytics)

- **Data da pesquisa:** 2026-12-24. Todos os links foram acessados nessa data, salvo indicação contrária.
- **Legenda:** **[V]** verificado na documentação oficial (citada). **[S]** fonte secundária (imprensa ou blog), sem confirmação oficial. **[I]** inferência nossa. "não encontrado" quer dizer que procuramos e o número não estava na fonte.
- **Ressalva de método:** as páginas foram lidas por uma ferramenta de busca e extração. As citações são trechos ou paráfrases fiéis, mas antes de codificar limites rígidos convém conferir manualmente os números críticos (cotas e limites de posts).

---

## 1. YouTube Data API v3

### 1.1 Cotas e custo por método (mudou em 2026)

| Método | Custo | Bucket / limite padrão | Status |
|---|---|---|---|
| `search.list` | 1 por chamada | **bucket próprio: 100 chamadas/dia** | [V] |
| `videos.insert` | 1 por chamada | **bucket próprio: 100 chamadas/dia** | [V] |
| `videos.list` | 1 | bucket geral, 10.000 unidades/dia | [V] |
| `channels.list` | 1 | bucket geral | [V] |
| `playlistItems.list` | 1 | bucket geral | [V] |
| `activities.list` | 1 | bucket geral | [V] |
| `videos.batchGetStats` (novo) | 1 | **bucket próprio: 10.000/dia, 600/min** | [V] |
| `captions.list` / `download` / `insert` | 50 / 200 / 400 | bucket geral | [V] |

Fontes: https://developers.google.com/youtube/v3/determine_quota_cost ; https://developers.google.com/youtube/v3/docs/videos/batchGetStats ; https://developers.google.com/youtube/v3/revision_history

**O que mudou (pelo revision history oficial) [V]:**
- **2025-12-04:** a documentação do custo de upload caiu de "aproximadamente 1600" para "aproximadamente 100" unidades.
- **2026-06-01:** começa a "granular quota". `videos.insert` e `search.list` passam a ter buckets próprios, e os demais métodos ficam no bucket existente de 10.000 unidades. Pedidos de aumento passam a ser avaliados por método, via [Quota Extension Form](https://support.google.com/youtube/contact/yt_api_form).
- **2026-06-03:** novo método `videos.batchGetStats` (até 50 IDs, devolve `viewCount`, `likeCount`, `commentCount`, `publishTime` e `duration`), com bucket próprio de 10.000 chamadas/dia.
- **2026-11-02:** uploads via `videos.insert` de projetos **não verificados deixam de ser forçados a privado**. O padrão passa a ser `public` se `privacyStatus` for omitido, o que reverte a política de 28/07/2020.

> Atenção: o valor "search.list = 100 unidades", muito citado em tutoriais e o que estava no enunciado desta pesquisa, **está desatualizado**. Hoje a chamada custa 1, mas há um teto de 100 chamadas/dia. Na prática a busca continua sendo o recurso mais escasso: 100 buscas/dia por projeto.

### 1.2 Estratégia barata de monitoramento [I, com base nos fatos acima]
1. **Canais conhecidos:** chamar `channels.list?part=contentDetails` uma vez por canal para obter `relatedPlaylists.uploads` e guardar em cache permanente. Depois, `playlistItems.list` (1 unidade, até 50 itens por página [V](https://developers.google.com/youtube/v3/docs/playlistItems/list)) para detectar vídeos novos.
2. **Snapshots de métricas:** `videos.batchGetStats` com 50 IDs por chamada, no bucket próprio, dá até 500.000 leituras de vídeo/dia (10.000 chamadas × 50 IDs) sem consumir o bucket geral. Usar `videos.list?id=...` (50 IDs [V](https://developers.google.com/youtube/v3/docs/videos/list)) só quando for preciso `snippet` completo, tags ou `categoryId`.
3. **`search.list`:** reservar as 100 chamadas/dia para **descoberta de canais novos** (por nicho ou palavra-chave, com `publishedAfter` e `order=viewCount`), nunca para monitoramento recorrente.
4. **Orçamento ilustrativo [I]:** 500 canais × 24 verificações/dia = 12.000 chamadas de `playlistItems.list`, acima das 10.000. Por isso é preciso intervalo adaptativo, com canal "quente" verificado de hora em hora e canal "frio" a cada 6 a 12 horas. Também ajuda usar ETag/If-None-Match, mas não encontramos confirmação de que respostas 304 deixem de cobrar cota.

### 1.3 Chart `mostPopular` (mudou em 2025)
- `videos.list?chart=mostPopular` aceita `regionCode` (ISO 3166-1 alpha-2, padrão US) e `videoCategoryId` (padrão "0"), com `maxResults` até 50 e paginação [V](https://developers.google.com/youtube/v3/docs/videos/list).
- **2025-07-10 [V]:** a partir de **21/07/2025**, o `mostPopular` passou a ser alimentado pelos charts **Trending Music, Movies e Gaming**, e não mais pela lista "Trending Now". A mudança acompanha a descontinuação da página Trending ([revision history](https://developers.google.com/youtube/v3/revision_history)).
- **Implicação [I]:** o `mostPopular` **deixou de ser um radar generalista** de vídeos em alta (podcasts, entretenimento, comentário). Para nichos de "cortes" ele tem valor limitado e serve, no máximo, como sinal auxiliar por região e categoria.

### 1.4 Armazenamento de dados: Developer Policies [V]
Fonte: https://developers.google.com/youtube/terms/developer-policies (seção III.E.4; a página não mostra data de atualização)
- Dados **não autorizados**, ou seja, obtidos com API key e não com OAuth do dono do canal: guardar "for no longer than 30 calendar days". Estatísticas obtidas como dados não autorizados: "must not store statistics retrieved as Non-Authorized Data for more than 30 days".
- Dados autorizados (OAuth do próprio canal): dados de YouTube Analytics, Reporting API e estatísticas **podem ficar mais de 30 dias**, desde que a autorização seja reconfirmada a cada 30 dias.
- **Implicação para o snapshot de vídeos de terceiros [I]:** a série temporal bruta de `viewCount` de vídeos alheios precisa ser **apagada ou atualizada em até 30 dias**. O design deve prever (a) TTL de 30 dias nos snapshots brutos de terceiros e (b) guardar no longo prazo apenas **features derivadas e agregadas nossas** (por exemplo, "score calculado", "velocidade relativa ao canal"). Mesmo assim, é bom validar com assessoria jurídica se um dado derivado pode configurar "armazenamento de estatística". Os snapshots dos **nossos** canais (via OAuth) podem ser guardados por mais tempo.
- **Cota extra:** "you can apply for a quota extension by completing an API Compliance Audit" (III.D.3) [V]. Formulário: https://support.google.com/youtube/contact/yt_api_form.

### 1.5 Download de vídeos [V]
- Developer Policies III.E.1 proíbe "download, import, backup, cache, or store copies of YouTube audiovisual content without YouTube's prior written approval".
- Os Termos de Serviço do YouTube (pt-BR, em vigor desde 05/01/2022) proíbem "acessar, reproduzir, fazer download, distribuir..." qualquer Conteúdo, salvo se o Serviço autorizar expressamente ou se houver permissão prévia por escrito do YouTube e, quando aplicável, dos titulares: https://www.youtube.com/static?template=terms
- **Implicação [I]:** o pipeline de corte **não pode depender de baixar vídeos do YouTube** (yt-dlp etc.) sem autorização. A matéria-prima tem de vir do próprio titular (arquivo enviado por ele, acordo de licença, programa de clipping autorizado) ou de conteúdo próprio, o que está em linha com a regra do projeto de usar apenas arquivos autorizados.

---

## 2. YouTube Analytics API e Reporting API

### 2.1 Métricas úteis para Shorts [V]
Fontes: https://developers.google.com/youtube/analytics/metrics ; https://developers.google.com/youtube/analytics/dimensions
- `views`: desde 2025 conta cada início ou replay de Short (ver 2.3).
- `engagedViews`: "viewed past the first frame, or the user clicks/taps to play". Preserva a metodologia antiga de Shorts e é a métrica usada para monetização.
- `averageViewDuration` e `averageViewPercentage`: excluem tráfego de "looping clips" desde 13/12/2021.
- `audienceWatchRatio` e `relativeRetentionPerformance`: curva de retenção, com a dimensão `elapsedVideoTimeRatio`.
- `subscribersGained`, `shares`, `likes`, `comments`, `estimatedMinutesWatched`.
- Dimensão `creatorContentType` com valores `SHORTS`, `VIDEO_ON_DEMAND`, `LIVE_STREAM`, `STORY` e `UNSPECIFIED`, disponível para dados desde 01/01/2019. Permite separar Shorts do restante.
- Sobre escopos: há indicação de que métricas marcadas com asterisco exigem `yt-analytics-monetary.readonly`. Não conseguimos confirmar se `engagedViews` está entre elas [S/não confirmado](https://developers.google.com/youtube/analytics/content_owner_reports).

### 2.2 Latência [V]
- "Data processing typically introduces a latency of 48 to 72 hours". O `endDate` do relatório é truncado para o último dia totalmente processado: https://developers.google.com/youtube/analytics/data_model (seção adicionada em 09/09/2026, segundo o revision history).
- **Implicação [I]:** a calibração do Viral Score com Analytics trabalha com D+3. Para sinal rápido (primeiras horas), usar `viewCount`, `likeCount` e `commentCount` públicos via `videos.list` ou `batchGetStats` nos nossos próprios vídeos.

### 2.3 Mudanças na contagem de views (2025-2026) [V]
Fontes: https://developers.google.com/youtube/analytics/revision_history ; https://developers.google.com/youtube/v3/revision_history
- **31/03/2025:** views de Shorts contam cada início ou replay, "with no minimum watch time requirement" (Data API `viewCount`). No Analytics a mudança vale desde 30/04/2025, com a nova `engagedViews`. Na Reporting API, as novas versões dos relatórios (com coluna `engaged_views`) valem desde 30/06/2025, e as versões antigas ficaram disponíveis até 30/09/2025, prazo depois adiado para 31/10/2025.
- **27/08/2026:** views públicas passam a contar a partir do início da reprodução também para vídeos longos e Live, não só Shorts. Engaged views continuam iguais. Os requisitos do YPP passam a se chamar "qualified Shorts views" e "qualified watch hours".
- **16/11/2026:** co-viewers (pessoas assistindo juntas na TV) passam a entrar nas views públicas e no watch time (long-form, Live e Shorts). Não afeta receita nem elegibilidade ao YPP.
- **03/12/2026 e 06/11/2026:** novos valores de tráfego e local de reprodução: `SHORTS_CONTENT_LINKS`, `SHORTS_FEED`, `IMMERSIVE_LIVE_FEED`.
- **Implicação [I]:** séries históricas de views de Shorts **não são comparáveis** antes e depois de 31/03/2025, nem antes e depois de 27/08 e 16/11/2026. Para calibrar, preferir `engagedViews` e métricas de retenção.

---

## 3. TikTok

### 3.1 Content Posting API [V]
Fontes: https://developers.tiktok.com/doc/content-posting-api-get-started ; https://developers.tiktok.com/doc/content-posting-api-reference-direct-post ; https://developers.tiktok.com/doc/content-posting-api-reference-upload-video ; https://developers.tiktok.com/doc/content-sharing-guidelines
- **Direct Post** (escopo `video.publish`): "Until your app passes the Content Posting API audit, every direct post is restricted to private viewing." Um cliente sem auditoria tem limite de **até 5 usuários postando em 24h**, e as contas precisam estar privadas no momento do post (`SELF_ONLY`).
- **Upload como rascunho (inbox)** (escopo `video.upload`): o usuário recebe notificação e conclui o post no app do TikTok. São no máximo **5 uploads pendentes por usuário em 24h** (`spam_risk_too_many_pending_share`). A documentação não diz se exige auditoria (não encontrado).
- **Limites:** 6 requisições/min por token de usuário nos endpoints de init. Cada criador tem tipicamente **cerca de 15 posts/dia** somados entre todos os clientes Direct Post (`spam_risk_too_many_posts`), além de um teto diário de criadores ativos por app (`reached_active_user_cap`).
- **Regras de UX obrigatórias:** chamar `creator_info/query` antes de cada post, escolha de privacidade sem valor padrão, Comment/Duet/Stitch desligados por padrão, confirmação de uso de música, toggle de conteúdo comercial e consentimento explícito antes do upload.
- **Restrições de uso críticas:** a diretriz proíbe "copying content from other platforms to TikTok" (o conteúdo deve ser original e de criadores autênticos). Também proíbe apps "limited to test applications" ou de uso interno, e cita como exemplo uma ferramenta que só sobe vídeos para contas geridas pela própria equipe. Proíbe ainda adicionar marcas d'água ou links promocionais.
- **Implicação [I]:** um app próprio do projeto **dificilmente passaria na auditoria** (uso interno, conteúdo derivado de outra plataforma). Publicar no TikTok via Upload-Post, que já tem app auditado, é o caminho realista. Ainda assim, o risco de política de conteúdo reaproveitado continua existindo.

### 3.2 Display API (métricas dos próprios vídeos) [V]
- `/v2/video/list/` (escopo `video.list`, até 20 por página) e `/v2/video/query/` devolvem os campos `view_count`, `like_count`, `comment_count`, `share_count`, `duration`, `create_time` e `is_aigc`: https://developers.tiktok.com/doc/tiktok-api-v2-video-object ; https://developers.tiktok.com/doc/tiktok-api-v2-video-list
- Limite de 600 requisições/min (janela deslizante) para video list, video query e user info: https://developers.tiktok.com/doc/tiktok-api-v2-rate-limit
- Não há tempo de exibição nem retenção na Display API (não encontrado). [I] A API só cobre vídeos do usuário autorizado, então não serve para descobrir tendências.

### 3.3 Research API [V]
- Restrita a pesquisadores acadêmicos (EUA, EEE, Reino Unido, Canadá, Suíça), entidades sem fins lucrativos (beta) e casos específicos no Brasil (segurança de jovens). Exige "not-for-profit or non-commercial basis": https://developers.tiktok.com/products/research-api/
- **Conclusão:** **indisponível** para este projeto comercial. Cotas: não encontrado na página.

---

## 4. Instagram (Reels) e Facebook Reels

### 4.1 Instagram Content Publishing [V]
Fonte: https://developers.facebook.com/docs/instagram-platform/content-publishing
- Exige **conta profissional** do Instagram. Há duas rotas de login: *Instagram Login* (`graph.instagram.com`, permissões `instagram_business_basic` e `instagram_business_content_publish`), em que **não é obrigatório ter Página do Facebook** [I, pela existência dessa rota], e *Facebook Login for Business* (Page token, `instagram_basic`, `instagram_content_publish`, `pages_read_engagement`).
- Reels: container com `media_type=REELS` e `video_url` público, depois `media_publish`. O status do container é `IN_PROGRESS`, `FINISHED`, `ERROR`, `EXPIRED` ou `PUBLISHED`; a recomendação é consultar 1×/min por até 5 min. Upload resumível (`rupload.facebook.com`) só existe na rota Facebook Login. Há suporte a **Trial Reels** (`trial_params`, `graduation_strategy` = `MANUAL` ou `SS_PERFORMANCE`).
- **Limite de publicação:** a mesma página diz **"100 API-published posts" em 24h móveis** e, na seção de carrossel, "50 published posts". Ou seja, **é inconsistente**. Consultar `GET /<IG_ID>/content_publishing_limit` em tempo de execução e assumir 50 como limite conservador. O Upload-Post também usa 50/dia para Instagram.

### 4.2 Insights de Reels [V]
Fonte: https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights
- Métricas: `views`, `reach`, `likes`, `comments`, `shares`, `saved`, `reposts`, `total_interactions`, `ig_reels_avg_watch_time`, `ig_reels_video_view_total_time`, `reels_skip_rate`, `crossposted_views` e `facebook_views`. Várias aparecem como "in development". `viewers` não está disponível na rota Instagram Login.
- Latência de até 48h. Retenção de até 2 anos. Dado indisponível volta como conjunto vazio, não como 0.
- **Mudança 2024-2025:** `impressions` foi descontinuada para mídia criada após 02/07/2024 [V]. `plays` e `ig_reels_aggregated_all_plays_count` foram descontinuadas em 21/04/2025 e substituídas por `views` [S: [changelog Meta](https://developers.facebook.com/docs/instagram-platform/changelog) via resultados de busca, e [Agorapulse](https://support.agorapulse.com/en/articles/10749883-instagram-metrics-deprecation-apr-2025)].

### 4.3 Facebook Reels Publishing API [V]
Fonte: https://developers.facebook.com/docs/video-api/guides/reels-publishing
- Só para **Páginas**, com audiência apenas pública. Permissões: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`. O fluxo tem três fases: `start` → upload em `rupload.facebook.com` → `finish`, com `video_state` = DRAFT, SCHEDULED ou PUBLISHED.
- Limite de **30 posts via API por Página em 24h móveis**.
- Especificações: **3 a 90 s**, 9:16, 1080×1920 recomendado (mínimo 540×960), 24 a 60 fps, H.264/H.265, AAC 48 kHz e 128 kbps ou mais.
- A API devolve **resultado de checagem de copyright** do upload, útil como pré-validação.

---

## 5. Upload-Post (serviço já usado pelo usuário)

### 5.1 Plataformas e endpoints [V]
Fonte: https://docs.upload-post.com/ (índice em https://docs.upload-post.com/llms.txt)
- Plataformas: TikTok, Instagram, YouTube, Facebook, LinkedIn, X, Threads, Pinterest, Bluesky, Discord, Telegram, Google Business e outras. Reddit está **desativado** (HTTP 503 `reddit_unavailable`).
- Publicação: `POST /api/upload` (multipart, várias plataformas numa chamada), com `scheduled_date` para agendar e `add_to_queue=true` para fila automática: https://docs.upload-post.com/api/schedule-posts , https://docs.upload-post.com/api/queue-system
- Status: `GET /api/uploadposts/status?request_id=...|job_id=...`. Com `async_upload=true` a resposta é imediata. Aceita `X-Request-Id` próprio, que funciona como idempotência e rastreio. Os resultados por plataforma trazem `post_url`, `platform_post_id`, `error_code`, `fallback_to_inbox` (TikTok caiu em rascunho), `retries` e status como `retryable`. Webhooks são uma alternativa: https://docs.upload-post.com/api/upload-status
- Histórico: `GET /api/uploadposts/history` (paginado): https://docs.upload-post.com/api/upload-history
- **Analytics** (https://docs.upload-post.com/api/get-analytics):
  - `GET /api/analytics/{profile}`: perfil (followers, reach, views, impressions, likes, comments, shares, saves e timeseries). Para YouTube inclui `watch_time_minutes` e `average_view_duration_seconds`, derivados do YouTube Analytics.
  - `GET /api/uploadposts/post-analytics/{request_id}`: posts feitos via API. Há uma variante por `platform_post_id` que cobre também posts orgânicos, limitada a **100 req / 5 min**.
  - `GET /api/uploadposts/post-analytics/cached`: replay paginado. **Não é atualizado em background**; conferir `captured_at`.
  - TikTok inclui reach, curvas de retenção e fontes de impressão. Instagram inclui `reels_skip_rate`, `crossposted_views` etc. Campo ausente significa "não reportado", não zero.
  - Rascunhos do TikTok e posts privados **não têm post ID**.
- O código atual do repositório já usa `/api/upload`, `/api/uploadposts/status`, `/api/uploadposts/history` e `/api/uploadposts/users` (`app/services/upload_post.py`, `auto/make_short.py`), então esse cliente é reaproveitável [V, código local].

### 5.2 Limites [V]
- Caps diários por conta conectada, em janela móvel de 24h (https://docs.upload-post.com/guides/limit-of-uploads): **Instagram 50, TikTok 15, YouTube 30, Facebook 25 por Página**, Threads 50, Pinterest 20, X de 10 a 30 conforme o plano. Só contam publicações bem-sucedidas. Para posts agendados, o cap é checado na hora da execução. Ao estourar, a API devolve HTTP 429 ("Used 50/50").
- Rate limit da API (https://docs.upload-post.com/guides/rate-limits): Free e Basic 60/min e 300/10 min; Professional 100/min; Advanced 200/min; Business 500/min. Cada perfil soma +2/min, com teto de 1.000/min. Headers `X-RateLimit-*` e `Retry-After`. Consultar status a cada 10 s ou mais; o cache de status não terminal é de 8 s.

### 5.3 Preços em 2026 [V: https://www.upload-post.com/pricing]
| Plano | Mensal | Anual (equiv./mês) | Perfis | Uploads | TikTok |
|---|---|---|---|---|---|
| Free | US$0 | não se aplica | 2 | 10/mês | não |
| Basic | US$24 | US$16 | 5 | ilimitado | sim |
| Professional | US$50 | US$33 | 25 | ilimitado | sim (white-label) |
| Advanced | US$147 | US$118 | 75 | ilimitado | sim |
| Business | US$438 | US$350 | 225 | ilimitado | sim |

Todos os planos incluem scheduling, analytics, REST API e servidor MCP. A página tem inconsistências de exibição entre preço mensal e anual. Plano atual do usuário: não verificado.

---

## 6. Fontes de tendências

- **Página Trending do YouTube:** removida. Foi anunciada em 10/07/2025 e saiu em todas as plataformas em 21/07/2025, substituída por "YouTube Charts" por categoria (música, podcasts, trailers) e pela aba Gaming [S: [TechCrunch](https://techcrunch.com/2025/07/10/youtube-is-getting-rid-of-its-trending-page-and-trending-now-list), [Android Authority](https://www.androidauthority.com/youtube-trending-removed-3576664)]. A mudança correspondente no `mostPopular` da API está confirmada [V] (ver 1.3).
- **Google Trends API (alpha):** anunciada em julho de 2025 ([blog oficial](https://developers.google.com/search/blog/2025/07/trends-api)). Continua **alpha, só por convite**, com formulário de inscrição (https://developers.google.com/search/apis/trends). Oferece 5 anos móveis, granularidade diária, semanal, mensal e anual, recortes por país e sub-região, e valores com escala consistente (não normalizados de 0 a 100). Cotas: não encontrado. Não achamos anúncio de GA em 2026.
- **pytrends:** repositório **arquivado em 17/04/2025**, somente leitura (https://github.com/GeneralMills/pytrends). É um scraper não oficial, frágil e de status de ToS duvidoso, e **não deve ser usado** como dependência [I].
- **Reddit Data API:** o uso gratuito tem limite de 100 QPM, apenas para uso não comercial aprovado. **Uso comercial exige contrato**, sem tabela pública de preços. O autosserviço de credenciais terminou em 11/11/2025 com a "Responsible Builder Policy", e agora o acesso depende de aprovação [S: [CPO Magazine](https://www.cpomagazine.com/digital/reddits-2026-api-changes-what-enterprise-data-and-privacy-teams-need-to-know/), [Data365](https://data365.co/blog/reddit-api-pricing)]. Também há relatos de fim de novos pedidos em 31/10/2026 [S, não confirmado]. A página oficial (support.reddithelp.com / redditinc.com) bloqueou o acesso automatizado (403) e não pôde ser verificada. **Conclusão [I]:** não planejar o Reddit como fonte primária.
- **Outras fontes legais [I]:**
  - Feeds RSS públicos de canais do YouTube (`/feeds/videos.xml?channel_id=...`): não gastam cota, mas não verificamos os termos nesta pesquisa.
  - Google News RSS e RSS de portais.
  - Wikipedia Pageviews API (Wikimedia REST).
  - `search.list` com `publishedAfter` (até 100/dia).
  - Analytics dos próprios canais.
  - Charts oficiais do YouTube (sem API documentada: não encontrado).

---

## 7. Decisões e recomendações derivadas [I]

1. **Descoberta YouTube:** usar uploads playlist + `batchGetStats` como espinha dorsal, `search.list` (100/dia) só para expansão de canais, e `mostPopular` apenas como sinal auxiliar por categoria.
2. **TTL de 30 dias** para snapshots brutos de vídeos de terceiros. Retenção longa só para dados dos nossos canais (OAuth) e features derivadas, com revisão jurídica.
3. **Não baixar vídeos do YouTube.** A ingestão de mídia deve vir só de fontes autorizadas.
4. **Publicação via Upload-Post** (já integrado, com apps TikTok e Meta auditados). Respeitar caps de 15 (TikTok), 30 (YouTube), 50 (Instagram) e 25 (Facebook) por conta a cada 24h, e usar `X-Request-Id` para idempotência.
5. **Analytics em duas velocidades:** sinal rápido com contadores públicos e post-analytics do Upload-Post (horas); sinal de calibração com YouTube Analytics (`engagedViews`, retenção, D+3) e insights do Meta (até 48h).
6. Pedir **extensão de cota** do YouTube só quando o uso real justificar, porque exige auditoria de compliance.
