# R5: Fontes das regras de direitos (o que é oficial e o que é regra do projeto)

- **Data de acesso de todas as fontes:** 2026-12-24 (salvo indicação contrária).
- **Objetivo:** separar o que é **exigência oficial** (lei ou política escrita da plataforma) do que é **regra conservadora do projeto**, com fonte e trecho, para não transformar interpretação em restrição universal. A revisão cobre `cortes/rights.py`, `docs/13-COPYRIGHT-COMPLIANCE.md`, `research/R2` e `research/R3`.
- **AVISO:** este documento **não é aconselhamento jurídico**. É um levantamento técnico para orientar o design do software. Contratos e casos concretos devem passar por advogado de PI.

### Legenda

| Marca | Significado |
|---|---|
| **[O]** | Oficial e verificado: lido nesta data na página oficial da plataforma, na licença ou no texto legal (Planalto) |
| **[O-loc]** | URL oficial localizado, mas o corpo não renderizou para nossa ferramenta; o trecho vem do snippet do buscador e da imprensa |
| **[S]** | Fonte secundária (imprensa, guias de terceiros) |
| **[P]** | Regra do projeto (escolha conservadora nossa, sem exigência oficial direta) |
| **[I]** | Inferência nossa a partir das fontes |

Os trechos são citações curtas e literais. A ferramenta de leitura limita cada citação a cerca de 125 caracteres, por isso alguns trechos estão em fragmentos.

---

## 1. Tabela-resumo

| # | Regra | Oficial? | Fonte (URL) | Trecho | Escopo | Recomendação |
|---|---|---|---|---|---|---|
| 1 | Publicar conteúdo de terceiros exige licença/autorização | **Sim [O]**: lei (BR) e políticas das 3 plataformas | planalto.gov.br/ccivil_03/leis/l9610.htm (art. 29); support.google.com/youtube/answer/2797449; tiktok.com/legal/page/global/copyright-policy/en; transparency.meta.com/policies/community-standards/intellectual-property/ | "Depende de autorização prévia e expressa do autor a utilização da obra" (art. 29); "Giving credit to the copyright owner doesn't automatically give you the rights" (YouTube) | Universal (lei + todas as redes) | **Manter bloqueio rígido** |
| 2 | Short > 1 min (até 3 min) com qualquer reivindicação ativa é bloqueado no mundo todo | **Sim [O]** | support.google.com/youtube/answer/15424877; support.google.com/youtube/answer/12504220 | "Shorts longer than one minute that have an active Content ID claim, regardless of the policy, will be blocked on YouTube." / "There are no penalties to your channel." | Só YouTube, só formato Short (vertical/quadrado, ≤ 3 min, enviado após 15/10/2024) | Fato oficial; ver regra 3 |
| 2b | Short ≤ 60 s com reivindicação: vale a política do reivindicante | **Sim [O]** + [I] | answer/15424877; answer/6013276 | "There are no changes in limitations for Shorts that are less than one minute in length." / Block, Monetize, Track; "Any of these actions can be geography-specific." | YouTube | Informativo |
| 3 | Corte de terceiro > 60 s no YouTube exige allowlist do canal no Content ID do titular | **Mecanismo oficial [O]**; **exigência é do projeto [P]** | support.google.com/youtube/answer/6070344 | "You can exempt channels from Content ID claims by adding channels to your allowlist." Só para parceiros com "YouTube Studio Content Manager" | YouTube | **Política configurável (padrão ligado)**, com exceção quando o titular declara não usar Content ID |
| 4 | Política de conteúdo reutilizado vale mesmo com permissão | **Sim [O]** | support.google.com/youtube/answer/1311392 | "This policy applies even if you have permission from the original creator." | YouTube (YPP, avaliação do canal inteiro) | Manter como base documental |
| 5 | Canal monetizado + fonte de terceiros exige "valor editorial" marcado por humano | **Não [P]**, derivada de #4 e de regras análogas da Meta/TikTok | (derivada de #4, #7, #8) | O padrão oficial é "a meaningful difference between the original video and your video", avaliado no canal | Hoje o código aplica em todas as redes | **Política configurável (padrão ligado)**, com exceção para canal do próprio titular |
| 6a | Estatísticas obtidas sem OAuth do dono: guardar no máximo 30 dias | **Sim [O]** | developers.google.com/youtube/terms/developer-policies (III.E.4.b, III.E.4.d) | "must not store statistics retrieved as Non-Authorized Data for more than 30 days" | YouTube Data API | **Manter** (já existe TTL de 30 dias) |
| 6b | Proibido baixar vídeos do YouTube | **Sim [O]** (contrato: ToS e Developer Policies) | developer-policies III.E.1.a; youtube.com/static?template=terms | "download, import, backup, cache, or store copies of YouTube audiovisual content without YouTube's prior written approval" | YouTube | **Manter**: arquivo vem do titular, nunca via yt-dlp |
| 6c | **(achado novo)** Proibido criar métricas derivadas/"scores" com dados da API sem aderir à emenda de métricas derivadas | **Sim [O]** | developer-policies III.E.4.h; developers.google.com/youtube/terms/developer-policies-guide; developers.google.com/youtube/terms/derived-metrics-policy | "must not … (ii) access or use API Data to create new or derived data or metrics" / inaceitável: "Calculate and assign custom "scores" to channels…" | YouTube Data API (afeta o **Trend Score**) | **Documentar como bloqueio** para uso real da chave; pedir a emenda (caso de uso "Analytics & Reporting") |
| 7 | Meta: conteúdo não original perde distribuição; legenda/borda não bastam | **Sim [O]** | about.fb.com/news/2026/03/rewarding-original-creators-on-facebook/; creators.facebook.com/blog/combating-unoriginal-content/; creators.instagram.com/blog/rewarding-original-creators-on-instagram | "adding borders, inserting captions, and changing the reel's speed" (baixo valor); "apenas adicionar uma borda, marca d'água, legendas ou um crédito nas legendas" (não basta) | Facebook e Instagram | Alerta de originalidade por rede (não bloqueio de direitos) |
| 8 | TikTok: conteúdo não original fora do For You; Rewards exige originalidade; PI | **Sim [O]** (elegibilidade detalhada do Rewards: **não lida**) | tiktok.com/community-guidelines/en/integrity-authenticity; newsroom.tiktok.com/introducing-the-new-creator-rewards-program; tiktok.com/legal/page/global/copyright-policy/en | "Content is also ineligible for the FYF if it includes unoriginal or reused material without anything new." | TikTok | Alerta de originalidade; licença continua bloqueio rígido |
| 9 | Consentimento de imagem/voz das pessoas no corte | **Parcial [O]**: a lei protege, mas não exige consentimento prévio em todos os casos | planalto.gov.br/ccivil_03/leis/2002/l10406compilada.htm (CC art. 20); STJ Súmula 403; Lei 13.709/2018 (LGPD) | "…poderão ser proibidas, a seu requerimento … ou se se destinarem a fins comerciais." | Brasil (outros países têm regras próprias) | **Rígido quando monetizado/comercial**; configurável quando não monetizado |
| 10 | CC BY: atribuição; ND e NC | **Sim [O]** (licença); TASL é **boa prática** da CC | creativecommons.org/licenses/by/4.0/legalcode.en (3(a)(1)); .../by-nd/4.0/...; .../by-nc/4.0/...; wiki.creativecommons.org/Recommended_practices_for_attribution | BY: "indicate if You modified the Licensed Material"; ND: "produce and reproduce, but not Share, Adapted Material"; NC: "not primarily intended for or directed towards commercial advantage or monetary compensation" | Universal (licença) | Manter só CC BY; ND e NC fora (já é assim) |
| 11 | Lei 9.610/98 art. 46 como porto seguro para cortes | **Não há porto seguro [O + I]** | planalto.gov.br/ccivil_03/leis/l9610.htm | III: citação "para fins de estudo, crítica ou polêmica, na medida justificada"; VIII: reprodução que não seja "o objetivo principal da obra nova" | Brasil | Não usar como base do produto (manter) |
| 12 | YouTube reduz alcance de re-uploads em Shorts (out/2026) | **Oficial, localizado [O-loc]**; corpo lido só via snippet e imprensa | support.google.com/youtube/blog/470890423/prioritizing-original-content-on-shorts | "reduce the reach of content re-uploaded from other creators without adding anything of your own" | YouTube Shorts (alcance, não monetização) | Alerta; reforça #5 como política |

---

## 2. Detalhamento por regra

### Regra 1: conteúdo de terceiros exige licença/autorização

**(a) Oficial: sim.**
- **Lei 9.610/98, art. 29** [O]: "Depende de autorização prévia e expressa do autor a utilização da obra, por quaisquer modalidades, tais como:" … "I - a reprodução parcial ou integral;". **Art. 4º** [O]: "Interpretam-se restritivamente os negócios jurídicos sobre os direitos autorais." (o que a licença não diz não está autorizado). **Art. 33** [O]: "Ninguém pode reproduzir obra que não pertença ao domínio público, a pretexto de anotá-la, comentá-la ou melhorá-la", sem permissão do autor. Fonte: https://www.planalto.gov.br/ccivil_03/leis/l9610.htm
- **YouTube** [O], *Frequently asked copyright questions*, https://support.google.com/youtube/answer/2797449?hl=en : "Giving credit to the copyright owner doesn't automatically give you the rights to use their copyrighted content."; avisos como "no infringement intended" "don't mean you have the rights to use the content."; "Not trying to make money from copyrighted content doesn't prevent copyright issues."; é preciso "make sure you have all the necessary rights".
- **TikTok** [O], Community Guidelines (publicadas em 25/08/2026, vigentes desde 24/09/2026), https://www.tiktok.com/community-guidelines/en/integrity-authenticity : "You should only post content you created or have the right to share." Política de copyright (publicada em 27/03/2025, vigente desde 26/04/2025), https://www.tiktok.com/legal/page/global/copyright-policy/en : "you are responsible for the content you post"; política de reincidência ("intellectual property repeat infringer policy").
- **Meta** [O], Community Standards, https://transparency.meta.com/policies/community-standards/intellectual-property/ : "we enforce a policy against posting content that violates someone else's intellectual property rights". Instagram (blog de 30/04/2026) [O]: "você é responsável por obter todas as permissões necessárias antes de usar o trabalho de outra pessoa."

**(b)** Não se aplica, porque a regra é oficial. Exceções legais existem (art. 46 no BR, fair use nos EUA, exceções da UE citadas pelo TikTok), mas são estreitas e avaliadas caso a caso (ver regra 11).
**(c) Escopo:** universal.
**(d) Recomendação:** **manter como bloqueio rígido** (`nenhuma licença ativa` → negado). As verificações que só aplicam os termos da própria licença (rede, canal, monetização, duração máxima, revogação, validade) também ficam rígidas, porque o art. 4º manda interpretar a licença restritivamente.

### Regra 2: Shorts > 60 s com reivindicação são bloqueados no mundo todo

**(a) Oficial: sim** [O]. *Understand three-minute YouTube Shorts*, https://support.google.com/youtube/answer/15424877?hl=en :
- "Any Short that is over one minute in duration with an active copyright claim of any type" … "will be blocked globally on YouTube."
- "Shorts longer than one minute that have an active Content ID claim, regardless of the policy, will be blocked on YouTube."
- "There are no penalties to your channel."
- "There are no changes in limitations for Shorts that are less than one minute in length."
- **Data:** a página não informa a data da regra de bloqueio. Ela vincula a regra ao Short de 3 min: "Videos uploaded after October 15, 2024" (canais comuns) e "after December 8, 2025" (Official Artist Channels).
- Confirmação na página de monetização dos Shorts, https://support.google.com/youtube/answer/12504220?hl=en [O]: "Shorts over one minute in length that contain claimed content are blocked and not eligible for monetization."

**Short ≤ 60 s com reivindicação** [O + I]: a página diz apenas que nada muda. Vale o comportamento normal do Content ID (*Learn about copyright claims*, https://support.google.com/youtube/answer/6013276?hl=en [O]): o titular pode "**Block** a video from being viewed", "**Monetize** the video by running ads on it, sometimes sharing revenue with the uploader" ou "**Track** the video's viewership statistics"; "Any of these actions can be geography-specific."; reivindicação não gera strike ("Copyright strikes happen as a result of a valid copyright removal request"). **Conclusão [I]:** até 60 s, a reivindicação monetiza, rastreia ou bloqueia conforme a política de cada titular e território. Acima de 60 s, qualquer reivindicação ativa bloqueia o Short no mundo todo, **inclusive as de política "track"**.

**(c) Escopo:** só YouTube e só vídeos classificados como Short (vertical ou quadrado, até 3 min). Vídeo horizontal ou com mais de 3 min é vídeo comum e não sofre essa regra.
**(d)** Fato oficial. A regra do projeto que o usa é a 3.

### Regra 3: allowlist de Content ID para cortes de terceiros > 60 s

**(a) O mecanismo é oficial** [O], *Exempt channels from Content ID claims*, https://support.google.com/youtube/answer/6070344?hl=en :
- "You can exempt channels from Content ID claims by adding channels to your allowlist."
- "These features are only available to partners who use YouTube Studio Content Manager."
- Reivindicações antigas: "any existing claims made before adding them to your allowlist won't be automatically released."
- Vários donos: "If more than one partner owns an asset, each partner must add a channel to their allowlist to prevent claims against this asset."

**(b) A exigência é do projeto [P].** Nenhuma política obriga a allowlist. O fato oficial é "Short > 60 s com reivindicação ativa = bloqueado". A allowlist é a forma oficial de evitar reivindicações do **licenciante**. Ela é razoável, mas tem limites:
1. A maioria dos criadores pequenos **não tem Content Manager**. Para eles, a allowlist é impossível e também desnecessária: quem não tem Content ID não gera reivindicação automática.
2. A allowlist do licenciante **não protege** contra reivindicações de **terceiros** cujo material aparece no vídeo (música de fundo, trecho de TV, vinheta). Esse continua sendo o risco principal para Shorts > 60 s.
3. A consequência é o bloqueio do Short, **sem penalidade ao canal** (texto oficial). Isso é risco de produto (corte perdido), não risco jurídico.

**(c) Escopo:** YouTube, formato Short.
**(d) Recomendação:** **política configurável do projeto, ligada por padrão.** Sugestão de lógica:
- `content_id_allowlisted = True` → permite > 60 s.
- Novo campo na licença `licensor_uses_content_id = False` (declarado por escrito) **e** `third_party_material = False` → permite > 60 s com **aviso** ("risco residual de reivindicação por terceiros").
- Caso contrário → mantém o limite de 60 s.
- Exigir a duração quando ela não é conhecida continua correto.
- Pós-publicação (Fase 5): monitorar reivindicações; um Short > 60 s reivindicado deve ser cortado para ≤ 60 s ou removido.
- O limite deve valer só quando o corte é vertical/quadrado e ≤ 180 s.

### Regra 4: conteúdo reutilizado vale mesmo com permissão

**(a) Oficial: sim** [O], *YouTube channel monetization policies*, https://support.google.com/youtube/answer/1311392?hl=en :
- "This policy applies even if you have permission from the original creator."
- "Reused content is separate from YouTube's Copyright enforcement"
- Critério: "we allow reused content if viewers can tell that there's a meaningful difference between the original video and your video."
- Permitidos (exemplos): "Using clips for a critical review"; "Reaction videos where you comment on the original video"; "Content that primarily features the uploading creator in the video".
- Não permitidos (exemplos): "Short videos you compiled from other social media websites"; "Content uploaded many times by other creators"; "Collections of songs from different artists (even if you have their permission)". R3 também registrou "Promotion of other people's content (even if you have permission)".
- Datas na página: 15/07/2025 (renomeação para "inauthentic content", com "There is no change to our reused content policy"), 10/03/2025 e 03/03/2022.

**(c) Escopo:** YouTube, programa de parcerias (YPP). A revisão é **do canal inteiro** (R3 citou "applies to your channel as a whole"). O efeito é sobre **monetização**, não sobre direitos autorais.
**(d)** Base documental correta. Mantida.

### Regra 5: "valor editorial" humano obrigatório para canal monetizado com fonte de terceiros

**(a) Não é exigência oficial literal [P].** Nenhuma plataforma exige uma marcação humana por corte.
**(b) É uma regra conservadora razoável:**
- YouTube: permissão não isenta (regra 4). A recomendação de Shorts reduz o alcance de re-uploads sem acréscimo próprio (regra 12). Os Shorts não monetizam "Non-original Shorts, such as unedited clips from others' movies or TV shows", "reuploading other creators' content…" e "compilations with no original content added" (answer/12504220 [O]).
- Meta e TikTok têm critérios análogos (regras 7 e 8).
- **Onde a regra atual exagera ou erra o alvo:**
  1. **Canal do próprio criador:** a política lista como monetizável "Content that primarily features the uploading creator in the video". Se o canal pertence ao titular (modelo "canal oficial de cortes do criador", recomendado no doc 13), exigir "valor editorial" para cada corte é mais restritivo que a plataforma.
  2. **Granularidade:** a avaliação oficial é do canal, não do corte. Uma marcação por corte é só um indicador aproximado.
  3. **Rede:** o código aplica a regra igualmente a YouTube, TikTok, Instagram e Facebook. A ideia vale nas quatro, mas os critérios e as consequências diferem: no YouTube, monetização e alcance; na Meta, distribuição e monetização; no TikTok, For You e Rewards.
  4. **Canal não monetizado:** a regra só dispara com `monetized=True`, mas a redução de **alcance** (YouTube 10/2026, Meta, Instagram, TikTok For You) atinge canais não monetizados também.

**(c) Escopo:** projeto. Fundamentos por plataforma.
**(d) Recomendação:** **política configurável, ligada por padrão** (`require_editorial_value_when_monetized`), com:
- exceção automática quando o canal de destino pertence ao titular da licença (por exemplo, um campo `Channel.owned_by_licensor` ou `License.licensor_channel_ids`);
- **aviso** (não bloqueio) em canal não monetizado;
- no futuro, um indicador por canal (fração de cortes com contribuição original) em vez de apenas a caixa por corte.

### Regra 6: YouTube API, armazenamento de 30 dias, download e métricas derivadas

Fonte: *YouTube API Services: Developer Policies*, https://developers.google.com/youtube/terms/developer-policies [O]. A página não mostra data de atualização. A seção III.L menciona vigência em 01/06/2026.

**6a. 30 dias: oficial** [O]
- III.E.4.b: "an API Client must not store statistics retrieved as Non-Authorized Data for more than 30 days."
- III.E.4.d: dados não autorizados podem ser guardados temporariamente, "but not longer than 30 calendar days"; depois disso, "must either delete or refresh the stored data".
- Dados autorizados (OAuth do dono): podem ficar mais tempo, mas é preciso "ensure every 30 days that it is still authorized by the user to access that data". Definições (IV): "Non-Authorized Data" = "API Data accessible by an API Client without User Credentials".
- **Recomendação:** manter o TTL de 30 dias que já existe (`METRICS_TTL_DAYS`, `discover purge`). **Ajuste:** o comentário em `models.py` ("métricas via OAuth do dono não têm o limite de 30 dias") deve mencionar que a autorização precisa ser **reconfirmada a cada 30 dias**.

**6b. Download: oficial** [O]
- Developer Policies III.E.1.a: proibido "download, import, backup, cache, or store copies of YouTube audiovisual content without YouTube's prior written approval".
- III.I.7: não "separate, isolate, or modify the audio or video components of any YouTube audiovisual content".
- Termos de Serviço do YouTube (vigência 15/12/2023), https://www.youtube.com/static?template=terms&gl=US&hl=en : proíbe "access, reproduce, download, distribute, transmit, broadcast, display, sell, license, alter, modify or otherwise use any" parte do Serviço ou do Conteúdo, salvo autorização expressa do Serviço ou permissão prévia por escrito do YouTube e, quando aplicável, dos titulares. Também proíbe acesso automatizado ("robots, botnets or scrapers"), com exceções.
- **Ponto importante [I]:** a licença do criador **não basta** para baixar do YouTube. Os Termos exigem autorização do **YouTube**. O arquivo deve vir do titular (upload direto, link de nuvem), ou o próprio titular baixa pelo YouTube Studio, que é uma função oferecida pelo Serviço.
- **Recomendação:** manter. Ingestão só de arquivos locais ou enviados pelo titular; nada de yt-dlp. Escopo: YouTube (contratual, não é lei).

**6c. Métricas derivadas: achado novo, afeta o Trend Score** [O]
- III.E.4.h: "Your API Clients must not (i) replace API Data with similar, independently calculated data" … "or (ii) access or use API Data to create new or derived data or metrics." Métricas próprias exibidas junto com dados da API exigem "a clear and prominent disclosure" de "that such information, data and metrics are not from YouTube and are part of your own product."
- Guia oficial, https://developers.google.com/youtube/terms/developer-policies-guide [O]:
  - Aceitáveis: "Acceptable metrics are those that use only YouTube API data and combine them via simple mathematical calculations". Exemplos: "Average daily views in a month", "Total views in a group of videos/channels", "Graphs visualizing raw metrics, e.g: increase in views, subscribers, likes/dislikes".
  - Inaceitáveis: "Calculate and assign custom "scores" to channels based on independently calculated averages or ratios"; "Gamify channel performance by ranking or tracking views between different channels"; "Estimate the watch time or unique reach of a channel or video."
- Emenda de métricas derivadas, https://developers.google.com/youtube/terms/derived-metrics-policy [O]: permite métricas adicionais "subject to your acceptance of the amendment to the Developer Policies". A adesão é feita no formulário de auditoria, selecionando "Section 5: Use Cases, API Integration, and Feature Implementation" e depois "Analytics & Reporting". Exige "Your API Service must reflect an analytics use case on YouTube". Permite guardar métricas "for up to 36 calendar months" e "Derived metrics (such as sentiment analysis) … for up to 36 calendar months". Exige "must distinguish these metrics from metrics sourced from API Data". Sanção: "Violating these policies may result in API quota reduction or termination of your API access." A seção III.L das Developer Policies diz que vale para "audited developers with analytics use cases".
- **Impacto [I]:** o Trend Score e a comparação de desempenho com o histórico do canal são "custom scores" calculados a partir de dados da API. Sem a emenda, isso contraria III.E.4.h. Gráficos de crescimento bruto (aumento de views) e médias simples estão na lista de aceitáveis. A consequência é contratual (cota reduzida ou acesso encerrado), não legal.
- **Recomendação:** documentar como **bloqueio externo** para operar a chave real em produção, **sem parar o desenvolvimento**:
  1. pedir a auditoria de conformidade com a emenda "Analytics & Reporting" (o mesmo formulário serve para pedir cota extra);
  2. até a aprovação, mostrar no painel só os dados brutos da API e gráficos de crescimento, com o Trend Score claramente marcado como "métrica própria, não é do YouTube";
  3. manter o TTL de 30 dias também para os scores, já que hoje `purge` apaga as notas junto com os snapshots.

### Regra 7: Meta (Facebook e Instagram), conteúdo não original

**(a) Oficial: sim** [O].
- **Facebook, 14/07/2025**, https://creators.facebook.com/blog/combating-unoriginal-content/?locale=en_GB : "Unoriginal content reuses or repurposes another creator's content repeatedly without crediting them"; "You can use content that you're approved to use from other sources"; "simply stitching together clips or adding your watermark does not qualify as meaningful enhancement."; reincidentes podem "lose access to Facebook monetisation programmes for a period of time" e "receive reduced distribution on everything that they share."
- **Facebook, 12–13/03/2026**, https://about.fb.com/news/2026/03/rewarding-original-creators-on-facebook/ : original = "Content filmed or produced directly by a creator or owner of a Profile or Page". Mudanças de baixo valor: "adding borders, inserting captions, and changing the reel's speed", e "Simply watching along, reacting with facial expressions, stitching multiple clips together". Consequências: conteúdo "will likely be deprioritized in Feed and Reels"; reincidentes "may see their account deemed non-recommendable and demonetized". Há apelação. **Não trata** de conteúdo licenciado.
- **Instagram, 30/04/2026**, https://creators.instagram.com/blog/rewarding-original-creators-on-instagram : contas "que postam principalmente conteúdo não original" perdem recomendação para não seguidores (os seguidores continuam vendo). Não basta "apenas adicionar uma borda, marca d'água, legendas ou um crédito nas legendas". Conta como original o "Conteúdo que você editou significativamente". A elegibilidade volta quando grande parte do que foi postado "em um período de 30 dias" é original. A permissão é responsabilidade do criador e é tratada separadamente da política de PI.
- A página da Central de Transparência sobre conteúdo não original **não foi localizada**: o URL tentado retornou 404.

**(c) Escopo:** Facebook e Instagram. O efeito é sobre distribuição e monetização, não sobre direitos.
**(d) Recomendação:** não é bloqueio de direitos. Entra como **alerta de originalidade por rede** na aprovação. A Meta diz **literalmente** que legenda e borda não bastam, então um corte "reenquadrado + legendado" sem contribuição própria deve gerar aviso forte ao publicar na Meta em conta que não seja do titular.

### Regra 8: TikTok

**(a) Oficial: sim, em parte** [O].
- Community Guidelines (25/08/2026, vigência 24/09/2026), https://www.tiktok.com/community-guidelines/en/integrity-authenticity : "Content is also ineligible for the FYF if it includes unoriginal or reused material without anything new." A página não dá exemplos do que conta como "something new". A página *FYF standards* (https://www.tiktok.com/community-guidelines/en/fyf-standards) só remete às seções "FYF Ineligible" e não detalha o tema.
- Creator Rewards (newsroom, 18/03/2024), https://newsroom.tiktok.com/introducing-the-new-creator-rewards-program?lang=en : "reward high-quality, original content that is over a minute long"; "Originality refers to quality content unique to the creator, showcasing their point of view". Requisitos da época: 18+, 10 mil seguidores, 100 mil views nos últimos 30 dias.
- A página oficial atual de elegibilidade do Rewards (https://www.tiktok.com/support/faq_detail?id=7581821550694013452) **não pôde ser lida**, porque é renderizada em JS e retornou só o título. Requisitos como exclusão de conteúdo com "minimal original input or edits" e 1.000 views no For You aparecem só em guias de terceiros [S, não confirmados].
- Copyright (27/03/2025, vigência 26/04/2025), https://www.tiktok.com/legal/page/global/copyright-policy/en : política de reincidência. Reconhece "the fair use doctrine in the United States, permitted acts of fair dealing in the European Union (EU)" como exemplos de exceções.

**(c) Escopo:** TikTok.
**(d) Recomendação:** licença continua bloqueio rígido (regra 1). Originalidade entra como **alerta** (For You e Rewards), não como bloqueio.

### Regra 9: consentimento de imagem e voz (Brasil)

**(a) A lei protege, mas não exige consentimento prévio em todos os casos** [O].
- **Código Civil, art. 20**, https://www.planalto.gov.br/ccivil_03/leis/2002/l10406compilada.htm : "Salvo se autorizadas, ou se necessárias à administração da justiça ou à manutenção da ordem pública," "a divulgação de escritos, a transmissão da palavra, ou a publicação, a exposição ou a utilização da imagem" "de uma pessoa poderão ser proibidas, a seu requerimento e sem prejuízo da indenização que couber," "se lhe atingirem a honra, a boa fama ou a respeitabilidade, ou se se destinarem a fins comerciais." Parágrafo único: no caso de morto ou ausente, podem pedir "o cônjuge, os ascendentes ou os descendentes" (a proteção não acaba com domínio público autoral).
- **Art. 11**: direitos da personalidade são "intransmissíveis e irrenunciáveis". O uploader não pode ceder a imagem de **outra** pessoa.
- **STJ, Súmula 403** (Segunda Seção, 28/10/2009, DJe 24/11/2009): "Independe de prova do prejuízo a indenização pela publicação não autorizada de imagem de pessoa com fins econômicos ou comerciais." Fonte: https://scon.stj.jus.br/SCON/sumstj/toc.jsp?sumula=403.num. O texto foi confirmado pelo snippet da busca e pela imprensa jurídica; a página do STJ não foi aberta diretamente.
- **LGPD (Lei 13.709/2018)**, https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm : a lei não se aplica a tratamento para fins exclusivamente "jornalístico e artísticos" (art. 4º, II, a). Dado sensível inclui "dado genético ou biométrico, quando vinculado a uma pessoa natural" (art. 5º, II). As bases legais incluem consentimento (art. 7º, I) e legítimo interesse (art. 7º, IX). Há dispensa de consentimento para dados "tornados manifestamente públicos" pelo titular (art. 7º, §4º), mas os demais princípios continuam valendo. Dado sensível exige consentimento "de forma específica e destacada" ou outra hipótese do art. 11.

**(b) Leitura [I]:**
- **Uso comercial (canal monetizado, campanha paga):** a autorização das pessoas que aparecem é, na prática, **necessária**. Sem ela, a pessoa pode proibir o uso e pedir indenização sem provar dano (Súmula 403). Isso é próximo de uma exigência legal.
- **Uso não comercial:** só é ilícito se atingir honra, boa fama ou respeitabilidade. O consentimento passa a ser **boa prática**, não exigência universal.
- Figuras públicas e contexto jornalístico têm tratamento mais flexível na jurisprudência, que **não foi verificada aqui**. O projeto não deve contar com essa flexibilidade.
- **LGPD e o motor de edição:** rastreamento facial e diarização processam imagem e voz (dado pessoal). Só viram dado **biométrico sensível** se usados para identificar unicamente a pessoa [I]; não verificamos orientação da ANPD sobre isso. Boa prática: processar localmente, não manter banco de rostos ou vozes entre vídeos e apagar embeddings após a renderização.

**(c) Escopo:** Brasil. Outros países têm regras próprias (right of publicity nos EUA, RGPD na UE) que não foram pesquisadas.
**(d) Recomendação:** `people_consent` continua **bloqueio rígido quando `monetized=True`** ou quando o uso é publicitário. Em canal não monetizado, vira **política configurável (padrão ligado)**. Aceitar como evidência a garantia escrita do licenciante de que obteve as autorizações (já previsto no checklist do doc 13). A exigência continua para `cc_by` e `public_domain`, porque CC BY 4.0, Seção 2(b)(1), diz que direitos de publicidade e privacidade não são licenciados, e o domínio público só trata de direito autoral.

### Regra 10: CC BY, atribuição, ND e NC

**(a) Oficial: sim** (texto da licença) [O].
- **CC BY 4.0, Seção 3(a)(1)**, https://creativecommons.org/licenses/by/4.0/legalcode.en : ao compartilhar, é preciso manter (quando fornecidos pelo licenciante) "identification of the creator(s) of the Licensed Material and any others designated to receive attribution", "a copyright notice", "a notice that refers to this Public License", "a notice that refers to the disclaimer of warranties" e "a URI or hyperlink to the Licensed Material to the extent reasonably practicable". Também é preciso "indicate if You modified the Licensed Material" e indicar a licença. O trecho "quando fornecidos" vem da nossa leitura do texto integral da licença; a ferramenta resumiu essa parte. **3(a)(2):** "in any reasonable manner based on the medium, means, and context". **2(b)(1):** "Moral rights, such as the right of integrity, are not licensed", e direitos de publicidade e privacidade também não.
- **TASL** (Title, Author, Source, License) é **boa prática** recomendada pela CC, não o texto da licença: https://wiki.creativecommons.org/Recommended_practices_for_attribution . "You must specify which CC license was applied". Para vídeo, recomenda crédito no próprio conteúdo e na descrição. Para modificações, recomenda indicar, como no exemplo "Cropped from original".
- **YouTube** (https://support.google.com/youtube/answer/2797468?hl=en) [O]: quem reutiliza precisa "give them credit (attribution)", com título, autor, URL de origem e licença, no vídeo (overlay ou locução) e na descrição. "YouTube can't grant you rights to use someone else's content."
- **Lei 9.610, art. 24, II** [O]: direito do autor de ter o nome "indicado ou anunciado, como sendo o do autor, na utilização de sua obra". **Art. 27:** direitos morais "inalienáveis e irrenunciáveis". **Art. 108:** responsabilidade de quem deixa de indicar o autor. Por isso o crédito é exigência legal no Brasil **para qualquer licença**, não só CC BY.
- **ND (BY-ND 4.0)**, https://creativecommons.org/licenses/by-nd/4.0/legalcode.en : permite "reproduce and Share the Licensed Material, in whole or in part" e "produce and reproduce, but not Share, Adapted Material". Adapted Material é material "translated, altered, arranged, transformed, or otherwise modified". **[I]** Um trecho cru pode ser "in part" (o FAQ da CC diz que um trecho só cria adaptação se a obra maior "can be said to be built upon and derived from the work"). Já reenquadrar, legendar com destaque, remover pausas ou sincronizar música provavelmente é adaptação. Para o nosso pipeline, ND é inviável.
- **NC (BY-NC 4.0)**, https://creativecommons.org/licenses/by-nc/4.0/legalcode.en : "NonCommercial means not primarily intended for or directed towards commercial advantage or monetary compensation". O FAQ não trata de anúncios especificamente (**não encontrado**). **[I]** Um canal monetizado ou campanha paga é, com alta probabilidade, uso comercial.

**(c) Escopo:** universal (licença).
**(d) Recomendação:** manter `cc_by` como único tipo CC aceito (ND e NC já são rejeitados por `VALID_TYPES`). O texto de crédito deve seguir TASL e incluir "editado/recortado do original". Guardar a cópia da página da licença com hash (`evidence_sha256`) é regra **[P]** de prova, barata e útil. Pode ficar como política configurável ligada por padrão, mas não há motivo para desligá-la.

### Regra 11: Lei 9.610/98, art. 46

**(a) Texto oficial** [O], https://www.planalto.gov.br/ccivil_03/leis/l9610.htm :
- Caput: "Não constitui ofensa aos direitos autorais:"
- III: "a citação em livros, jornais, revistas ou qualquer outro meio de comunicação," "para fins de estudo, crítica ou polêmica," na medida justificada para o fim a atingir, "indicando-se o nome do autor e a origem da obra."
- VIII: reprodução de pequenos trechos de obras preexistentes, desde que não seja "o objetivo principal da obra nova" e que não "prejudique a exploração normal da obra reproduzida" nem cause prejuízo injustificado aos interesses do autor.
- Art. 33: comentar ou "melhorar" a obra não autoriza reproduzi-la. "Os comentários ou anotações poderão ser publicados separadamente."

**(b) Leitura [I], com cautela:** o art. 46 **não é porto seguro** para canal de cortes:
- no corte, o trecho alheio **é** o objetivo principal (VIII falha);
- canal monetizado de cortes concorre com a exploração normal da obra, inclusive com o canal de cortes do próprio criador;
- citação (III) exige finalidade de estudo, crítica ou polêmica e extensão justificada, e é avaliada caso a caso.

Pode haver espaço estreito em vídeo de **crítica ou análise própria** que cita trechos curtos com crédito, mas isso é defesa em litígio, não autorização prévia. Há debate sobre se o rol do art. 46 é taxativo ou exemplificativo; esse debate **não foi verificado** nesta pesquisa. O Brasil não tem "fair use" geral.

**(c) Escopo:** Brasil.
**(d) Recomendação:** manter a posição do R3/doc 13: **não usar art. 46 como base de autorização no software.** Não criar tipo de licença "citação".

### Regra 12: mudança do YouTube em Shorts (outubro de 2026)

**(a) Oficial, localizado [O-loc].** Post da TeamYouTube na Comunidade de Ajuda, "Prioritizing original content on Shorts", https://support.google.com/youtube/blog/470890423/prioritizing-original-content-on-shorts?hl=en . A ferramenta só leu o título; o corpo não renderizou. Pelo snippet do buscador, o post é de 01/10/2026 e assinado por "JJ". Trechos:
- "reduce the reach of content re-uploaded from other creators without adding anything of your own"
- "Channels identified as primarily aggregating or re-uploading other creators' videos without significant changes will likely see less distribution within the Shorts feed."
- Orientação: acrescentar comentário próprio, edição única ou narrativa.

Confirmado por imprensa [S]:
- https://searchenginejournal.com/youtube-original-shorts-reposted-clips-reach/591774/
- https://www.dexerto.com/youtube/youtube-cracks-down-on-clipping-channels-in-shorts-update-prioritizing-original-content-3415700/
- https://www.androidheadlines.com/2026/10/youtube-cuts-reach-reuploaded-shorts-originality-push.html

Segundo a imprensa, o Creator Liaison Rene Ritchie disse que valor próprio não é "just VO descriptions of what's happening on screen, minor technical edits, or template-based bulk changes" [S].

**Não abordado (lacunas):** cortes autorizados pelo criador, cortes publicados pelo próprio dono e limiar quantitativo. A imprensa aponta incerteza sobre Shorts feitos com a ferramenta de clipes do YouTube.
**(c) Escopo:** YouTube Shorts. Afeta **alcance**, não monetização nem direitos, e atinge canais monetizados e não monetizados.
**(d) Recomendação:** alerta de originalidade, que reforça a regra 5 como política. Não é bloqueio jurídico.

---

## 3. Quais bloqueios rígidos devem virar políticas configuráveis

Referência: `check_publication` e `_license_problems` em `cortes/rights.py`.

| Verificação atual | Natureza | Proposta |
|---|---|---|
| Sem licença ativa; licença revogada, vencida ou futura | Oficial (lei e plataformas) | **Manter rígido** |
| `allow_reuse`, rede, canal, monetização e `max_clip_seconds` da licença | Termos da própria licença (art. 4º Lei 9.610) | **Manter rígido** |
| Evidência vazia; `own` sem `Source.owned`; rede desconhecida; canal pausado | Integridade e prova [P] | **Manter rígido** (custo zero, evita erro operacional) |
| Licença exige atribuição e o texto está vazio | Oficial (CC BY 3(a); Lei 9.610 art. 24, II e art. 108) | **Manter rígido** |
| CC BY sem `evidence_sha256` | Prova [P] | Política configurável, **ligada por padrão** (recomenda-se não desligar) |
| `people_consent` ausente | Oficial **quando comercial** (CC art. 20 + Súmula 403); boa prática fora disso | **Rígido se monetizado ou publicitário**; **configurável (padrão ligado)** se não monetizado; aceitar garantia escrita do licenciante |
| YouTube > 60 s sem `content_id_allowlisted` | Fato oficial (bloqueio do Short), exigência [P] | **Configurável (padrão ligado)**. Permitir > 60 s com aviso quando o licenciante declara não usar Content ID e não há material de terceiros. Aplicar só a cortes verticais/quadrados ≤ 180 s |
| Canal monetizado + fonte de terceiros sem `editorial_value` | [P] derivada de políticas oficiais de monetização e alcance | **Configurável (padrão ligado)**. Exceção quando o canal pertence ao titular da licença; **aviso** em canal não monetizado; parâmetro por rede |
| (novo) Originalidade por rede: Meta (legenda/borda não bastam), TikTok For You, YouTube Shorts 10/2026 | Oficial, mas sobre alcance e monetização | **Aviso** na tela de aprovação, não bloqueio |
| (novo) Trend Score e métricas derivadas da YouTube Data API | Oficial (Developer Policies III.E.4.h), contratual | **Bloqueio externo documentado** para uso real da chave: pedir a emenda "Analytics & Reporting"; até lá, marcar o score como métrica própria e manter o TTL de 30 dias |

Sugestão de implementação: um objeto `RightsPolicy` em `config.py` com flags como `require_people_consent_unmonetized`, `youtube_60s_without_allowlist`, `require_editorial_value_when_monetized`, `editorial_value_exempt_if_licensor_channel` e `require_cc_evidence_hash`, todas ligadas por padrão. Cada decisão de `check_publication` deve registrar se o motivo é **oficial** ou **política do projeto**, para o painel mostrar a diferença. Desligar uma política deve ficar no log de auditoria.

---

## 4. O que não foi possível verificar

- Corpo do post da TeamYouTube de 01/10/2026: só o título foi lido; o texto vem do snippet do buscador e da imprensa.
- Página atual de elegibilidade do TikTok Creator Rewards (renderizada em JS).
- Página da Central de Transparência da Meta sobre conteúdo não original (URL não localizado; 404).
- Data em que a emenda de métricas derivadas (`derived-metrics-policy`) entrou em vigor (a página não informa; III.L cita 01/06/2026).
- Página do STJ da Súmula 403 aberta diretamente (texto confirmado por snippet e imprensa).
- Jurisprudência sobre figuras públicas e imagem, natureza taxativa do art. 46, orientação da ANPD sobre biometria, e leis de outros países (right of publicity, RGPD).
