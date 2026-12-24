# 05 — Seleção de cortes e Viral Score

**Estado (2026-12-24, sessão 2):** implementado (`cortes/analysis/`, `cortes/selection/`, `cortes/llm/`; ADR-015
e ADR-017) e rodado com IA real num vídeo licenciado (PROGRESS). O que está abaixo foi o desenho; as diferenças:
unidades com tempo por palavra (`[uN mm:ss]`), fronteiras de assunto por TextTiling, avaliador independente com
veto (< 50 descarta), todos os cortes passam pelo avaliador (sem veredito = não selecionado), ajuste do avaliador
limitado a ±3 unidades e proibido de entrar em trecho de terceiros, licença rechecada antes de enviar qualquer
texto à IA. Viral Score final = 0,6 × (rubrica ponderada + ajuste determinístico) + 0,4 × nota do avaliador.

## Etapas
1. **Segmentação estrutural** (sem LLM): unidades = frases completas (pontuação + pausas da transcrição);
   blocos candidatos = janelas de unidades consecutivas com 15–180 s, começando e terminando em fronteira de frase.
   Garante a regra "nunca começa no meio da frase nem termina abrupto".
2. **Mapa do vídeo inteiro** (LLM, 1 chamada por vídeo, texto compactado): temas e capítulos, para que cada
   candidato tenha contexto (evita distorcer sentido).
3. **Propostas** (LLM): para cada capítulo, trechos com história/revelação/humor/contradição/explicação útil etc.
   Saída validada por esquema pydantic: `start_unit`, `end_unit`, tema, público, justificativa, título, abertura,
   estratégia de edição, `needs_context` (bool + texto do contexto original a acrescentar).
4. **Viral Score 0–100** = soma ponderada de 10 notas 0–10 (força dos primeiros segundos, retenção, clareza sem
   contexto, intensidade emocional, curiosidade, qualidade narrativa, potencial de compartilhamento,
   originalidade, relevância temporal, desfecho). Pesos por canal, versão gravada (`viral-v1`).
5. **2ª avaliação independente:** outro prompt (idealmente outro modelo) recebe só o trecho + contexto, sem a nota
   da 1ª, e responde: faz sentido sozinho? distorce a fala? começa/termina bem? Divergência grande → descarta ou
   manda para revisão humana.
6. **Sinais determinísticos** somados ao LLM: densidade de palavras/s, pausas longas no início, palavras de
   gancho, energia de áudio, troca de falante. Servem também para detectar "nota inflada" do LLM.

## Calibração (Fase 6)
A nota prevista é gravada antes de publicar; depois se compara com `engagedViews`, `averageViewPercentage` e envios.
Ajuste inicial: regressão isotônica/logística por canal da nota → probabilidade de ficar acima da mediana do canal.
Sem volume (< ~50 publicações por canal), só se reportam correlações com intervalo de confiança, sem ajuste.

## Segurança
Transcrição entra no prompt entre delimitadores, com instrução de que é dado não confiável; a saída é JSON validado;
timestamps fora da faixa ou trechos inexistentes são rejeitados.
