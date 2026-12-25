# R7 — Provedores de IA gratuitos e locais para a seleção de cortes

Pesquisa feita em 2026-12-25. Todo número abaixo vem de página oficial citada. Onde a página não traz o dado, ou ele vem de terceiros, está marcado **NÃO CONFIRMADO**. Cotas mudam sem aviso: confira o painel de cada provedor antes de configurar orçamentos.

Carga de trabalho considerada: por vídeo (10–60 min), 1 chamada de **seleção** (~10–40k tokens de entrada → JSON com janelas), 1 chamada de **avaliador** (~3–5k tokens) e a geração de **títulos** (curta).

## 1. Tabela comparativa

| Provedor / modelo | Grátis de verdade? | Limites gratuitos (oficiais) | Contexto | JSON estruturado | Uso dos dados | Serve para |
|---|---|---|---|---|---|---|
| Gemini API (free tier): `gemini-3.8-flash`, `3.6-flash`, `3-flash-preview`, `3.5-flash-lite`, `3.1-flash-lite`, `2.5-flash-lite`, Gemma 4 | Sim | Limites dos modelos de texto **não aparecem** na página oficial (só no painel do AI Studio). Medimos ~20 RPD por modelo. A cota é **por projeto** | 1.048.576 de entrada / 65.536 de saída (3.8-flash e 3.5-flash-lite) | Sim (`response_format` com JSON Schema) | **Usados para melhorar produtos, com revisão humana** | Seleção (contexto longo) |
| Groq: `openai/gpt-oss-120b`, `gpt-oss-20b` (produção), `qwen/qwen3.8-27b` (preview) | Sim | 10 RPM, 100 RPD, **8K TPM**, 200K TPD (a página diz que são os limites base do plano *Developer*; os do Free **NÃO CONFIRMADOS**) | 131.072 | `json_schema` estrito nos modelos acima | Não treina; não retém por padrão; ZDR disponível | Avaliador, títulos (seleção não cabe em 8K TPM) |
| Cloudflare Workers AI | Sim | 10.000 neurônios/dia (zera às 00:00 UTC) | Por modelo (NÃO CONFIRMADO para qwen3-30b) | JSON Schema só em alguns modelos (lista curta) | Não treina; não retém | Seleção de reserva, avaliador |
| Cerebras: `qwen-3.8-27b`, `gpt-oss-120b` | **Só trial** (US$ 5 em créditos) | qwen-3.8-27b: 300 RPM, 150K TPM sem cache | 64K no free (qwen) | NÃO CONFIRMADO | NÃO CONFIRMADO | Reserva temporária |
| OpenRouter `:free` (ex.: Gemma 4 26B A4B) | Sim | 20 RPM, **50 RPD** (1000 RPD só com ≥10 créditos comprados) | 262K (Gemma 4) | `response_format` sem forçar o schema | Depende do provedor. O Gemma 4 free é servido pelo **Google AI Studio** | Reserva ocasional |
| NVIDIA build.nvidia.com | Aparentemente | ~40 RPM, só relato de fórum (**NÃO CONFIRMADO**) | — | — | Termos de trial NÃO CONFIRMADOS | Só para avaliar |
| Mistral (La Plateforme) | **Não** para API | O modo Free não dá acesso à API (HTTP 402) | — | — | — | Descartado |
| GitHub Models | **Não** | Encerrado em 30/07/2026 | — | — | — | Descartado |
| Hugging Face Inference Providers | **Não** | Usuário free não tem créditos mensais | — | — | — | Descartado |
| Local (llama.cpp/Ollama, Vulkan ou CPU) | Sim | Só o hardware limita | 4B: KV de ~144 KiB/token (ver §5) | Gramática/JSON schema local | Nada sai da máquina | Títulos, avaliador, seleção lenta com map-reduce |

## 2. Gemini API — free tier

- **Modelos de texto com "Free of charge"** (https://aistudio.google.com/docs/pricing): `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3-flash-preview`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite` e Gemma 4. Em todos eles, "Used to improve our products" = **Yes** no free tier. O `gemini-3.1-pro-preview` não tem free tier. O `gemini-3.5-flash` é **proibido** para nós porque a produção depende dele.
- **Limites** (https://aistudio.google.com/docs/rate-limits): a tabela do free tier **não lista** os modelos Flash/Flash-Lite/Gemma. Para eles a página remete ao painel: "Rate limits depend on a variety of factors (such as your usage tier) and can be viewed in Google AI Studio." Valores por modelo: **NÃO CONFIRMADOS** (nossa medição: ~20 RPD). Regras gerais citadas na página: "Rate limits are applied per project, not per API key"; o RPD zera à meia-noite do horário do Pacífico; os limites "aren't guaranteed".
- **Consequência:** a chave compartilhada usa a **mesma cota de projeto da produção**. Criar outra chave no mesmo projeto não separa nada. O certo é um **projeto próprio para o `cortes`**: é uma aplicação distinta, e não um truque para multiplicar a cota. Os Termos das APIs Google (https://developers.google.com/terms, §2(d)) dizem: "You agree to, and will not attempt to circumvent, such limitations documented with each API." Abrir vários projetos para a mesma aplicação seria contorno, e não faremos isso. Que um único projeto separado é aceitável é interpretação nossa (**NÃO CONFIRMADO** pelo Google).
- **Contexto:** `gemini-3.8-flash` e `gemini-3.5-flash-lite` têm entrada de 1.048.576 e saída de 65.536 tokens, structured outputs "Supported" e thinking suportado. No 3.8-flash, o nível "minimal" dá erro. Fontes: https://aistudio.google.com/docs/models/gemini-3.8-flash e https://aistudio.google.com/docs/models/gemini-3.5-flash-lite. Para os demais modelos: NÃO CONFIRMADO.
- **Saída estruturada** (https://aistudio.google.com/docs/structured-output): `response_format = {type: "text", mime_type: "application/json", schema: …}`.
- **Termo de dados do free tier** (https://aistudio.google.com/docs/terms): "When you use Unpaid Services, including, for example, Google AI Studio and the unpaid quota on Gemini API" o Google usa o conteúdo enviado e as respostas para melhorar produtos. Ainda: "human reviewers may read, annotate, and process your API input and output". E: "**Do not submit sensitive, confidential, or personal information to the Unpaid Services.**" Também exige 18 anos ou mais e restringe a região: no EEE, Suíça e Reino Unido, só serviços pagos.

## 3. Groq

- **Limites** (https://console.groq.com/docs/rate-limits): gpt-oss-120b, gpt-oss-20b e qwen3.8-27b têm 10 RPM, 100 RPD, 8K TPM e 200K TPD. A própria página diz que "the limits shown below are the base limits for the Developer plan". Os limites exatos do plano Free só aparecem em https://console.groq.com/settings/limits (**NÃO CONFIRMADO**). Llama 3.1 8B e 3.3 70B não aparecem na tabela. Blogs citam números de 1.000 a 14.400 RPD, que **não usamos**.
- **Impacto:** com 8K TPM, um prompt de seleção de 20–40k tokens **não cabe** num minuto. Recusa imediata ou espera: NÃO CONFIRMADO. O Groq serve para o **avaliador** (3–5k) e para **títulos**: 200K TPD dão ~40 chamadas de 5k por dia.
- **Modelos** (https://console.groq.com/docs/models): os de produção são `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-120b` e `openai/gpt-oss-20b`, todos com contexto de 131.072. `qwen/qwen3.8-27b` é preview, "for evaluation only, not for production". Use `gpt-oss-120b` como principal.
- **JSON** (https://console.groq.com/docs/structured-outputs): `json_schema` com `strict: true` em gpt-oss-20b/120b, qwen3.8-27b e muse-spark-open. Os demais modelos só têm JSON Object Mode. O modo estrito exige todas as propriedades em `required` e `additionalProperties: false`, e não aceita streaming.
- **Português:** nenhuma página oficial do Groq avalia pt-BR. Qualidade **NÃO CONFIRMADA**: testar com o nosso conjunto de exemplos.
- **Dados** (https://console.groq.com/docs/your-data): "By default, Groq does not retain customer data for inference requests". Pode guardar até 30 dias para confiabilidade ou abuso. Qualquer cliente pode ligar o ZDR. Os dados ficam no GCP, nos EUA.
- **Contrato** (https://console.groq.com/docs/legal/services-agreement): §4.2 diz que "Groq is not permitted to use Inputs or Outputs for training…". Não há cláusula proibindo uso comercial no free. §6.3(d)(iii) proíbe uso "in a manner intended to avoid incurring Fees", e por isso não usaremos várias contas.

## 4. OpenRouter e outros

**OpenRouter**
- Limites (https://openrouter.ai/docs/api-reference/limits): os modelos `:free` têm 20 RPM e 50 RPD. Com ≥10 créditos comprados, sobe para 1000 RPD, mas isso é pagamento e fica fora.
- O FAQ (https://openrouter.ai/docs/faq) avisa que esses modelos "are usually not suitable for production use".
- Os modelos free de texto hoje incluem Gemma 4 26B A4B e 31B (262K), Nemotron 3.x, GLM 5.3 e outros (https://openrouter.ai/models?q=free). Não há Qwen, Llama, GPT-OSS nem Mistral free nessa lista.
- O Gemma 4 26B A4B free tem **um só provedor, o Google AI Studio**, e aceita JSON "without JSON-schema enforcement" (https://openrouter.ai/google/gemma-4-26b-a4b-it:free/providers). Logo, os termos de dados do free do Google provavelmente valem aqui também (NÃO CONFIRMADO).
- Privacidade (https://openrouter.ai/docs/features/privacy-and-logging): "There are separate settings for paid and free models". O OpenRouter não grava prompts por padrão.

**Cloudflare Workers AI**
- Preço (https://developers.cloudflare.com/workers-ai/platform/pricing/): 10.000 neurônios/dia no plano Free, e as operações falham ao estourar.
- Custo em neurônios por milhão de tokens (entrada/saída): `qwen3-30b-a3b-fp8` 4.625/30.475; `gemma-4-26b-a4b-it` 9.091/27.273; `gpt-oss-20b` 18.182/27.273; `gpt-oss-120b` 31.818/68.182; `llama-3.1-8b-instruct` 25.608/75.147.
- Nossa conta para uma seleção de 25k de entrada e 2k de saída: qwen3-30b ≈ 177 neurônios (~56 chamadas/dia); gemma-4-26b ≈ 282 (~35/dia); gpt-oss-20b ≈ 510 (~19/dia).
- JSON Schema (https://developers.cloudflare.com/workers-ai/features/json-mode/) só vale em llama-3.x-8b, llama-3.3-70b-fp8-fast, deepseek-r1-distill-qwen-32b e mais alguns. Nos outros, o JSON vem só pelo prompt e precisa ser validado. O contexto do qwen3-30b é NÃO CONFIRMADO (a página do modelo deu 404).
- Dados (https://developers.cloudflare.com/workers-ai/platform/data-usage/): "Cloudflare does not use Customer Content processed by Workers AI to train AI models".

**Cerebras**
- Limites (https://inference-docs.cerebras.ai/support/rate-limits): é um "Free Trial" com US$ 5 de créditos. O qwen-3.8-27b tem 300 RPM e 150K TPM sem cache. O gpt-oss-120b tem 5 RPM e 1M TPD.
- Contexto no free: 64K (qwen) e 65K (gpt-oss) (https://inference-docs.cerebras.ai/models/overview).
- Os créditos acabam: não é gratuito permanente. Validade, JSON e política de dados: NÃO CONFIRMADOS.

**Descartados**
- NVIDIA build.nvidia.com: o limite de ~40 RPM e o fim dos créditos vêm só de relatos no fórum (https://forums.developer.nvidia.com/t/is-nim-free/369368). Os termos de trial e de uso em produção estão **NÃO CONFIRMADOS**.
- Mistral: o modo Free devolve HTTP 402 na API (https://docs.mistral.ai/deployment/ai-studio/tier).
- GitHub Models: encerrado em 30/07/2026 (https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models).
- HF Inference Providers: usuário free não tem crédito mensal (https://huggingface.co/docs/inference-providers/pricing).

## 5. Rodar localmente (i5-7500, 12,8 GB RAM, GTX 1050 Ti 4 GB, driver 560.94)

**CUDA, Vulkan e CPU**
- Pela documentação do Ollama (https://docs.ollama.com/gpu), placas com compute capability 5.0–6.2 "require driver version 570 or newer". A 1050 Ti tem CC 6.1 e o driver instalado é o **560.94** (conferido com `nvidia-smi`). Portanto o **backend CUDA do Ollama não atende essa GPU sem atualizar o driver**.
- Atualizar o driver de vídeo é diferente de instalar o CUDA Toolkit, mas muda o sistema: **a decisão é do usuário**.
- Vulkan: "Vulkan is enabled by default when the backend is installed" e usa o suporte Vulkan que já vem no driver.
- O zip standalone do Ollama inclui "GPU library dependencies for Nvidia" (https://docs.ollama.com/windows). Ou seja, ele traz os próprios DLLs CUDA/cuBLAS dentro da pasta do programa, sem instalar nada no sistema. Para seguir à risca o pedido "sem cuBLAS/cuDNN", a opção mais limpa é o **llama.cpp Vulkan**.
- O llama.cpp b13712 (https://github.com/ggml-org/llama.cpp/releases) tem `llama-…-bin-win-vulkan-x64.zip` e `…-win-cpu-x64.zip`. Os DLLs CUDA ficam num zip separado (`cudart-…`), que **não** baixaremos.
- O i5-7500 tem AVX2 e não tem AVX-512.

**Disco**
- O Ollama pede "at least 4GB" para os binários, mais os modelos. `OLLAMA_MODELS` move os modelos para outro disco.
- O llama.cpp com um único GGUF ocupa menos espaço (tamanho exato do zip NÃO CONFIRMADO).

**Modelos que cabem** (tamanhos do download no Ollama)

| Modelo | Download | Contexto | Observação |
|---|---|---|---|
| `qwen3:4b` | 2,5 GB | 256K (tag) | Melhor candidato. Config: 36 camadas, 8 cabeças KV, head_dim 128 |
| `llama3.2:3b` | 2,0 GB | 128K | Português "officially supported". Config: 28 camadas, 8 KV, 128 |
| `phi4-mini` (3.8b) | 2,5 GB | 128K | A página não lista os idiomas |
| `gemma3:4b` | 3,4 GB | 128K | Existe variante QAT |
| `qwen3:8b` | 5,2 GB | 40K | Quase toda na CPU: lenta |
| `gemma4:e2b` / `e4b` | 4,6–7,5 / 6,6–9,5 GB | 128K | Pesadas para o disco e a RAM disponíveis |

Fontes: https://ollama.com/library/qwen3, /llama3.2, /phi4-mini, /gemma3, /gemma4. Configs: https://huggingface.co/Qwen/Qwen3-4B/raw/main/config.json e https://huggingface.co/unsloth/Llama-3.2-3B-Instruct/raw/main/config.json.

**Memória do contexto** (cálculo nosso, cache KV em f16 = 2 × camadas × cabeças_KV × head_dim × 2 bytes)
- Qwen3-4B: 147.456 B/token (~144 KiB). São **~2,8 GiB com 20k tokens** e ~5,6 GiB com 40k. Com o KV em `q8_0`, cai mais ou menos pela metade.
- Llama 3.2 3B: ~112 KiB/token, ou ~2,2 GiB com 20k.
- Somando o modelo (~2,5 GB), **20k tokens não cabem nos 4 GB de VRAM**: parte das camadas vai para a CPU e a RAM (que também atende o Whisper/ffmpeg).

**Velocidade:** não achamos benchmark medido da 1050 Ti com modelo de 4B.
- Uma estimativa de terceiros (llmrun.dev, **NÃO CONFIRMADO**) dá ~22 tok/s de geração e ~40 s até o primeiro token num prompt de 4K para um 4B Q4_K_M. Isso sugere algo como 100 tok/s no processamento do prompt, ou seja, **vários minutos para 20k tokens**, e fica pior com contexto longo e com offload parcial.
- Só na CPU: NÃO CONFIRMADO, e certamente mais lento.
- **Ação:** medir com `llama-bench -m qwen3-4b-q4_k_m.gguf -p 512,4096,16384 -n 128 -ngl 99` (Vulkan) e depois com `-ngl 0` (CPU).

**É realista?**
- Para **títulos** e **avaliador** (≤5k tokens): sim.
- Para **seleção com transcrição inteira**: só em lote noturno e com qualidade de 4B (inferior). A viável é **map-reduce**:
  1. Dividir em blocos de ~4k tokens com 15% de sobreposição, sempre em fronteiras de segmento.
  2. Em cada bloco, pedir até 3 candidatos em JSON curto (IDs de segmento e motivo em até 15 palavras).
  3. Na redução, juntar os candidatos (só metadados e as 2 primeiras frases de cada) e pedir o ranking final.
  4. Validar o JSON com schema ou gramática (`--json-schema` no llama.cpp, `format` no Ollama).

## 6. Recomendação

**Cadeia por etapa** (a ordem vale para cada chamada; ao receber 429 ou estourar o orçamento local, desce um nível e respeita o `Retry-After`)

| Etapa | 1º | 2º | 3º | 4º | Último recurso |
|---|---|---|---|---|---|
| Seleção (10–40k) | Gemini free **num projeto separado**, `gemini-3.5-flash-lite` ou `3.1-flash-lite`; `3.8-flash` quando a qualidade importar mais (nunca `3.5-flash`) | Cloudflare `qwen3-30b-a3b-fp8` ou `gemma-4-26b-a4b-it` (orçamento de ~150–280 neurônios por vídeo) | Local qwen3:4b em map-reduce (fila noturna) | Cerebras trial enquanto houver crédito (opcional) | Status "aguardando cota" e nova tentativa depois do reset (meia-noite PT no Gemini, 00:00 UTC na Cloudflare) |
| Avaliador (3–5k, só janelas candidatas) | Groq `gpt-oss-120b` com `json_schema` estrito | Gemini flash-lite | Cloudflare | Local qwen3:4b | Pular a avaliação e marcar para revisão humana |
| Títulos | Local qwen3:4b ou llama3.2:3b (pt oficial) | Groq `gpt-oss-20b` | Gemini flash-lite | — | Título-modelo e revisão no painel |

**Por que essa ordem**
- O Gemini é o único grátis com contexto de 1M e schema garantido.
- A Cloudflare não treina com os dados e tem orçamento diário previsível.
- O Groq não treina, mas o TPM baixo limita o uso a prompts curtos.
- O local é ilimitado, porém lento e de qualidade menor.
- OpenRouter free (50 RPD, e o Gemma é servido pelo próprio Google) e NVIDIA ficam fora da cadeia automática.

**Regras de conformidade**
- Uma conta e uma chave por provedor. **Sem rodízio de chaves e sem várias contas.**
- Contador local de RPD/TPM/neurônios por provedor, configurado **abaixo** do limite publicado.
- Backoff exponencial em 429/503, com pausa do provedor até o reset.
- Registrar provedor, modelo e tokens de cada chamada para auditoria, **sem gravar chaves nos logs**.

**Privacidade**
- As transcrições de conteúdo licenciado de terceiros enviadas ao **Gemini free** podem ser usadas pelo Google e lidas por revisores humanos. Antes de enviar, confira se cada licença permite repassar o conteúdo a processadores terceiros.
- Material não publicado ou confidencial de parceiros deve ir só para **local**, **Groq** (com ZDR ligado) ou **Cloudflare**, que não treinam.
- Campo por fonte: `permite_ia_externa: bool`.

**Economia de tokens**
1. **Formato compacto:** segmentos de ~10–15 s com linhas `S042|754|Texto…` (ID, segundo inicial inteiro, texto), sem JSON e sem timestamps palavra a palavra. O modelo devolve **IDs de segmento** e o código converte em tempos exatos. A saída fica menor e não há timestamps inventados.
2. **Cache por hash:** `sha256(transcrição_normalizada + versão_do_prompt + modelo + parâmetros)`. Reprocessar um vídeo ou mudar só a renderização não gasta cota.
3. **Pré-filtro barato antes do LLM:** turnos de fala, risos, picos de energia, perguntas. Envia só as regiões promissoras ou marca prioridades no texto.
4. **Map-reduce** com blocos de ~4k quando o provedor tiver pouco contexto ou TPM (Groq, local).
5. **Avaliador recebe só as janelas candidatas** (±20–30 s em volta de cada uma), nunca a transcrição inteira.
6. **Prompt de sistema curto e fixo**, com exemplos mínimos. Schema com `maxItems` limita o número de candidatos e motivos curtos limitam a saída. Thinking em "low" no Gemini 3.8-flash, onde "minimal" não é aceito. Cache implícito do Gemini no free tier: NÃO CONFIRMADO.
7. **Títulos em lote:** um pedido para todos os cortes de um vídeo, em vez de um por corte.

**Pendências que dependem do usuário**
- (a) Criar um projeto Google separado para o `cortes`, para não consumir a cota da produção.
- (b) Decidir se atualiza o driver NVIDIA para 570+, o que habilita o CUDA do Ollama, ou se fica no Vulkan/CPU.
- (c) Criar conta gratuita na Cloudflare e no Groq.
- (d) Revisar as licenças quanto ao envio de transcrições a terceiros.
