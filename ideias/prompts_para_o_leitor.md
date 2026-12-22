# Ideia: prompts para o leitor resolver problemas práticos

Status: ideia aprovada, nada implementado no livro. Anotada em 22/12/2026.

## O conceito

Sugerir prompts que o leitor copia e usa na IA que preferir para resolver um problema **dele**, parecido com o do capítulo. Não são exercícios nem revisão do conteúdo.

O valor está em o prompt levar o método e os cuidados do livro (começar pela decisão, comparar com uma regra simples, considerar o custo dos erros), que um pedido genérico à IA não traz.

Inspiração: o CertSafari oferece "AI study prompts for your own AI assistant". Lá o objetivo é estudar para uma prova; aqui, é aplicar.

## Parte 1: prompts por etapa, nos capítulos

- Um quadro curto e recolhido na seção correspondente do capítulo, com botão de copiar.
- De 3 a 5 por capítulo, só nas etapas em que ele tem algo próprio a ensinar.
- Campos entre colchetes para o leitor preencher com o seu caso.
- Uma linha sobre o que conferir na resposta da IA.
- Os prompts se encadeiam: o resumo da etapa 1 é colado no início dos seguintes.
- Prompts gerais (entender o problema, colocar em uso) ficam só na "Caixa de prompts", para não repetir. Os capítulos ficam com os específicos da técnica.
- Aviso único, na introdução: não colar dados pessoais ou sigilosos.

### Rascunhos: manutenção preditiva

**1. Entender o problema** (geral, vai para a Caixa de prompts)

> Quero prever [evento, ex.: cancelamento] para decidir [ação]. Me entreviste, uma pergunta por vez, até definirmos: quem usa a previsão, com que antecedência ela precisa chegar, o que conta exatamente como [evento] e qual regra simples já usamos hoje. Termine com um resumo de meia página.

**2. Conferir os dados** (em "Análise descritiva")

> Minha base tem estas colunas: [nome e significado de cada uma]. O evento ocorre em cerca de [x%] dos casos. Aponte quais colunas podem só ser conhecidas depois do evento e, por isso, não deveriam entrar no modelo. Depois, sugira as verificações e os gráficos a fazer antes de modelar, em ordem de prioridade.

**3. Avaliar o modelo** (em "Modelos")

> Estes são os resultados na validação: [tabela de métricas]. O evento ocorre em [x%] dos casos. Compare com um modelo que nunca prevê o evento, diga se a acurácia engana aqui e o que estes números ainda não permitem concluir.

**4. Decidir quando agir** (em "Impacto financeiro e escolha do limiar")

> Um alerta desnecessário custa [R$] e um caso não detectado custa [R$]. Consigo agir em [n] casos por [período]. Me ajude a escolher o limiar na validação e compare com nunca agir e agir sempre.

**5. Colocar em uso** (geral, vai para a Caixa de prompts)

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

### Formas de fazer

1. **Grafo estático com links** (Mermaid, já usado no capítulo de RAG): cada ponta leva à seção com o prompt. Simples e fácil de manter.
2. **Guia interativo** (perguntas com botões, em JavaScript, na versão HTML): mostra uma pergunta por vez e entrega o prompt já preenchido com o caso do leitor. Exige manutenção e uma alternativa para o PDF.
3. **Prompt-guia**: um único prompt que contém as perguntas do grafo, e a própria IA conduz o leitor. Funciona em qualquer formato.

Sugestão: começar por 1 e 3, e avaliar a 2 depois.

## Próximos passos

- [ ] Piloto: os prompts 2, 3 e 4 no capítulo de manutenção preditiva
- [ ] Testar os prompts em mais de uma IA, com um caso diferente do capítulo
- [ ] Escrever os prompts dos demais capítulos
- [ ] Montar o capítulo do grafo, quando houver prompts suficientes para ele apontar
- [ ] Explicar o recurso na introdução
