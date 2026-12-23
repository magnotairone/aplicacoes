# Ideia: prompts para o leitor resolver problemas práticos

Status: ideia aprovada, nada implementado no livro. Anotada em 22/12/2026.

## O conceito

Sugerir prompts que o leitor copia e usa na IA que preferir para resolver um problema **dele**, parecido com o do capítulo. Não são exercícios nem revisão do conteúdo.

O valor está em o prompt levar o método e os cuidados do livro (começar pela decisão, comparar com uma regra simples, considerar o custo dos erros), que um pedido genérico à IA não traz.

Inspiração: o CertSafari oferece "AI study prompts for your own AI assistant". Lá o objetivo é estudar para uma prova; aqui, é aplicar.

## Princípio: a IA assiste, a pessoa decide

- A IA analisa, calcula e mostra opções, mas não escolhe.
- Todo prompt termina pedindo o que a pessoa deve conferir.
- O livro traz uma conferência própria, fora do prompt, porque a IA também pode errar na lista do que conferir. Ela termina com "A decisão é sua".

Frase para a introdução:

> Nos quadros "Leve para o seu problema", a inteligência artificial é uma assistente: ela organiza, calcula e questiona. Quem conhece o negócio, confere as respostas e responde pela decisão é você.

## Parte 1: prompts por etapa, nos capítulos

- Um quadro curto e recolhido na seção correspondente do capítulo, com botão de copiar.
- De 3 a 5 por capítulo, só nas etapas em que ele tem algo próprio a ensinar.
- Campos entre colchetes para o leitor preencher com o seu caso.
- Depois do prompt: "Antes de seguir, confira" (lista curta) e "A decisão é sua".
- Os prompts se encadeiam: o resumo da etapa 1 é colado no início dos seguintes.
- Prompts gerais (entender o problema, colocar em uso) ficam só na "Caixa de prompts", para não repetir. Os capítulos ficam com os específicos da técnica.
- Aviso único, na introdução: não colar dados pessoais ou sigilosos.

### Versão atual dos três quadros: manutenção preditiva

Título dos quadros: "Leve para o seu problema". Ainda não testados em nenhuma IA.

#### Quadro 1: conferir os dados (fim de "Análise descritiva")

```text
Quero prever [evento] com [antecedência]. Cada linha da minha base é [ex.: um
cliente em um mês]. Colunas, com significado e quando são preenchidas: [lista]

Me ajude a revisar a base antes de modelar:
1. Aponte as colunas que podem só ser conhecidas depois do momento da previsão
   e explique a suspeita. Se faltar informação, pergunte.
2. Sugira as verificações mais importantes a fazer nos dados.

Não decida quais colunas usar: apresente os argumentos para eu decidir.
Termine com o que devo confirmar, e com quem, antes de seguir.
```

Antes de seguir, confira:

- [ ] Perguntei a quem registra os dados quando cada coluna suspeita é preenchida.
- [ ] Olhei alguns registros reais, e não só a descrição das colunas.

**A decisão é sua:** quais colunas entram no modelo.

#### Quadro 2: avaliar o modelo (fim de "Modelos")

```text
Treinei modelos para prever [evento]. A validação tem [n] casos, sendo [n] com o
evento. Resultados e corte usado: [tabela]. Hoje, sem modelo, nós [prática atual].

Me ajude a interpretar os resultados:
1. Traduza a precisão e o recall em número de casos, mostrando as contas.
2. Compare com nunca prever o evento e com a prática atual. Se faltar um
   número, peça.
3. Apresente os argumentos a favor e contra usar cada modelo.

Não escolha o modelo por mim. Termine com o que estes resultados não permitem
concluir e com o que devo conferir.
```

Antes de seguir, confira:

- [ ] Refiz pelo menos uma das contas.
- [ ] Os números citados são os que informei.
- [ ] Olhei alguns casos em que o modelo errou.

**A decisão é sua:** se o modelo é bom o bastante para ser usado, e qual.

#### Quadro 3: decidir quando agir (fim de "Impacto financeiro e escolha do limiar")

```text
Meu modelo estima a probabilidade de [evento]. Quando ela é alta, nós [ação].
Agir custa [R$] por caso. Não agir quando o evento acontece custa [R$]. A ação
evita a perda em cerca de [x%] das vezes. Conseguimos agir em [n] casos por
[período].

Me ajude a comparar as opções:
1. Calcule um limiar inicial, mostrando a conta e as suposições.
2. Explique como testar outros limiares na validação.
3. Monte uma tabela com 3 cenários (agir mais, intermediário, agir menos) e o
   que se ganha e se perde em cada um. Não invente resultados: deixe em
   branco o que depender dos meus dados.

Não recomende um cenário. Termine com as suposições que mais mudariam o
resultado e com o que devo conferir.
```

Antes de seguir, confira:

- [ ] Os custos vieram da área responsável, não da IA.
- [ ] O limiar foi escolhido na validação, e o custo final, medido no teste.
- [ ] Pensei em quem é afetado por um alerta errado ou por um caso que escapa.

**A decisão é sua:** o limiar e o risco que a empresa aceita correr.

Observação: o quadro pede o custo de agir também quando o alerta está certo e a chance de a ação funcionar. O capítulo simplifica os dois, então é preciso uma frase explicando por que o limiar pode diferir do da fórmula do texto.

### Rascunhos dos prompts gerais (Caixa de prompts)

Falta reescrevê-los com o princípio acima.

**Entender o problema**

> Quero prever [evento, ex.: cancelamento] para decidir [ação]. Me entreviste, uma pergunta por vez, até definirmos: quem usa a previsão, com que antecedência ela precisa chegar, o que conta exatamente como [evento] e qual regra simples já usamos hoje. Termine com um resumo de meia página.

**Colocar em uso**

> Vou usar este modelo para [decisão], com [resumo do resultado e limitações]. Escreva uma explicação de um parágrafo para a gestão e um plano de acompanhamento: o que medir, com que frequência e quando treinar de novo.

## Parte 2: capítulo final com o grafo de prompts

A "Caixa de prompts" deixa de ser uma lista e vira um capítulo que direciona o leitor: ele responde a poucas perguntas sobre o problema e chega ao prompt certo e ao capítulo que explica a técnica.

São duas escolhas: primeiro o **tipo de problema** (o grafo), depois a **etapa** em que a pessoa está (dados, modelo, decisão ou uso).

```mermaid
flowchart TD
  A{"Você já sabe que decisão<br/>vai tomar com o resultado?"}
  A -- Não --> P1["Prompt: definir o problema"]
  P1 --> B
  A -- Sim --> B{"Uma regra simples ou uma<br/>análise dos dados já resolve?"}
  B -- "Não sei" --> P2["Prompt: preciso de um modelo?"]
  B -- Sim --> P3["Prompt: planejar a análise descritiva"]
  B -- Não --> C{"O que você precisa?"}
  C -- "Prever se algo vai acontecer" --> D["Classificação"]
  C -- "Estimar um valor" --> E["Regressão"]
  C -- "Formar grupos parecidos" --> F["Agrupamento"]
  C -- "Saber o que aparece junto" --> G["Regras de associação"]
  C -- "Responder com base em documentos" --> H["RAG"]
  C -- "Saber o efeito de uma ação" --> I["Prompt: planejar um teste em campo"]
  D & E & F & G & H --> J{"Em que etapa você está?"}
  J --> K["Dados"]
  J --> L["Modelo e avaliação"]
  J --> M["Decisão"]
  J --> N["Uso e acompanhamento"]
```

### Como implementar (proposta, a decidir)

Um conteúdo só, em três formatos:

1. **Capítulo no livro:** o grafo com links e os prompts para copiar. Serve a todos os leitores.
2. **Prompt-guia:** um prompt único que faz as perguntas do grafo. Funciona em qualquer IA de conversa.
3. **Skill para baixar:** uma pasta com o roteiro (`SKILL.md`) e um arquivo por técnica. Roda na conta do leitor, sem custo para o autor.

Um agente próprio no site fica de fora por enquanto: exige servidor, custo por uso e cuidado com os dados dos leitores.

Para não manter três cópias, cada prompt fica em um arquivo, que o livro inclui com `{{< include >}}` e a skill usa como referência.

**Licença (decidido em 23/12/2026):** os prompts e a skill usam a MIT, para que o leitor possa usá-los na empresa. O texto do livro continua em CC BY-NC-SA. Ao publicar, incluir a licença na pasta da skill e avisar, na seção "Licença" da introdução, no rodapé e no `LICENSE.md`, que os prompts são MIT.

## Próximos passos

- [ ] Piloto: os três quadros no capítulo de manutenção preditiva
- [ ] Testar os prompts em mais de uma IA, com um caso diferente do capítulo
- [ ] Escrever os prompts dos demais capítulos
- [x] Decidir a licença dos prompts e da skill: MIT
- [ ] Registrar a licença dos prompts no livro e na skill, ao publicar
- [ ] Montar o capítulo do grafo, quando houver prompts suficientes para ele apontar
- [ ] Montar a skill e testá-la com casos reais
- [ ] Explicar o recurso na introdução
