# R3 — Políticas de plataforma, licenciamento e estratégias de viralização para cortes

- **Data da pesquisa / acesso a todas as fontes:** 2026-12-24 (salvo indicação contrária)
- **Escopo:** YouTube (YPP/Shorts), TikTok, Instagram/Facebook (Meta), programas legítimos de clipping, noções de direito autoral brasileiro, e o que as plataformas dizem oficialmente sobre ranqueamento de vídeos curtos.
- **AVISO:** este documento **não é aconselhamento jurídico**. É um levantamento técnico para orientar o design do software. Contratos de licença e casos concretos devem ser revisados por advogado especializado em propriedade intelectual.

### Legenda de confiabilidade

| Marca | Significado |
|---|---|
| **[V]** | Verificado: lido diretamente na página oficial da plataforma ou no texto legal |
| **[S]** | Fonte secundária (imprensa especializada) relatando declaração oficial; a fonte primária não foi lida por inteiro |
| **[I]** | Inferência nossa a partir das fontes; não é afirmação das plataformas |
| **[F]** | "Folclore" de criadores / blogs de fornecedores; sem confirmação oficial |

---

## Parte A — Políticas

### A1. YouTube

#### A1.1 Política de "conteúdo reutilizado" (reused content) do YPP — [V]

Fonte: *YouTube channel monetization policies* — https://support.google.com/youtube/answer/1311392?hl=en (acesso 2026-12-24).

- Definição: "Reused content refers to channels that repurpose content that's already on YouTube or another online source". Os revisores olham o canal para entender "how you created, participated in, or produced your content".
- **Avaliação é do canal inteiro:** "Our reused content policy applies to your channel as a whole." Uma violação pode remover a monetização de **todo** o canal.
- **Permissão NÃO isenta:** "This policy applies even if you have permission from the original creator."
- **É separada do copyright:** "Reused content is separate from YouTube's Copyright enforcement" … "it's not based on copyright, permission, or fair use."
- "If we cannot tell that the content is yours, it may be subject to our reused content policy."
- Teste central: permitido se os espectadores conseguem perceber "a meaningful difference" entre o original e o seu vídeo.

**Exemplos monetizáveis (citações da página):** "Using clips for a critical review"; "Reaction videos where you comment on the original video"; "Edited footage from other creators where you add a storyline and commentary"; "Content that primarily features the uploading creator in the video"; "Reused content from other online sources where the creator is either visible in the content…"; "Edited footage with audio and visual effects on top of the video's reused content that demonstrates substantive editing".

**Exemplos NÃO monetizáveis:** "Clips of moments from your favorite show edited together with little or no narrative"; "Short videos you compiled from other social media websites"; "Content uploaded many times by other creators"; "Promotion of other people's content (even if you have permission)"; "Content downloaded or copied from another online source without any substantive modifications"; "Content that exclusively features readings of other materials you did not originally create".

**O que significa "significant original commentary or educational value" na prática:** a página não traz uma definição numérica (**não encontrado** limiar quantitativo). Os exemplos indicam: comentário/voz própria, narrativa/storyline adicionada, análise (ex.: explicar jogadas), edição substantiva visível. Em 2026-10-01, o Creator Liaison Rene Ritchie acrescentou que valor próprio **não** é "just VO descriptions of what's happening on screen, minor technical edits, or template-based bulk changes" [S] (ver A1.3).

#### A1.2 "Repetitious" → "Inauthentic content" (15/07/2025) — [V]

Mesma página (1311392): em 15/07/2025 a política "repetitious content" foi renomeada para "inauthentic content", com esclarecimento de que inclui conteúdo **repetitivo ou produzido em massa**. A página afirma que a mudança **não alterou** a política de conteúdo reutilizado. Não permitido: conteúdo de template com pouca variação entre vídeos, "Similar or repetitive content with low educational value, commentary, narratives…", conteúdo de IA a partir de templates genéricos que dá "the impression of mass production". Permitido: intros/outros compartilhados desde que "the bulk of your content is different".
Cobertura secundária: https://www.searchenginejournal.com/youtube-clarifies-monetization-update-targeting-spam-not-reaction-channels/550123/ [S].

**Esta é, na prática, a política sobre conteúdo automatizado/produzido em massa.** Não encontramos política separada do YouTube que proíba automação em si; o critério é o resultado (templates, repetição, baixo valor). [I]

#### A1.3 Mudança de recomendação dos Shorts contra re-uploads (01/10/2026) — [S]

- Anúncio em vídeo do canal Creator Insider (Rene Ritchie): https://www.youtube.com/watch?v=XS2A6aExLaA, relatado por Search Engine Journal em 2026-10-01: https://searchenginejournal.com/youtube-original-shorts-reposted-clips-reach/591774/ e Dexerto (2026-10-05), que cita post da TeamYouTube na Comunidade de Ajuda: https://www.dexerto.com/youtube/youtube-cracks-down-on-clipping-channels-in-shorts-update-prioritizing-original-content-3415700/
- Conteúdo: o sistema de recomendação passa a "prioritize original content and reduce the reach of content re-uploaded from other creators". Canais que "aggregating or re-uploading" verão alcance reduzido; se mudarem para conteúdo original, "the recommendation system will re-evaluate reach". Orientação: "make sure you're adding real value through your own original commentary, unique edits, or storytelling".
- É mudança de **alcance**, não de monetização (monetização continua na política A1.1).
- **Não abordado:** clipes autorizados pelo criador, limiar de originalidade, prazo de recuperação, cortes feitos pelo próprio dono do vídeo longo. A página oficial do post da TeamYouTube **não foi localizada** por nós (só citações secundárias).

#### A1.4 Regras de monetização dos Shorts — [V]

Fonte: https://support.google.com/youtube/answer/12504220?hl=en
- Receita baseada em "eligible 'Engaged views'". Inelegíveis, entre outros: "Non-original Shorts, such as unedited clips from others' movies or TV shows", "reuploading other creators' content from YouTube or other platform", "compilations with no original content added", e "Artificial or fake views … automated click or scroll bots".
- "Shorts over one minute in length that contain claimed content are blocked and not eligible for monetization."
- Criador fica com 45% da sua alocação do Creator Pool; uso de música não altera a alocação.
- A página menciona mudanças com vigência em **01/02/2027** (limiar de 10 milhões de visualizações qualificadas em 90 dias e receita direta de certos anúncios segmentados em Shorts). Detalhes devem ser relidos perto da data. [V, mas sujeito a mudança]
- Página sem data de "última atualização".

#### A1.5 Shorts de até 3 minutos e bloqueio por Content ID — [V]

- Desde **15/10/2024** Shorts (vertical/quadrado) podem ter até 3 min: https://blog.youtube/news-and-events/tall-updates-coming-to-shorts/
- https://support.google.com/youtube/answer/15424877?hl=en : Shorts com mais de 1 minuto e **qualquer** reivindicação ativa (inclusive manual) "will be blocked globally on YouTube" — não reproduzem, não são recomendados, não monetizam (sem penalidade ao canal). Shorts ≤ 60 s não estão sujeitos a esse bloqueio.

#### A1.6 Content ID, reivindicações e strikes — [V]

- https://support.google.com/youtube/answer/2814000?hl=en : strike = remoção por solicitação legal. "Channels that get 3 copyright strikes in 90 days are subject to termination" (conta e canais associados; não pode criar novos). Strikes expiram em 90 dias com a Escola de Direitos Autorais. Canal vinculado com 3 strikes também expõe seu canal. Opções: retratação, contranotificação; em remoções agendadas há janela de 7 dias para apagar e evitar o strike. Contestar reivindicação de Content ID sem base pode levar o titular a pedir remoção → strike.
- **Allowlist de Content ID:** titulares com Content Manager podem isentar canais inteiros de reivindicações: https://support.google.com/youtube/answer/6070344?hl=en . Reivindicações anteriores não são liberadas automaticamente; se houver vários donos do ativo, cada um precisa incluir o canal. **Relevância:** um criador que autoriza cortes e usa Content ID precisa colocar nosso canal na allowlist, senão os cortes serão reivindicados (e Shorts > 60 s ficarão bloqueados). [V + I]

#### A1.7 Creative Commons (CC BY) no YouTube — [V]

https://support.google.com/youtube/answer/2797468?hl=en
- Única licença CC oferecida: CC BY. Filtro "Creative Commons" na busca avançada.
- Exige atribuição (título, autor, URL de origem, licença) no vídeo e/ou descrição.
- "If there's a Content ID claim on your video, you can't add a Creative Commons Attribution license". O YouTube "can't grant you rights to use someone else's content".
- **Limites [I]:** (1) o YouTube não verifica se quem marcou CC BY era de fato titular de tudo (música de fundo, trechos de terceiros) — risco de licença "falsa"; (2) CC BY resolve copyright, **mas não** a política de conteúdo reutilizado (A1.1 diz que não é baseada em permissão); (3) direito de imagem dos participantes (ver A4.3) não é coberto pela licença do uploader; (4) guardar snapshot da página/licença na data do download como prova.

#### A1.8 Divulgação de conteúdo alterado/sintético — [V]

https://support.google.com/youtube/answer/14328491?hl=en
- Obrigatório divulgar conteúdo de IA ou alterado **que pareça realista**: fazer pessoa real parecer dizer/fazer o que não fez, alterar filmagem de evento/local real, cena realista que não ocorreu.
- Isentos ("minor edits", "primarily aesthetic"): filtros, desfoque de fundo, **criação de legendas**, upscaling, reparo de áudio, roteiros/thumbnails.
- Quem não divulga reiteradamente pode ter rótulo aplicado, remoção de conteúdo ou "suspension from the YouTube Partner Program".
- **Implicação [I]:** dublagem por IA com a voz do convidado, troca de falas, ou B-roll gerado por IA realista exigem a flag "AI use"/conteúdo alterado no upload. Legendas, reframe e cortes não exigem.

### A2. TikTok

#### A2.1 Creator Rewards Program — [V parcial]

- Newsroom oficial (18/03/2024): https://newsroom.tiktok.com/introducing-the-new-creator-rewards-program?lang=en — recompensa conteúdo "over a minute long"; critérios: **originalidade** ("quality content unique to the creator, showcasing their point of view or creative thought process"), **duração de reprodução**, **valor de busca**, **engajamento**.
- A página oficial de elegibilidade (support.tiktok.com → tiktok.com/support/faq_detail?id=7581821550694013452) é renderizada em JS e **não pôde ser lida**. Requisitos frequentemente citados por terceiros (10 mil seguidores, 100 mil views/30 dias, 18+, exclusão de Duets/Stitches, conteúdo copiado com mudanças mínimas, ~1.000 views qualificadas) são **[S/F] não confirmados** — ex.: https://www.backstage.com/magazine/article/how-to-join-tiktoks-creator-rewards-program-79061/
- Nota [S]: um operador de campanhas de clipping afirma que clipes de conteúdo alheio "usually earn nothing from TikTok itself" — https://contentrewards.com/blog/tiktok-creator-rewards-vs-clipping (fonte interessada).

#### A2.2 Diretrizes da Comunidade — [V]

https://www.tiktok.com/community-guidelines/en/integrity-authenticity (versão publicada 25/08/2026, vigência 24/09/2026):
- "You should only post content you created or have the right to share."
- "We don't allow content that violates someone else's intellectual property (IP) rights."
- **Inelegível para o For You Feed:** "Content is also ineligible for the FYF if it includes unoriginal or reused material without anything new."

#### A2.3 Política de PI — [V]

https://www.tiktok.com/legal/page/global/copyright-policy/en : política de reincidência ("ban the account of a user who repeatedly commits copyright infringement"); pode banir imediatamente em violações graves; pode recusar novas contas a quem teve contas usadas indevidamente. Reconhece fair use (EUA) e exceções da UE (citação, crítica, resenha, paródia, pastiche) desde que o uso seja justo (não mais que o necessário, com atribuição, sem prejuízo injustificado).

### A3. Instagram / Facebook (Meta)

#### A3.1 Facebook — combate a conteúdo não original (14/07/2025) — [V]

https://creators.facebook.com/blog/combating-unoriginal-content/?locale=en_GB
- "Unoriginal content reuses or repurposes another creator's content repeatedly without crediting them."
- Alvo: "the repeated reposting of content from other creators without permission". Conteúdo que você está "approved to use from other sources" é aceito **se você adicionar seu toque**.
- Penalidades: contas reincidentes "will not only lose access to Facebook monetisation programmes for a period of time" e "will also receive reduced distribution on everything that they share".
- "simply stitching together clips or adding your watermark does not qualify as meaningful enhancement."
- Duplicatas têm distribuição reduzida; Meta testa links nas duplicatas apontando para o original.
- Boas práticas citadas: edição criativa, voiceover/comentário; contar uma história e evitar vídeos muito curtos; evitar marcas d'água de terceiros; legendas relevantes, sem links, até 5 hashtags.

#### A3.2 Facebook — "Rewarding Original Creators" (março/2026) — [V]

https://about.fb.com/news/2026/03/rewarding-original-creators-on-facebook/
- Original = conteúdo filmado ou produzido diretamente pelo dono do Perfil/Página.
- Não original: "Content that is duplicative or involves minor edits to another creator's post"; Reels com material de terceiros que agregam pouco, como "Simply watching along, reacting with facial expressions, stitching multiple clips together"; mudanças de baixo valor (bordas, **legendas**, velocidade).
- Penalidade: despriorização em Feed e Reels; reincidentes "may see their account deemed non-recommendable and demonetized". Há apelação.
- Ferramenta de proteção de conteúdo detecta correspondências de Reels originais em todo o Meta.
- **Não aborda** reposts licenciados/autorizados. [V]
- **Implicação [I]:** para a Meta, "adicionar legenda" sozinho é explicitamente baixo valor. O corte puro com legenda queimada tende a ser classificado como não original, salvo se for publicado pelo próprio dono ou houver transformação real.

#### A3.3 Instagram — agregadores sem recomendação

- 2024 (Reels) e **30/04/2026** (estendido a fotos e carrosséis): contas que principalmente repostam conteúdo que não criaram ou não transformaram de forma significativa deixam de ser recomendadas a não seguidores (Feed, Explorar). Seguidores continuam vendo. Marca d'água ou mudança de velocidade não contam; print com crédito ao autor não torna elegível. Fontes [S]: https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/ ; https://petapixel.com/2026/04/30/new-instagram-policies-target-reposted-content/ . O post oficial do Instagram **não foi lido** (URL não localizada).
- Limiar relatado para Reels em 2024: "10 or more times over the previous 30 days" de conteúdo não original [S, não confirmado na fonte primária].
- Página oficial de ranqueamento (Mosseri, 31/05/2023) [V]: https://about.instagram.com/blog/announcements/instagram-ranking-explained — Instagram torna menos visíveis "low-resolution or watermarked reels", Reels mudos ou com bordas, majoritariamente texto, e "reels that have already been posted on Instagram".

### A4. Clipping legítimo e base legal

#### A4.1 Como funcionam os programas oficiais — [S]

- **Content Rewards** (nasceu no Whop em 2024; hoje empresa própria; Whop processa pagamentos) — FAQ oficial: https://contentrewards.com/faq . Marcas/agências/criadores financiam campanhas (a partir de US$ 1.000) com briefing; clippers publicam nas **próprias contas**, enviam o link (em até 30 min), cada envio é revisado por humano e recebe score de probabilidade de bot; modelos CPM com teto por clipe, por post, retainer ou pool de prêmios; taxa de 10%. Rejeições comuns: plataforma errada, falta de tags/**divulgação**, conteúdo reutilizado, editar/apagar após envio. O FAQ **não trata de licença/direitos** sobre o material.
- **Vyro** (Beast Industries/MrBeast, lançado out/2025): marketplace onde criadores e marcas publicam briefings; clippers postam e submetem URLs; pagamento por views. https://www.tubefilter.com/2025/10/14/mrbeast-vyro-clipping-platform/ [S].
- Mediana relatada de US$ 1,00/1.000 views em campanhas de podcast (10/11/2026), fonte interessada: https://contentrewards.com/blog/podcast-clipping-campaigns [S].
- **Exclusividade pode proibir cortes:** contratos de podcasts com a Netflix (Barstool, The Ringer) limitam quantos clipes podem ir ao YouTube — https://www.tubefilter.com/2026/03/06/netflix-podcasters-clipping-youtube-not-allowed/ [S]. Ou seja, quem autoriza precisa ter o direito de autorizar.
- **Lacuna importante [I]:** nenhuma política de plataforma encontrada reconhece "campanha de clipping" como exceção às regras de originalidade. No YouTube, A1.1 diz explicitamente que permissão não isenta. A autorização resolve **copyright/strikes**, não necessariamente **monetização/alcance**.

#### A4.2 O que uma autorização/licença escrita deve conter — [I, baseado em Lei 9.610/98 e nas políticas acima]

1. **Identificação** do licenciante e comprovação de titularidade (canal, contrato com convidados, ausência de exclusividade conflitante — ex. Netflix/Spotify).
2. **Obras cobertas:** canais/playlists/episódios específicos ou "todo o catálogo", com datas.
3. **Usos autorizados:** reproduzir trechos, editar, reenquadrar, legendar, traduzir/dublar (explicitar IA), acrescentar música licenciada, thumbnails.
4. **Plataformas e contas** (YouTube, TikTok, Instagram, Facebook; IDs das contas).
5. **Monetização:** se nossos canais podem monetizar (anúncios, Creator Pool, Rewards, patrocínio) e divisão de receita, se houver. Art. 4 da Lei 9.610 manda interpretar restritivamente — o que não estiver escrito não está autorizado.
6. **Atribuição:** formato obrigatório do crédito (nome, @, link do original), e se o criador quer o uso do recurso "related video"/link.
7. **Content ID / allowlist:** compromisso do licenciante de incluir nossos canais na allowlist (YouTube) e de não reivindicar; equivalente em Rights Manager (Meta) quando aplicável.
8. **Direito de imagem e voz** dos participantes (art. 20 do Código Civil), ou declaração de que o licenciante obteve autorização deles.
9. **Restrições de conteúdo:** temas proibidos, não descontextualizar, não usar em política/publicidade sem aprovação, aprovação prévia (sim/não).
10. **Prazo, território, revogação:** aviso prévio de revogação, o que acontece com vídeos já publicados (remover em X dias ou podem permanecer), e takedown sob demanda.
11. **Divulgação de publicidade** quando a campanha for paga (no Brasil, observar o Guia de Publicidade por Influenciadores do CONAR — **não pesquisado em detalhe**).
12. **Forma:** escrita, assinada (e-mail com aceite explícito como mínimo; idealmente assinatura eletrônica), armazenada com hash e data.

#### A4.3 Lei 9.610/98 (direitos autorais) — noções básicas — [V texto legal]

Fonte: https://www.planalto.gov.br/ccivil_03/leis/l9610.htm
- **Art. 7º:** obras audiovisuais são protegidas.
- **Art. 4º:** "Interpretam-se restritivamente os negócios jurídicos sobre os direitos autorais."
- **Art. 24, II** (direito moral): o autor tem direito de ter seu nome indicado na utilização; **art. 27**: direitos morais são inalienáveis e irrenunciáveis → crédito sempre.
- **Art. 29:** "Depende de autorização prévia e expressa do autor" a utilização da obra, incluindo reprodução parcial ou integral.
- **Art. 46, III (citação):** citação de passagens de qualquer obra "para fins de estudo, crítica ou polêmica, na medida justificada para o fim a atingir, indicando-se o nome do autor e a origem da obra".
- **Art. 46, VIII:** reprodução de pequenos trechos, desde que a reprodução "não seja o objetivo principal da obra nova" e não prejudique a exploração normal da obra nem cause prejuízo injustificado ao autor.
- **Art. 47:** paráfrases e paródias são livres se não forem verdadeiras reproduções nem desacreditarem a obra.
- **Arts. 49–50:** transmissão total exige contrato escrito; cessão sempre por escrito.
- **Art. 90:** artistas intérpretes têm direitos conexos exclusivos (relevante para música).
- **Arts. 102–104:** apreensão/suspensão, indenização; responsabilidade solidária de quem distribui obra reproduzida com fraude para lucro.
- **Código Civil, art. 20** [V via reprodução do texto]: uso da imagem/"transmissão da palavra" de uma pessoa pode ser proibido, com indenização, "se se destinarem a fins comerciais" — canais monetizados são fins comerciais. Texto oficial: https://planalto.gov.br/ccivil_03/leis/2002/L10406compilada.htm

**Leitura técnica [I] (não jurídica):** um canal de cortes monetizado cujo conteúdo é essencialmente o trecho alheio dificilmente se enquadra no art. 46, III/VIII, porque a reprodução é o objetivo principal. **Não usar art. 46 como base do produto.** A base deve ser licença escrita (ou conteúdo próprio, ou CC BY verificada).

---

## Parte B — Estratégias de viralização (2025–2026)

### B1. O que as plataformas disseram oficialmente

**YouTube Shorts**
- Métrica oficial "Viewed (vs. swiped away)": percentual de vezes que viram o Short versus deslizaram — https://support.google.com/youtube/answer/12220281 [V]. YouTube não publica benchmarks (**não encontrado**); comparar com o histórico do próprio canal.
- Desde 31/03/2025 a visualização pública conta a cada início/replay sem tempo mínimo; a métrica antiga virou "**Engaged views**", que continua base de YPP e receita — https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted [S]; a página de monetização confirma "Engaged views" [V].
- Todd Sherman (então líder de produto de Shorts, Creator Insider, ago/2023): sistema encontra uma "seed audience" e expande conforme resposta; apagar e repostar pode parecer spam; hashtags "can be useful" mas sem regra geral; quantidade de posts por si só não aumenta alcance — https://techcrunch.com/2023/08/25/youtube-demystifies-the-shorts-algorithm-views-and-answers-other-creator-questions/ [S].
- 3 minutos (15/10/2024) [V]; YouTube disse que melhoraria recomendações de Shorts longos ao longo dos meses seguintes (blog oficial acima).
- Ferramenta oficial de clipes do Studio transforma trechos de vídeos longos (inclusive podcasts) em Shorts com o original como "related video" — https://searchenginejournal.com/youtube-studio-clips-podcast-episodes-shorts/597408 [S]. Só o dono do vídeo pode usar. **Isto é relevante para o modelo "canal oficial operado para o criador".** [I]

**TikTok** — "How TikTok recommends videos #ForYou" (18/06/2020) [V]: https://newsroom.tiktok.com/en-us/how-tiktok-recommends-videos-for-you
- Fatores: interações (curtidas, compartilhamentos, comentários, contas seguidas), informações do vídeo (legendas, sons, hashtags), configurações de dispositivo/conta (peso menor).
- "A strong indicator of interest, such as whether a user finishes watching a longer video from beginning to end" pesa mais.
- "neither follower count nor whether the account has had previous high-performing videos are direct factors."
- Creator Rewards valoriza play duration e valor de busca (A2.1) [V].

**Instagram Reels**
- Página oficial (2023) [V]: previsões mais importantes = probabilidade de **reshare**, assistir até o fim, curtir, visitar a página do áudio. Reduz alcance: baixa resolução, marca d'água, bordas, mudo, majoritariamente texto, já postado no Instagram.
- Mosseri (jan/2025) [S]: três sinais principais = **tempo de exibição, curtidas e envios (sends)**; acompanhar "average watch time, likes per reach and sends per reach"; curtidas pesam mais para seguidores, **envios pesam mais para não seguidores** — https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-for-2025/738034/ (vídeo: https://www.instagram.com/p/DFFyRp-pINJ/).
- Reels até 3 min desde jan/2025 [S]: https://www.socialmediatoday.com/news/instagram-officially-expands-reels-length-to-3-minutes/737766/
- Originalidade: agregadores sem recomendação (A3.3).

### B2. Ganchos, duração, legendas, frequência — evidência vs. folclore

| Tema | O que é evidência | O que é folclore / não confirmado |
|---|---|---|
| **Gancho** | Plataformas medem deslize/retensão (YouTube "viewed vs swiped" [V]; TikTok peso de assistir até o fim [V]). Criadores em material oficial do TikTok: prender "from the first second", "no rambling" — https://newsroom.tiktok.com/scroll-stopping-tips-from-top-tiktok-creators?lang=en-GB (22/10/2025) [V, mas é conselho de criador]. Guia de anúncios TikTok: 63% dos anúncios com maior CTR mostram a mensagem principal nos 3 primeiros s — https://ads.tiktok.com/business/en/blog/tiktok-short-video-best-practice [V, contexto de anúncios]. | "71% decidem em 3 s", "regra dos 3 s" como lei [F]. |
| **Duração** | Limites: Shorts 3 min [V], Reels 3 min [S], TikTok Rewards exige > 1 min [V]. Shorts > 60 s com qualquer claim = bloqueio global [V]. Meta recomenda evitar vídeos muito curtos e contar história [V]. | "Duração ideal de 30–45 s" etc. [F] — **não encontrado** número oficial. Recomendação [I]: duração conforme o trecho autoexplicativo; manter versão ≤ 60 s no YouTube quando houver qualquer risco de claim; ≥ 61 s quando o alvo for TikTok Rewards. |
| **Legendas** | Legendas são "minor edit" (sem divulgação de IA) no YouTube [V]. Criadora no material do TikTok usa texto "bold, animated" em cortes de podcast [V-conselho]. Meta: adicionar legenda **não** é transformação suficiente [V]. | "80% assistem sem som", "+40% watch time" [F, números de fornecedores]. Estilo genérico dos canais de corte: palavra-a-palavra ou 2–4 palavras por vez, fonte sans-serif grossa com contorno/sombra, destaque de cor na palavra-chave, emojis pontuais, posicionada no terço central evitando a UI inferior/lateral, título fixo no topo com o "tema" do trecho [I, observação geral]. |
| **Frequência** | YouTube (Sherman, 2023): postar mais não amplia alcance por si [S]. | Estudo vidIQ (10 mi canais) mostra correlação entre cadência e crescimento, sem causalidade — https://vidiq.com/blog/post/How-Often-Post-on-Youtube/ [S/F]. "Poste 3x por dia" [F]. Atenção [I]: alta frequência com template idêntico aumenta risco de "inauthentic content" (A1.2). |
| **Marca d'água/repost cross-platform** | Instagram reduz alcance de Reels com marca d'água e já postados [V]; Meta pede evitar marcas d'água de terceiros [V]. | — |

### B3. O que torna um corte "standalone" — [I, síntese]
1. Começa no ponto de tensão (pergunta, afirmação forte, conflito), não na apresentação.
2. Contexto mínimo embutido: título/overlay que diga quem fala e sobre o quê nos primeiros segundos.
3. Arco completo: setup → desenvolvimento → payoff/punchline dentro do clipe; não termina no meio de raciocínio.
4. Não depende de referência visual/verbal anterior ("como eu disse antes…") sem explicação.
5. Final que fecha (ou faz loop natural) — favorece "assistir até o fim" (sinal oficial no TikTok/Instagram).
6. Uma ideia por clipe.

Estes critérios são inferências de design, não declarações das plataformas; devem virar features do Viral Score e ser calibrados com dados reais.

---

## Parte C — Implicações para o software (o que DEVE ser imposto)

1. **Registro de licença obrigatório (bloqueante):** nenhum vídeo-fonte entra no pipeline de publicação sem `license_record` válido (tipo: próprio / licença escrita / CC BY verificada), com escopo de plataformas, contas, monetização, prazo e status de revogação. Publicação deve checar a licença no momento do envio, não só no ingest.
2. **Evidência de CC BY:** salvar snapshot (HTML/screenshot + hash + data) da página com a licença; marcar risco se o vídeo tiver música/trechos de terceiros.
3. **Revogação:** job que, ao revogar licença, despublica/arquiva em prazo contratual e bloqueia novos cortes.
4. **Allowlist de Content ID:** checklist por licenciante (YouTube) — sem confirmação, limitar Shorts a ≤ 60 s ou não publicar no YouTube.
5. **Música:** só faixas com licença comprovada (regra já existente no ambiente: incompetech com crédito). Nunca música de biblioteca não verificada; Shorts > 60 s com qualquer claim são bloqueados globalmente.
6. **Gate de originalidade/transformação:** exigir elementos de valor próprio além de legenda/reframe (ex.: título/gancho contextual, narração ou comentário próprio, capítulos/análise), e um "originality checklist" na fila de aprovação manual. Legenda + crop sozinhos são explicitamente insuficientes na Meta e insuficientes no YouTube se o canal não for do criador.
7. **Anti-template:** variar estrutura, abertura, layout e textos entre vídeos; limitar volume diário por canal; detectar duplicidade (mesmo trecho em múltiplos canais nossos).
8. **Não cross-postar arquivos com marca d'água** de outra plataforma; renderizar master limpo por plataforma.
9. **Atribuição automática** conforme o formato exigido na licença (descrição + overlay), e "related video" quando o canal for do próprio criador.
10. **Flag de IA:** se houver dublagem/voz sintética de pessoa real ou B-roll realista gerado, marcar "conteúdo alterado" no upload.
11. **Monitor de strikes/claims:** pausar automaticamente o canal ao receber qualquer strike; nunca contestar claim automaticamente.
12. **Modelo de negócio preferencial [I]:** (a) operar canais **oficiais** para o criador (conteúdo "primarily features the uploading creator"), ou (b) campanhas de clipping com licença + transformação real. Canal de cortes de terceiros sem transformação = alto risco de desmonetização mesmo com permissão.

## Lacunas ("não encontrado")
- Limiar quantitativo de "transformação suficiente" em qualquer plataforma.
- Texto oficial atual de elegibilidade do TikTok Creator Rewards (página JS ilegível).
- Post oficial do Instagram (30/04/2026) e post da TeamYouTube (01/10/2026) — só cobertura secundária.
- Posição oficial de qualquer plataforma sobre clipes **autorizados** por campanhas de clipping.
- Duração/frequência "ideais" oficiais.
- Guia CONAR de influenciadores e regras de publicidade em campanhas pagas no Brasil (não pesquisado).
