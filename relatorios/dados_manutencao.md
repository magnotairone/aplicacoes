# Avaliação da base simulada de manutenção

**Conclusão: a base é plausível e serve ao capítulo.** As quebras são raras, os sensores avisam de forma discreta, nenhuma variável entrega a resposta sozinha e o modelo supera regras simples por uma margem moderada. A base escolhida é mais favorável ao modelo do que a média das simulações, e o capítulo informa isso.

A avaliação compara a base com o que se esperaria de uma fábrica. Não houve comparação com dados reais de injetoras.

Para refazer:

```
python scripts/gera_dados_manutencao.py          # grava as tabelas em data/
python scripts/avalia_dados_manutencao.py 20     # 20 simulações, cerca de 2 min
python scripts/avalia_dados_manutencao.py figuras
```

## O que foi gerado

| Tabela | Conteúdo | Linhas |
|---|---|---|
| `injetoras_maquinas.csv` | cadastro | 200 |
| `injetoras_leituras.csv` | sensores por dia, nov/2022 a dez/2024 | 136.522 |
| `injetoras_ordens.csv` | ordens de serviço, jul/2022 a dez/2024 | 7.313 |
| `injetoras_gabarito.csv` | natureza de cada quebra, usada só no fim do capítulo | 1.112 |
| `injetoras_materia_prima.csv` | proporção de reciclado por lote, usada só no fim do capítulo | 95 |

O capítulo treina, valida e testa os modelos com os dados até junho de 2024 e reserva o segundo semestre para o backtest. As comparações abaixo usam apenas o período até junho de 2024. Os arquivos terminados em `_monitoramento` cobrem de janeiro a junho de 2025, com o modelo em uso, e são gerados por `scripts/gera_producao_manutencao.py` para o capítulo de monitoramento.

Há três mudanças propositais depois do teste: bombas de um novo fornecedor em Potes (out/2024, dentro do backtest), sensor de vibração recalibrado em Tampas (jan/2025) e preventiva de 90 para 120 dias (abr/2025).

Executar o gerador duas vezes produz arquivos idênticos.

## A fábrica parece real?

| Característica | Esperado no plano | Obtido |
|---|---|---|
| Semanas com quebra em 7 dias | cerca de 4% | 3,6% |
| Quebras graduais | cerca de 70% | 70% |
| Quebras por máquina por ano | cerca de 2 (decorre dos 4%) | 1,9 |
| Preventivas por máquina por ano | cerca de 4 (uma a cada 90 dias) | 4,0 |
| Quebras registradas com atraso | cerca de 30% | 29% (até 6 dias) |

**Quebras por máquina.** Em 18 meses, 40 máquinas não quebraram e duas quebraram 14 vezes. Os 20% com mais quebras concentram 54% do total.

![](figuras/manutencao_quebras_por_maquina.png)

**Sinal antes da quebra.** Nas quebras graduais, os sensores começam a mudar cerca de quatro semanas antes. Nas súbitas, nada acontece, como planejado. Na última semana, o desvio médio das graduais (1,6 °C e 3,2 bar) é menor ou próximo da oscilação diária normal (2,6 °C e 2,9 bar).

![](figuras/manutencao_sinais.png)

**Tempo desde a manutenção.** O risco cai depois da manutenção e volta a crescer a partir de 45 dias. O valor mais alto na primeira quinzena vem das máquinas que acabaram de quebrar: 10,4% delas quebram de novo em 7 dias, contra 0,6% das que passaram por preventiva. As que quebram são as mais frágeis, e o conserto não as deixa como novas. É o resultado mais discutível da base, porque em uma fábrica real a reincidência pode ser menor.

![](figuras/manutencao_dias_desde_manutencao.png)

## O problema tem a dificuldade certa?

Repetimos a simulação com 20 sementes e, em cada uma, escolhemos o limiar na validação e medimos o resultado no teste.

| Medida no teste | Base do capítulo | Média de 20 | Mínimo a máximo |
|---|---|---|---|
| Quebras no teste | 83 | 76 | 59 a 101 |
| Maior AUC-ROC de uma variável isolada (treino) | 0,64 | 0,65 | 0,62 a 0,68 |
| AUC-ROC, regressão logística | 0,77 | 0,74 | 0,67 a 0,78 |
| AUC-ROC, Random Forest | 0,77 | 0,72 | 0,62 a 0,77 |
| AUC-ROC, rede neural | 0,76 | 0,74 | 0,67 a 0,78 |
| AUC-ROC, KNN | 0,69 | 0,65 | 0,59 a 0,72 |

Economia em relação a nunca inspecionar:

| Estratégia | Base do capítulo | Média de 20 | Mínimo a máximo |
|---|---|---|---|
| Rede neural | 20% | 15% | 8% a 23% |
| Regressão logística | 22% | 15% | 6% a 24% |
| Random Forest | 21% | 15% | 1% a 25% |
| KNN | 16% | 10% | −5% a 21% |
| Regra de dois limites | 10% | 5% | −6% a 13% |
| Regra do calendário | 0% | −2% | −15% a 1% |

![](figuras/manutencao_sementes.png)

- O modelo ajuda sem fazer milagre, e as três melhores opções empatam em média.
- A regra simples já economiza algo, o que torna a comparação honesta.
- A regra do calendário não compensa, porque o risco no fim do ciclo (5,6%) fica abaixo dos 6,25% que pagariam uma inspeção.
- A base do capítulo está entre as mais favoráveis ao modelo. A semente foi escolhida antes dos modelos e mantida para não selecionar o resultado.

## O que foi ajustado

A primeira versão tinha uma máquina com 18 semanas de quebra, o que não é crível, pois a fábrica a teria trocado. Limitamos a fragilidade das máquinas e reduzimos os efeitos da idade e do reciclado. Esse ajuste foi feito **antes** de treinar qualquer modelo, e os dados usados para treinar, validar e testar não mudaram depois.

Mais tarde, os sensores travados deixaram de fazer parte dos defeitos simulados, para simplificar o capítulo, e as 20 simulações foram refeitas, com diferenças pequenas. Também foi corrigida a preventiva de 120 dias, que não chegava a aparecer nos dados de 2025.

## Limitações

- As médias de temperatura, pressão, ciclo e vibração são estimativas nossas. Vale mostrar a base a alguém que trabalhe com injetoras.
- Os custos (R$ 500, R$ 2.000 e R$ 10.000) são hipotéticos.
- O reciclado triplica a taxa de quebras graduais, mas incluí-lo no modelo quase não altera o custo na validação, provavelmente porque os sensores já captam o desgaste que ele provoca.
- Com cerca de 80 quebras no teste, a diferença entre modelos próximos é incerta.
