# R6 — Métricas derivadas do YouTube (DISC-13) e fontes alternativas de tendências

Pesquisa feita em 2026-12-25 direto nas páginas oficiais (baixadas e lidas no texto original em inglês).
Citações entre aspas são literais. O que não achei em página oficial está marcado como **NÃO CONFIRMADO**.

## 0. Resumo

**Fato novo mais importante:** desde **1º de junho de 2026** existe um caminho formal para obter permissão de
métricas derivadas: a emenda "Additional policies for derived metrics and data storage". Ela é aceita dentro do
**formulário de auditoria e extensão de cota** (Seção 5, caso de uso "Analytics & Reporting"). Sem a emenda, o
bloqueio do DISC-13 continua correto para *scores*, *rankings de canais* e *tópicos inferidos de títulos*. Já
ordenar por números brutos e fazer **contas simples** (ganho de views, média por dia/hora, gráficos de crescimento)
está na lista oficial de métricas **aceitáveis**, mesmo sem a emenda.

| # | Funcionalidade candidata | Classificação sem emenda | Com a emenda aprovada |
|---|---|---|---|
| a | Ordenar/filtrar por views, likes, comentários, data (números brutos) | **PERMITIDO** | Permitido |
| b | "Views ganhas desde a última checagem" e "média de views/hora desde a publicação" | **PERMITIDO COM CONDIÇÕES** | Permitido |
| c | Ranking interno, não exibido, só para decidir a frequência de consulta | **INCERTO** (ok se usar só a métrica do item b) | Permitido |
| d | "Trend Score" composto e exibido | **PROIBIDO SEM EMENDA** | Provável (com rótulo) |
| e | Views/hora do vídeo ÷ mediana do próprio canal ("supera o canal") | **PROIBIDO SEM EMENDA** | Provável (com rótulo) |
| f | Termos frequentes de títulos recentes → "assuntos em alta" | **PROIBIDO SEM EMENDA** | Permitido (categoria 3) |
| g | Score de dados NÃO-YouTube (Trends, Wikipedia) exibido ao lado do vídeo | **PERMITIDO COM CONDIÇÕES** | Igual |
| h | Ranking de canais como parceiros (inscritos, frequência, média de views) | **PROIBIDO SEM EMENDA** como score/ranking; filtrar e ordenar por número bruto é permitido | Permitido (categorias 1 e 6) |

## 1. O que as políticas dizem (texto oficial)

Fontes: Developer Policies — https://developers.google.com/youtube/terms/developer-policies ;
Guia de conformidade — https://developers.google.com/youtube/terms/developer-policies-guide ;
Emenda — https://developers.google.com/youtube/terms/derived-metrics-policy .
Nenhuma das três páginas mostra data de "última atualização" (**NÃO CONFIRMADO** quando foram revisadas).

### 1.1 A proibição (III.E.4.h)
> "Your API Clients must not (i) replace API Data with similar, independently calculated data, or (ii) access or use API Data to create new or derived data or metrics."

> "you are not permitted to use the number of likes returned in the API Data to calculate other metrics, such as the percentage of total likes that were made through your API Client or a score that factors in likes, total views, or any other API Data."

A proibição vale para qualquer *API Client*, que é definido como "a website or software application (including a mobile application) developed by you that accesses or uses the YouTube API Services." Ou seja, uma ferramenta interna **também está sujeita**: o texto não faz exceção para uso só interno.

### 1.2 Lista do guia: o que não fazer vs. métricas aceitáveis
Em "Only offer metrics that are available via YouTube's API services", o guia lista o que **não** fazer, entre outros:
> "Gamify channel performance by ranking or tracking views between different channels, or generally stoking creator rivalries."
> "Calculate and assign custom "scores" to channels based on independently calculated averages or ratios -- for example, average view count, comment count, or overall brand suitability."
> "Infer or estimate the content category/type of a video or channel; you may only use the content type returned by the YouTube API."
> "Merge or combine YouTube API data with any other data."
> "Estimate the watch time or unique reach of a channel or video."

E logo depois define o que é **aceitável**:
> "Acceptable metrics are those that use only YouTube API data and combine them via simple mathematical calculations (combine them via addition, subtraction, averages, multiplication, division). These metrics must not incorporate any other external data sources."

Exemplos oficiais de métricas aceitáveis: "Average daily views in a month", "Average video duration", "Number of subscribers gained or lost", "Average number of new subscribers in a month", "Total views in a group of videos/channels", "Top viewed videos/channels sorted by views, likes/dislikes, subscribers", "Graphs visualizing raw metrics, e.g: increase in views, subscribers, likes/dislikes".

**Como interpreto:** a fronteira oficial não é "qualquer conta é proibida". **Contas simples e descritivas** sobre
dados só do YouTube são aceitas. O que é proibido sem a emenda é atribuir um **score, nota ou ranking** a canais,
**inferir categoria ou assunto**, e **misturar** dados do YouTube com dados de outras fontes. Existe uma tensão
literal com o III.E.4.h e com o III.E.2.a (ver 1.4). O guia é a interpretação oficial do próprio YouTube, então
sigo o guia, mas com risco residual baixo.

### 1.3 Exibir dados de outras fontes junto com dados do YouTube
> III.E.4.h: "To the extent your API Clients display any information, data or metrics not based on API Data alongside API Data, your API Clients must include a clear and prominent disclosure there that such information, data and metrics are not from YouTube and are part of your own product."

> Guia: "If you provide data that is derived from sources other than YouTube's API alongside data that you get from YouTube's API, you must make the difference clear to the user. Example: Providing a "user engagement" metric that includes engagement from YouTube in combination with other platforms."

### 1.4 Agregação (III.E.2)
> "Do not aggregate API Data except that you may only aggregate API Data relating to YouTube channels that are under the same content owner as recognized by YouTube pursuant to content licensing agreement(s) between YouTube and such content owner. Such aggregated API Data must only be viewable by that content owner."
> "Do not aggregate API Data or otherwise use API Data or YouTube API Services to gain insights into YouTube's usage, revenue, or any other aspects of YouTube's business."

A emenda altera explicitamente o E.2.a (ver 2.2).

### 1.5 Armazenamento e atualização (III.E.4.b–f)
- Dados **não autorizados** (os nossos, obtidos com chave de API, sem OAuth):
  > "API Clients may temporarily store limited amounts of Non-Authorized Data for as long as is necessary for the purposes of the API Client but not longer than 30 calendar days. [...] after 30 calendar days, the API Client must either delete or refresh the stored data."
  > "an API Client must not store statistics retrieved as Non-Authorized Data for more than 30 days. For example, an API Client must not store the subscriber count for a YouTube channel for more than 30 days without authorization from the channel owner."
- Dados **autorizados** (canal próprio, via OAuth), incluindo a YouTube Analytics API:
  > "API Clients may store the following types of Authorized Data for as long as is necessary [...]: data retrieved through the YouTube Analytics API service, data provided through the YouTube Reporting API service, or statistics provided through other YouTube API services [...]" — "the Client must still ensure every 30 days that it is still authorized by the user to access that data."
- Exibir histórico:
  > "API Clients may display historical API Data provided that it is presented accurately in context of time."
- **IDs guardados indefinidamente:** o texto atual **não traz exceção para IDs** de vídeo ou canal. **NÃO CONFIRMADO**
  que IDs possam ser guardados por mais de 30 dias. Pela regra geral, deve-se apagar ou atualizar a cada 30 dias.

### 1.6 Scraping
> Developer Policies III.E.6: "You and your API Clients must not, and must not encourage, enable, or require others to, directly or indirectly, scrape YouTube Applications or Google Applications, or obtain scraped YouTube data or content."
> Termos do YouTube (https://www.youtube.com/static?template=terms): "access the Service using any automated means (such as robots, botnets or scrapers) except (a) in the case of public search engines, in accordance with YouTube's robots.txt file; or (b) with YouTube's prior written permission;"

Isso significa que extrair automaticamente as páginas Explorar/Em alta do YouTube é **proibido**. O robots.txt do
YouTube também bloqueia `/feeds/videos.xml` e `/results`. Se o projeto usa o RSS de canal (`feeds/videos.xml`),
convém revisar esse uso.

### 1.7 Cota padrão (relevante para o radar)
> https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits : "Projects that enable the YouTube Data API have a default quota allocation of 100 search.list calls, 100 videos.insert calls, and 10,000 units per day combined for all other endpoints."

## 2. Exceção formal: a emenda de métricas derivadas

### 2.1 Quem pode e como pedir
> Developer Policies III.L: "These policies are only applicable to audited developers with analytics use cases that have explicitly applied for permission to create additional metrics, store statistical data, or both, through the standard quota extension request from (starting June 01, 2026)."
> Página da emenda: "subject to your acceptance of the amendment to the Developer Policies (select "Section 5: Use Cases, API Integration, and Feature Implementation" then "Analytics & Reporting" as your use case to accept these terms)." — "Note: You must distinguish these metrics from metrics sourced from API Data." — "Your API Service must reflect an analytics use case on YouTube."
> Guia: "If you have not applied for this permission and/or your use case has not been approved, don't create derived metrics and/or store data beyond what is permitted in the developer policies."

- **Formulário:** "YouTube API Services - Audit and Quota Extension Form" — https://support.google.com/youtube/contact/yt_api_form
  (linkado em https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits).
- O formulário aceita pessoa física: "If applying as an individual please write “self”."
- Exige: URL de política de privacidade ("Privacy Policy URL *"), captura de tela da home com o link da política
  ("Homepage Screenshot — showing where Privacy Policy link is located with YouTube branding visible. *"), capturas
  de tela do painel ("Dashboard / Feature Screenshots — (if the use case is Internal Company Tool / Analytics & Reporting)").
  Se não houver conta de demonstração: "an end-to-end screencast link must be provided".
- Também avisa: "Your application must comply with our developer policies including demonstrating significant independent value to the YT ecosystem and its users."
- Resultado: "Based on the information provided by you we will make a determination if your use case qualifies for these additional policies for derived metrics and data storage." Taxa de aprovação e prazo: **NÃO CONFIRMADO**.
- **Custo:** nenhuma página consultada menciona taxa. Que seja gratuito: **NÃO CONFIRMADO**, mas não há indício de cobrança.
- **Uma vez só?** Não. A aprovação vale para o caso de uso aprovado. Se ele mudar, é preciso enviar de novo: "If your
  API Client's use case changes [...] you must notify YouTube of the change by resubmitting an API Compliance Audit".
  Também existem auditorias periódicas ("Periodic Audit Form"), e as regras podem mudar: "Google reserves the right to
  update and/or modify its developer policies [...] at any time and without notice to developers."
- **Risco de elegibilidade:** o projeto é uma ferramenta de produção de cortes, e o radar é um recurso interno. Se ele
  se qualifica como "analytics use case on YouTube" é **INCERTO**. O formulário tem a categoria "Internal Company Tool".

### 2.2 O que a emenda libera (texto do formulário)
> "1. Sections III E.2.a and E.4.h are amended to allow you to create derived metrics for limited purposes on the condition that you clearly and prominently label these metrics as generated independently by you and not sourced directly from YouTube’s API."
> "2. Section III E.4.b, E.4.c, and E.4.d are amended by allowing you to store publicly available stats (e.g., views, likes, comment counts) for up to 36 calendar months. [...] Other data (e.g., video titles, creator names, comment text) still must follow the 30-day refresh and deletion policy"

Categorias de exemplo da emenda: "Custom Channel Scores and Ratios", "Financial Performance Projections",
"Content Categorization and Tagging", "Viewer Sentiment Analysis", "Gamification and Leaderboards",
"Brand Suitability & Safety Scoring". Exemplos permitidos com a emenda: "Creating a "Creator Influence Score" based
on a weighted formula of average views, subscriber growth rate, and engagement ratios."; "A website displaying a daily
or weekly "Top YouTuber by View Growth" leaderboard."; "Augmenting API Data with descriptive sub-tags"; e, para
parceiros, "Planning (Creator Insights): You may use API Data metadata to assess channels and videos [...] for the
purpose of influencer marketing, vetting, and matchmaking."

## 3. Classificação justificada (item a item)

- **(a) Ordenar ou filtrar por números brutos → PERMITIDO.** O guia lista como aceitável "Top viewed videos/channels
  sorted by views, likes/dislikes, subscribers". Ordenar por data de publicação não cria métrica nenhuma.
  Condição: guardar as estatísticas por no máximo 30 dias.
- **(b) Ganho desde a última checagem e média de views/hora → PERMITIDO COM CONDIÇÕES.** São contas simples
  (subtração e divisão) sobre dados só do YouTube. Correspondem aos exemplos "Number of subscribers gained or lost",
  "Average daily views in a month" e "Graphs visualizing raw metrics, e.g: increase in views". Condições: nenhum dado
  externo na conta; estatísticas guardadas por no máximo 30 dias (III.E.4.d); exibir no contexto de tempo (III.E.4.f);
  rotular como "calculado por nós". Risco residual: o texto literal do III.E.4.h.
- **(c) Ranking interno para decidir quando consultar → INCERTO.** O III.E.4.h proíbe "access or use API Data to create
  new or derived data or metrics" sem exceção para uso interno. Solução segura: a prioridade de consulta usa **apenas a
  métrica do item (b)**, que é aceitável, ou um número bruto. Assim nenhuma métrica nova é criada. Um ranking ponderado
  interno continua INCERTO.
- **(d) Trend Score composto e exibido → PROIBIDO SEM EMENDA.** O exemplo oficial veda "a score that factors in likes,
  total views, or any other API Data". Com a emenda, é provavelmente permitido se rotulado como nosso, porque segue a
  lógica de "Custom ... Scores" e "Top ... by View Growth". Só que a emenda dá exemplos de scores **de canal**: para
  score **de vídeo**, a aprovação é **NÃO CONFIRMADO**.
- **(e) Vídeo vs. mediana do próprio canal → PROIBIDO SEM EMENDA.** É uma razão que vira nota ("custom scores ... based
  on independently calculated averages or ratios"). Além disso, a linha de base do canal exigiria guardar estatísticas
  por mais de 30 dias ("must not store statistics retrieved as Non-Authorized Data for more than 30 days"). Alternativa
  permitida: **exibir lado a lado** os números do item (b) do vídeo e a média simples de views dos vídeos recentes do
  canal (dentro de 30 dias), **sem** calcular a razão e **sem** promover o vídeo automaticamente por ela.
- **(f) Assuntos em alta a partir de títulos → PROIBIDO SEM EMENDA.** É "new or derived data" e se aproxima de "Infer or
  estimate the content category/type". A emenda libera isso explicitamente ("Content Categorization and Tagging").
  Alternativa permitida: tirar os assuntos de **fontes fora do YouTube** (seção 4) e só depois buscar no YouTube.
- **(g) Score de dados não-YouTube ao lado do vídeo → PERMITIDO COM CONDIÇÕES.** O III.E.4.h permite, desde que haja
  "clear and prominent disclosure [...] not from YouTube and are part of your own product". O score **não pode
  incorporar** views, likes etc. ("Merge or combine YouTube API data with any other data"), e precisa respeitar os
  termos da fonte (Wikimedia é CC0).
- **(h) Ranking de parceiros → PROIBIDO SEM EMENDA** como score ou ranking ponderado (o exemplo vedado cita
  literalmente "average view count"). Permitido: filtrar e ordenar por inscritos ou views brutos (item a) e exibir
  frequência de uploads e "média de views por vídeo nos últimos 30 dias" como números descritivos, com um humano
  decidindo. Com a emenda: categorias 1 ("Creator Influence Score") e 6 ("influencer marketing, vetting, and
  matchmaking"). Atenção à privacidade: o guia veda coletar contatos ("Contact information including email or phone
  number") sem consentimento.

## 4. Fontes alternativas e complementares (Brasil, pt-BR)

| Fonte | Acesso oficial | Custo / limites | Uso comercial e score próprio | Recomendação |
|---|---|---|---|---|
| Google Trends API (alpha) | https://developers.google.com/search/apis/trends — "We're now accepting applications for alpha testers." | Não informado (**NÃO CONFIRMADO**) | Termos não publicados (**NÃO CONFIRMADO**) | Pedir acesso; não contar com ela |
| Google Trends "Trending Now" RSS | `https://trends.google.com/trending/rss?geo=BR` (respondeu em 25/12/2026) | Grátis; sem limite publicado | O robots.txt só bloqueia `/explore?`; não há termos próprios (**NÃO CONFIRMADO**) | Usar, com baixa frequência |
| Google Trends via pytrends ou `/explore` | — | — | robots.txt: "Disallow: /trends/explore?"; Termos do Google vedam "using automated means [...] in violation of [...] robots.txt" | **Não usar** |
| Wikimedia Pageviews / top artigos (pt.wikipedia) | https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/ | Grátis; "Rate limits are dependent on the client's identity"; User-Agent obrigatório | "Data provided by the API is available under the CC0 1.0 license" | **Usar (fonte principal)** |
| Podcast Index API | https://podcastindex.org/developer — `podcasts/trending` aceita `lang` e `cat` | Grátis, com chave | "always be available for free, for any use" | **Usar** |
| Apple Podcasts top BR (RSS/JSON) | https://rss.marketingtools.apple.com/ (ex.: `/api/v2/br/podcasts/top/50/podcasts.json`) | Grátis | Termos de uso do feed **NÃO CONFIRMADO** (só "Copyright © 2026 Apple Inc.") | Usar como sinal, sem republicar |
| RSS de veículos BR (G1, UOL, Folha…) | Feeds publicados por cada veículo | Grátis | Termos de cada veículo **NÃO CONFIRMADO**; usar só título e link | Usar para "assuntos do dia" |
| Google News RSS | — | — | robots.txt de news.google.com: "Disallow: /" (sem Allow para `/rss`) | **Não usar automaticamente** |
| Spotify (charts/API) | https://developer.spotify.com/policy | — | "Do not analyze the Spotify Content [...] creating new or derived listenership metrics"; veda "crawl" ou "scrape" | **Não usar** |
| Reddit Data API | https://redditinc.com/policies/data-api-terms (revisado em 20/07/2026) | — | "If you are interested in using the Data APIs for commercial purposes [...] you will need to enter into a separate agreement with Reddit." | **Não usar** (exige contrato) |
| TikTok Research API | https://developers.tiktok.com/products/research-api/ | — | No Brasil, só "Academic institutions or not-for-profit organizations [...] looking to study online youth safety"; exige "independent of commercial interests" | **Inelegível** |
| TikTok Creative Center | Sem API oficial (**NÃO CONFIRMADO**) | — | Extração automática não verificada (**NÃO CONFIRMADO**) | Só consulta manual |
| X API | https://docs.x.com/x-api/getting-started/pricing — "pay-per-usage pricing" | "$0.005 per resource" (leitura de post) | Pago | **Não usar** (o usuário não quer serviço pago) |

**Fontes para um indicador INDEPENDENTE (sem nenhum dado do YouTube na conta):** Wikimedia Pageviews (CC0), Google
Trends Trending Now RSS (BR), Podcast Index trending (lang=pt), Apple Podcasts top BR e RSS de veículos brasileiros.
O "Índice de Assunto" calculado só com essas fontes é **nosso** e pode ter score, ranking e histórico longo. Precisa
de rótulo "não é dado do YouTube" sempre que aparecer junto de vídeos.

## 5. Arquitetura conforme recomendada

1. **Radar de assuntos e personalidades (fora do YouTube):** buscar periodicamente Wikipedia pt (top artigos e
   pageviews de pessoas e temas), Trends RSS BR, Podcast Index e Apple BR, e RSS de notícias. Calcular aceleração,
   score e histórico **só com esses dados**. Isso detecta "personalidades em ascensão" pelos pageviews de verbetes de
   pessoas e "assuntos em ascensão".
2. **Ponte para o YouTube:** para cada assunto ou pessoa em alta, chamar `search.list` (q=termo, regionCode=BR,
   relevanceLanguage=pt, publishedAfter, order=viewCount/date) e `videos.list`. A **ordenação é do próprio YouTube**,
   e o `chart=mostPopular` também é ranking do YouTube. Atenção ao limite padrão de 100 chamadas `search.list` por dia.
3. **No painel:** números brutos, ordenação por eles (a), "views ganhas desde a última checagem" e "views/hora desde a
   publicação" (b), rotulados como calculados por nós. Estatísticas guardadas por no máximo 30 dias, com
   limpeza/atualização automática que também cobre títulos e IDs.
4. **Canais:** são descobertos como consequência dos vídeos encontrados no passo 2. Exibir inscritos, frequência e
   média recente como números descritivos. **Promover ou rejeitar fica com o humano no painel**, sem score de canal.
5. **Dados próprios:** a YouTube Analytics API dos **nossos** canais (OAuth, Authorized Data, guarda "as long as is
   necessary", reverificando a cada 30 dias) mais o resultado das nossas publicações. Assim aprendemos quais assuntos e
   formatos funcionam, e isso realimenta o peso das fontes do passo 1. Que o III.E.4.h também restrinja métricas sobre
   dados autorizados dos próprios canais é **INCERTO**, então o recomendado é exibir esses números de forma descritiva.
6. **Continua dependendo da emenda:** Trend Score de vídeo, a razão "supera o próprio canal", assuntos extraídos de
   títulos ou descrições do YouTube, promoção automática de canal, detecção de "canal pequeno viralizando", score de
   parceiros e histórico de estatísticas do YouTube por mais de 30 dias (até 36 meses com a emenda).
7. **Ação sugerida ao usuário:** enviar o formulário https://support.google.com/youtube/contact/yt_api_form marcando
   "Analytics & Reporting" e/ou "Internal Company Tool" e aceitando o bloco de métricas derivadas. Pré-requisitos:
   política de privacidade publicada, uma home com link para ela e um screencast do painel. Enquanto não houver
   resposta, manter a flag do DISC-13 desligada só para os itens do passo 6.
