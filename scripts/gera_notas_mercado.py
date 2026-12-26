"""Gera a base simulada de notas fiscais do mercado usada no capítulo de regras de associação.

São três tabelas, gravadas em `data/`:

- `mercado_notas.csv`: uma linha por item de nota fiscal (data e hora, cliente,
  produto, quantidade e valores), de setembro a novembro de 2025;
- `mercado_produtos.csv`: o catálogo de produtos (descrição, marca, categoria,
  seção, unidade e preço de tabela);
- `clima_diario.csv`: a chuva diária (em mm) registrada na cidade do mercado.

A loja fica em Belo Horizonte, e por isso o catálogo e as receitas são de Minas
Gerais. O clima também é simulado, e não os dados observados na cidade.

Cada nota nasce de uma "missão de compra" (compra do mês, café da manhã,
churrasco, feijão tropeiro etc.), que define os itens mais prováveis, mais alguns
itens avulsos sorteados pela popularidade. Sobre esse comportamento de base, a
simulação planta cinco padrões que o capítulo procura recuperar:

1. famílias com bebê levam, além de fraldas, mais café e energético;
2. em dias de temporal, parte das compras é de vela, pilha, fósforo e água;
3. em uma semana de outubro, um encarte "leve o achocolatado e ganhe 50% no
   biscoito recheado" junta duas marcas específicas na mesma cesta;
4. quem manda encomenda para parentes de fora leva doce de leite, goiabada,
   cachaça e café, em mais de uma unidade, junto com fita adesiva;
5. quem cria passarinho ou galinha leva canjiquinha com alpiste, como ração.

As marcas são fictícias. Uso, a partir da raiz do projeto:

    python scripts/gera_notas_mercado.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEMENTE = 2025
INICIO, FIM = "2025-09-01", "2025-11-30"
N_CLIENTES = 6_000
PROP_CLIENTES_CPF = 0.60        # clientes que informam o CPF na nota
PROP_FAMILIA_BEBE = 0.06        # clientes com bebê em casa
PROP_CRIACAO = 0.05             # clientes que criam passarinho ou galinha
DIAS_TEMPORAL = 7               # dias de chuva forte no período
PROMO_INICIO, PROMO_FIM = "2025-10-20", "2025-10-26"
PROMO_ADESAO = 0.22             # cestas da semana que levam o combo do encarte
PROB_SACOLA = 0.85
PROB_LINHA_DUPLICADA = 0.15     # item com 2+ unidades registrado em duas linhas
PASTA = Path(__file__).resolve().parents[1] / "data"

# --------------------------------------------------------------------------
# Catálogo: categoria -> (seção, unidade, popularidade avulsa, quantidade
# típica, lista de produtos (descrição, marca, preço)). Para itens vendidos a
# quilo, a quantidade típica é o peso médio; para os demais, é o número médio
# de unidades além da primeira.
# --------------------------------------------------------------------------
CATALOGO = {
    # padaria
    "pao_frances": ("padaria", "kg", 10, 0.45, [
        ("Pão Francês", "Padaria da Casa", 16.90)]),
    "pao_de_forma": ("padaria", "un", 2, 0.1, [
        ("Pão de Forma Tradicional 500g", "Trigal", 8.49),
        ("Pão de Forma Integral 400g", "Trigal", 9.79)]),
    "broa_de_fuba": ("padaria", "un", 1, 0, [
        ("Broa de Fubá 300g", "Padaria da Casa", 11.90),
        ("Broa de Fubá com Erva-Doce 300g", "Padaria da Casa", 12.90)]),
    "pao_de_queijo": ("padaria", "un", 2, 0, [
        ("Pão de Queijo Congelado 400g", "Serra Mineira", 14.90),
        ("Pão de Queijo Congelado 1kg", "Serra Mineira", 29.90),
        ("Pão de Queijo Congelado 1kg", "Leve Bem", 23.90)]),
    # laticínios e frios
    "leite": ("laticinios", "un", 7, 1.5, [
        ("Leite Integral 1L", "Vale Leiteiro", 5.49),
        ("Leite Integral 1L", "Leve Bem", 4.79),
        ("Leite Desnatado 1L", "Vale Leiteiro", 5.69)]),
    "manteiga": ("laticinios", "un", 2, 0, [
        ("Manteiga com Sal 200g", "Serra Mineira", 13.90)]),
    "margarina": ("laticinios", "un", 2, 0, [
        ("Margarina com Sal 500g", "Cremosa", 8.99),
        ("Margarina com Sal 250g", "Cremosa", 5.49)]),
    "requeijao": ("laticinios", "un", 2, 0, [
        ("Requeijão Cremoso 200g", "Serra Mineira", 9.49),
        ("Requeijão Cremoso 200g", "Leve Bem", 7.29)]),
    "queijo_minas": ("laticinios", "kg", 2.5, 0.4, [
        ("Queijo Minas Frescal", "Serra Mineira", 44.90),
        ("Queijo Minas Padrão", "Serra Mineira", 59.90),
        ("Queijo Minas Artesanal Meia Cura", "Fazenda do Alto", 79.90)]),
    "queijo_parmesao": ("laticinios", "un", 0.5, 0, [
        ("Queijo Parmesão Ralado 50g", "Serra Mineira", 7.99)]),
    "iogurte": ("laticinios", "un", 3, 0.5, [
        ("Iogurte Morango 170g", "Vale Leiteiro", 3.49),
        ("Bebida Láctea Morango 900g", "Vale Leiteiro", 8.99)]),
    "doce_de_leite": ("mercearia", "un", 0.6, 0.1, [
        ("Doce de Leite Pastoso 400g", "Vale Leiteiro", 14.90),
        ("Doce de Leite em Barra 500g", "Tacho de Cobre", 19.90)]),
    "ovos": ("laticinios", "un", 3, 0, [
        ("Ovos Brancos 12 un", "Granja Boa Vista", 11.90),
        ("Ovos Vermelhos 20 un", "Granja Boa Vista", 21.90)]),
    # mercearia
    "arroz": ("mercearia", "un", 2, 0, [
        ("Arroz Branco Tipo 1 5kg", "Grão Nobre", 27.90),
        ("Arroz Branco Tipo 1 5kg", "Leve Bem", 23.90),
        ("Arroz Branco Tipo 1 1kg", "Grão Nobre", 6.49)]),
    "feijao": ("mercearia", "un", 2, 0.3, [
        ("Feijão Carioca 1kg", "Grão Nobre", 7.99),
        ("Feijão Carioca 1kg", "Leve Bem", 6.79)]),
    "canjiquinha": ("mercearia", "un", 0.15, 0.2, [
        ("Canjiquinha de Milho 500g", "Casa da Roça", 4.49)]),
    "fuba": ("mercearia", "un", 0.8, 0.1, [
        ("Fubá Mimoso 1kg", "Casa da Roça", 4.99),
        ("Fubá de Moinho d'Água 1kg", "Casa da Roça", 8.90)]),
    "polvilho": ("mercearia", "un", 0.25, 0.3, [
        ("Polvilho Azedo 500g", "Casa da Roça", 9.49),
        ("Polvilho Doce 500g", "Casa da Roça", 8.49)]),
    "oleo": ("mercearia", "un", 1.5, 0.3, [
        ("Óleo de Soja 900ml", "Campo Dourado", 7.49)]),
    "acucar": ("mercearia", "un", 1.5, 0, [
        ("Açúcar Refinado 1kg", "Doce Lar", 4.99),
        ("Açúcar Cristal 5kg", "Doce Lar", 19.90)]),
    "sal": ("mercearia", "un", 0.5, 0, [
        ("Sal Refinado 1kg", "Mar Azul", 2.99)]),
    "sal_grosso": ("mercearia", "un", 0.3, 0, [
        ("Sal Grosso 1kg", "Mar Azul", 3.49)]),
    "cafe": ("mercearia", "un", 3, 0.2, [
        ("Café Torrado e Moído 500g", "Fazenda Santa Clara", 24.90),
        ("Café Torrado e Moído 500g", "Leve Bem", 19.90),
        ("Café Extraforte 250g", "Fazenda Santa Clara", 13.90)]),
    "achocolatado": ("mercearia", "un", 1.5, 0, [
        ("Achocolatado em Pó 400g", "Cacauzinho", 9.99),
        ("Achocolatado em Pó 370g", "Choco Mais", 8.79)]),
    "goiabada": ("mercearia", "un", 0.4, 0, [
        ("Goiabada Cascão 600g", "Tacho de Cobre", 16.90),
        ("Goiabada 300g", "Doce Lar", 6.99)]),
    "macarrao": ("mercearia", "un", 2, 0.3, [
        ("Macarrão Espaguete 500g", "Nonna Rosa", 4.99),
        ("Macarrão Parafuso 500g", "Nonna Rosa", 4.99),
        ("Macarrão Espaguete 500g", "Leve Bem", 3.89)]),
    "molho_tomate": ("mercearia", "un", 1.5, 0.3, [
        ("Molho de Tomate Tradicional 300g", "Tomatino", 3.49),
        ("Molho de Tomate Manjericão 300g", "Tomatino", 3.79)]),
    "farinha_mandioca": ("mercearia", "un", 0.5, 0, [
        ("Farinha de Mandioca Torrada 500g", "Casa da Roça", 6.49)]),
    "farofa_pronta": ("mercearia", "un", 0.3, 0, [
        ("Farofa Pronta Temperada 250g", "Casa da Roça", 5.99)]),
    "biscoito_recheado": ("mercearia", "un", 3, 0.4, [
        ("Biscoito Recheado Chocolate 130g", "Crocantinho", 3.29),
        ("Biscoito Recheado Morango 130g", "Crocantinho", 3.29),
        ("Biscoito Recheado Chocolate 140g", "Delícia", 3.59)]),
    "biscoito_agua_sal": ("mercearia", "un", 1.5, 0, [
        ("Biscoito Água e Sal 350g", "Delícia", 6.49)]),
    "sardinha": ("mercearia", "un", 0.6, 0.5, [
        ("Sardinha em Óleo 125g", "Mar Azul", 5.49)]),
    # açougue
    "carne_moida": ("acougue", "kg", 2, 0.7, [
        ("Carne Moída de Patinho", "Açougue da Casa", 44.90)]),
    "frango": ("acougue", "kg", 2.5, 1.2, [
        ("Peito de Frango", "Açougue da Casa", 21.90),
        ("Coxa e Sobrecoxa de Frango", "Açougue da Casa", 15.90)]),
    "picanha": ("acougue", "kg", 0.4, 1.3, [
        ("Picanha Bovina", "Açougue da Casa", 79.90)]),
    "linguica": ("acougue", "kg", 0.8, 1.0, [
        ("Linguiça Toscana", "Sabor do Sítio", 24.90),
        ("Linguiça Calabresa", "Sabor do Sítio", 29.90)]),
    "costelinha": ("acougue", "kg", 0.3, 1.1, [
        ("Costelinha de Porco", "Açougue da Casa", 32.90)]),
    "torresmo": ("acougue", "un", 0.3, 0.1, [
        ("Barriga para Torresmo 500g", "Sabor do Sítio", 21.90)]),
    "bacon": ("acougue", "un", 0.5, 0, [
        ("Bacon em Cubos 250g", "Sabor do Sítio", 12.90)]),
    # hortifrúti
    "banana": ("hortifruti", "kg", 5, 1.2, [("Banana Prata", "Hortifrúti", 6.99)]),
    "tomate": ("hortifruti", "kg", 4, 0.8, [("Tomate Italiano", "Hortifrúti", 8.99)]),
    "cebola": ("hortifruti", "kg", 3, 0.8, [("Cebola", "Hortifrúti", 5.49)]),
    "batata": ("hortifruti", "kg", 3, 1.2, [("Batata Inglesa", "Hortifrúti", 6.49)]),
    "alho": ("hortifruti", "un", 1.5, 0, [("Alho Embalado 200g", "Hortifrúti", 6.99)]),
    "alface": ("hortifruti", "un", 1.5, 0, [("Alface Crespa", "Hortifrúti", 3.99)]),
    "cenoura": ("hortifruti", "kg", 2, 0.7, [("Cenoura", "Hortifrúti", 5.99)]),
    "laranja": ("hortifruti", "kg", 2, 1.5, [("Laranja Pera", "Hortifrúti", 4.49)]),
    "maca": ("hortifruti", "kg", 2, 0.8, [("Maçã Gala", "Hortifrúti", 11.90)]),
    "mamao": ("hortifruti", "un", 1, 0, [("Mamão Formosa", "Hortifrúti", 9.90)]),
    "limao": ("hortifruti", "kg", 1.5, 0.5, [("Limão Taiti", "Hortifrúti", 5.99)]),
    "couve": ("hortifruti", "un", 0.5, 0, [("Couve Manteiga Maço", "Hortifrúti", 3.99)]),
    "quiabo": ("hortifruti", "kg", 0.5, 0.4, [("Quiabo", "Hortifrúti", 12.90)]),
    "ora_pro_nobis": ("hortifruti", "un", 0.1, 0, [("Ora-pro-nóbis Maço", "Hortifrúti", 5.99)]),
    # bebidas
    "cerveja": ("bebidas", "un", 4, 6, [
        ("Cerveja Pilsen Lata 350ml", "Gelada", 3.49),
        ("Cerveja Pilsen Lata 350ml", "Rio Claro", 3.99),
        ("Cerveja Puro Malte Long Neck 330ml", "Rio Claro", 5.99)]),
    "refrigerante": ("bebidas", "un", 5, 0.5, [
        ("Refrigerante Cola 2L", "Gasosa", 9.99),
        ("Refrigerante Guaraná 2L", "Gasosa", 8.49),
        ("Refrigerante Guaraná 2L", "Leve Bem", 5.99)]),
    "suco": ("bebidas", "un", 2, 0.3, [
        ("Suco de Uva Integral 1L", "Pomar", 12.90),
        ("Néctar de Laranja 1L", "Pomar", 6.99)]),
    "agua_mineral": ("bebidas", "un", 3, 1, [
        ("Água Mineral sem Gás 1,5L", "Fonte Clara", 2.99),
        ("Água Mineral sem Gás 5L", "Fonte Clara", 7.49)]),
    "energetico": ("bebidas", "un", 0.6, 0.5, [
        ("Energético Lata 250ml", "Volt", 7.99)]),
    "cachaca": ("bebidas", "un", 0.3, 0, [
        ("Cachaça Prata 1L", "Engenho Velho", 19.90),
        ("Cachaça Artesanal de Alambique 700ml", "Engenho Velho", 49.90)]),
    "gelo": ("bebidas", "un", 0.8, 0.5, [("Gelo em Cubos 5kg", "Polar", 12.90)]),
    "carvao": ("bebidas", "un", 0.4, 0.2, [("Carvão Vegetal 3kg", "Brasa Viva", 19.90)]),
    "pao_de_alho": ("padaria", "un", 0.3, 0, [("Pão de Alho 400g", "Brasa Viva", 14.90)]),
    # limpeza e higiene
    "papel_higienico": ("limpeza", "un", 2, 0, [
        ("Papel Higiênico Folha Dupla 12 rolos", "Macio", 21.90),
        ("Papel Higiênico Folha Simples 12 rolos", "Leve Bem", 13.90)]),
    "sabao_po": ("limpeza", "un", 1, 0, [("Sabão em Pó 1,6kg", "Brilho", 22.90)]),
    "amaciante": ("limpeza", "un", 0.8, 0, [("Amaciante 2L", "Brilho", 15.90)]),
    "detergente": ("limpeza", "un", 2, 0.5, [("Detergente Líquido 500ml", "Brilho", 2.79)]),
    "esponja": ("limpeza", "un", 1, 0, [("Esponja Dupla Face 4 un", "Brilho", 6.49)]),
    "agua_sanitaria": ("limpeza", "un", 1, 0, [("Água Sanitária 2L", "Brilho", 6.99)]),
    "desinfetante": ("limpeza", "un", 0.8, 0, [("Desinfetante Lavanda 2L", "Brilho", 9.99)]),
    "saco_lixo": ("limpeza", "un", 0.8, 0, [("Saco para Lixo 50L 30 un", "Brilho", 11.90)]),
    "sabonete": ("higiene", "un", 1.5, 1, [("Sabonete Erva-Doce 85g", "Flor do Campo", 2.49)]),
    "creme_dental": ("higiene", "un", 1.2, 0.2, [("Creme Dental 90g", "Sorriso", 4.99)]),
    "shampoo": ("higiene", "un", 0.8, 0, [("Shampoo 350ml", "Flor do Campo", 14.90)]),
    "fralda": ("higiene", "un", 0.15, 0, [
        ("Fralda Descartável RN 36 un", "Fofinho", 39.90),
        ("Fralda Descartável P 46 un", "Fofinho", 49.90),
        ("Fralda Descartável M 40 un", "Fofinho", 49.90)]),
    "lenco_umedecido": ("higiene", "un", 0.2, 0, [("Lenço Umedecido 50 un", "Fofinho", 9.90)]),
    # utilidades
    "vela": ("utilidades", "un", 0.03, 0.5, [("Vela Branca 8 un", "Luz", 8.99)]),
    "pilha": ("utilidades", "un", 0.1, 0.3, [("Pilha Alcalina AA 4 un", "Energia", 16.90)]),
    "fosforo": ("utilidades", "un", 0.05, 0, [("Fósforo 10 caixas", "Chama", 4.99)]),
    "fita_adesiva": ("utilidades", "un", 0.1, 0.1, [
        ("Fita Adesiva para Embalagem 45mm", "Firme", 8.49)]),
    "alpiste": ("utilidades", "un", 0.1, 0.2, [("Alpiste 500g", "Canto Livre", 9.90)]),
}

SACOLA = ("Sacola Plástica", "Leve Bem", 0.10)

# Missões de compra: probabilidade de cada categoria entrar na cesta e número
# médio de itens avulsos (sorteados pela popularidade).
MISSOES = {
    "compra_do_mes": dict(avulsos=7, itens={
        "arroz": .85, "feijao": .80, "oleo": .60, "acucar": .55, "cafe": .55,
        "sal": .20, "macarrao": .40, "molho_tomate": .30, "leite": .55,
        "papel_higienico": .50, "sabao_po": .40, "detergente": .45,
        "creme_dental": .30, "sabonete": .35, "carne_moida": .30, "frango": .45,
        "ovos": .40, "fuba": .30, "biscoito_agua_sal": .20}),
    "cafe_da_manha": dict(avulsos=1, itens={
        "pao_frances": .88, "leite": .50, "manteiga": .30, "margarina": .20,
        "requeijao": .25, "queijo_minas": .40, "pao_de_queijo": .25, "cafe": .40,
        "achocolatado": .15, "mamao": .12, "banana": .20, "broa_de_fuba": .20}),
    "compra_rapida": dict(avulsos=2.5, itens={"pao_frances": .35, "refrigerante": .15}),
    "churrasco": dict(avulsos=1.5, itens={
        "carvao": .75, "picanha": .55, "linguica": .65, "frango": .25,
        "pao_de_alho": .40, "farofa_pronta": .45, "cerveja": .75,
        "cachaca": .10, "refrigerante": .40, "gelo": .40, "sal_grosso": .50, "limao": .30,
        "cebola": .20, "tomate": .20}),
    "tropeiro": dict(avulsos=1.5, itens={
        "feijao": .85, "farinha_mandioca": .75, "torresmo": .65, "linguica": .65,
        "couve": .60, "ovos": .50, "bacon": .30, "arroz": .45, "cebola": .30,
        "alho": .25, "cachaca": .15, "laranja": .20}),
    "frango_com_quiabo": dict(avulsos=1.5, itens={
        "frango": .90, "quiabo": .85, "fuba": .60, "ora_pro_nobis": .25,
        "alho": .35, "cebola": .35, "arroz": .30, "tomate": .20}),
    "canjiquinha": dict(avulsos=1.5, itens={
        "canjiquinha": .90, "costelinha": .80, "couve": .45, "ora_pro_nobis": .20,
        "alho": .35, "cebola": .30, "cachaca": .10}),
    "jantar_massa": dict(avulsos=1.5, itens={
        "macarrao": .85, "molho_tomate": .70, "carne_moida": .45,
        "queijo_parmesao": .35, "cebola": .30, "alho": .30, "refrigerante": .20}),
    "limpeza": dict(avulsos=1.5, itens={
        "agua_sanitaria": .50, "detergente": .55, "sabao_po": .50,
        "amaciante": .45, "esponja": .40, "desinfetante": .45,
        "papel_higienico": .35, "saco_lixo": .40}),
    "sobremesa": dict(avulsos=1.5, itens={
        "goiabada": .75, "queijo_minas": .85, "doce_de_leite": .45}),
    "quitanda": dict(avulsos=1.5, itens={
        "polvilho": .85, "queijo_minas": .75, "ovos": .65, "leite": .50,
        "oleo": .30, "fuba": .35, "cafe": .35}),
    "encomenda": dict(avulsos=0.8, itens={
        "doce_de_leite": .75, "goiabada": .45, "cachaca": .40, "cafe": .40,
        "queijo_minas": .30, "fita_adesiva": .75}),
    "hortifruti": dict(avulsos=1.5, itens={
        "banana": .55, "tomate": .50, "cebola": .45, "batata": .45,
        "alface": .35, "laranja": .30, "maca": .30, "alho": .25,
        "limao": .20, "cenoura": .35}),
    "lanche": dict(avulsos=1.5, itens={
        "biscoito_recheado": .55, "iogurte": .45, "suco": .35,
        "pao_de_forma": .30, "refrigerante": .25, "pao_de_queijo": .20}),
    "temporal": dict(avulsos=1.5, itens={
        "vela": .80, "pilha": .55, "fosforo": .50, "agua_mineral": .55,
        "pao_frances": .30}),
}

# participação das missões por dia da semana (0 = segunda)
PESO_MISSAO = {
    "compra_do_mes": [10, 10, 9, 9, 10, 12, 8],
    "cafe_da_manha": [22, 22, 22, 22, 20, 18, 22],
    "compra_rapida": [20, 20, 20, 20, 19, 13, 15],
    "churrasco":     [2, 2, 2, 3, 8, 14, 14],
    "tropeiro":      [2, 2, 3, 2, 2, 6, 6],
    "frango_com_quiabo": [2, 2, 2, 2, 2, 4, 6],
    "canjiquinha":   [1, 1, 2, 2, 2, 4, 3],
    "jantar_massa":  [9, 9, 9, 9, 8, 6, 8],
    "limpeza":       [7, 7, 7, 7, 6, 6, 4],
    "sobremesa":     [2, 2, 2, 2, 3, 4, 4],
    "quitanda":      [2, 2, 2, 2, 3, 4, 3],
    "encomenda":     [2, 2, 2, 2, 2, 1, 1],
    "hortifruti":    [13, 13, 13, 13, 12, 10, 10],
    "lanche":        [8, 8, 8, 8, 8, 6, 7],
}
NOTAS_POR_DIA = [175, 170, 180, 180, 215, 265, 215]
PROP_TEMPORAL = 0.12      # cestas "de temporal" nos dias de chuva forte
QUEDA_MOVIMENTO_CHUVA = 0.75

# famílias com bebê: chance de levar cada item, em qualquer missão
ITENS_BEBE = {"fralda": .55, "lenco_umedecido": .30, "cafe": .45, "energetico": .30}

# clientes que criam passarinho ou galinha: levam canjiquinha como ração
ITENS_CRIACAO = {"alpiste": .45, "canjiquinha": .35}

# na encomenda para quem mora longe, vai mais de uma unidade de cada produto
ITENS_ENCOMENDA = ["doce_de_leite", "goiabada", "cachaca", "cafe"]
UNIDADES_A_MAIS = 2.0

PROMO = {"achocolatado": "Cacauzinho", "biscoito_recheado": "Crocantinho"}
PROMO_PRODUTOS = {"achocolatado": "Achocolatado em Pó 400g",
                  "biscoito_recheado": "Biscoito Recheado Chocolate 130g"}
PROMO_DESCONTO_BISCOITO = 0.50


def monta_catalogo():
    linhas = []
    for cat, (secao, unidade, _, _, produtos) in CATALOGO.items():
        for descricao, marca, preco in produtos:
            linhas.append(dict(categoria=cat, secao=secao, unidade=unidade,
                               descricao=descricao, marca=marca, preco=preco))
    linhas.append(dict(categoria="sacola", secao="caixa", unidade="un",
                       descricao=SACOLA[0], marca=SACOLA[1], preco=SACOLA[2]))
    cat = pd.DataFrame(linhas)
    cat.insert(0, "cod_produto", [f"P{i:04d}" for i in range(1, len(cat) + 1)])
    return cat


def simula_clima(rng, datas):
    n = len(datas)
    mes = datas.month.to_numpy()
    chance = np.select([mes == 9, mes == 10], [0.10, 0.30], 0.50)  # em Belo Horizonte, a chuva volta em outubro
    chove = rng.random(n) < chance
    chuva = np.where(chove, rng.gamma(1.2, 7, n), 0.0)
    # dias de temporal, ao menos uma semana de distância entre eles
    # (fora da semana do encarte, para não misturar os dois efeitos)
    promo = (datas >= PROMO_INICIO) & (datas <= PROMO_FIM)
    candidatos = np.flatnonzero(~promo & (datas >= "2025-09-20"))   # antes disso, ainda é seca
    candidatos = candidatos[(candidatos >= 3) & (candidatos < n - 3)]
    temporal = []
    while len(temporal) < DIAS_TEMPORAL:
        d = rng.choice(candidatos, p=(chance[candidatos] ** 2 / (chance[candidatos] ** 2).sum()))
        if all(abs(d - t) >= 7 for t in temporal):
            temporal.append(d)
    chuva[temporal] = rng.uniform(45, 90, DIAS_TEMPORAL)
    clima = pd.DataFrame({"data": datas.date, "chuva_mm": np.round(chuva, 1)})
    return clima, set(np.array(datas.date)[temporal])


def main():
    rng = np.random.default_rng(SEMENTE)
    catalogo = monta_catalogo()
    datas = pd.date_range(INICIO, FIM, freq="D")
    clima, dias_temporal = simula_clima(rng, datas)
    promo_ini, promo_fim = pd.Timestamp(PROMO_INICIO).date(), pd.Timestamp(PROMO_FIM).date()

    categorias = list(CATALOGO)
    popularidade = np.array([CATALOGO[c][2] for c in categorias], dtype=float)
    popularidade /= popularidade.sum()
    produtos_cat = {c: catalogo[catalogo.categoria == c] for c in categorias}
    cod_sacola = catalogo.loc[catalogo.categoria == "sacola", "cod_produto"].item()
    cod_promo = {c: catalogo.loc[(catalogo.categoria == c) & (catalogo.marca == m)
                                 & (catalogo.descricao == PROMO_PRODUTOS[c]), "cod_produto"].item()
                 for c, m in PROMO.items()}

    # clientes: frequência de visita, CPF na nota e presença de bebê
    freq = rng.lognormal(0, 0.9, N_CLIENTES)
    freq /= freq.sum()
    informa_cpf = rng.random(N_CLIENTES) < PROP_CLIENTES_CPF
    tem_bebe = rng.random(N_CLIENTES) < PROP_FAMILIA_BEBE
    tem_criacao = rng.random(N_CLIENTES) < PROP_CRIACAO
    ids_clientes = np.array([f"C{i:05d}" for i in range(1, N_CLIENTES + 1)])

    preco_tabela = dict(zip(catalogo.cod_produto, catalogo.preco))
    missoes = list(PESO_MISSAO)
    linhas = []
    id_compra = 100_000

    for data in datas:
        dia = data.date()
        dsem = data.dayofweek
        temporal = dia in dias_temporal
        em_promo = promo_ini <= dia <= promo_fim
        n_notas = rng.poisson(NOTAS_POR_DIA[dsem] * (QUEDA_MOVIMENTO_CHUVA if temporal else 1))
        pesos_m = np.array([PESO_MISSAO[m][dsem] for m in missoes], dtype=float)
        if temporal:
            pesos_m[missoes.index("churrasco")] *= 0.2   # ninguém faz churrasco no temporal
        pesos_m /= pesos_m.sum()

        for _ in range(n_notas):
            id_compra += 1
            cli = rng.choice(N_CLIENTES, p=freq)
            if temporal and rng.random() < PROP_TEMPORAL:
                missao = "temporal"
            else:
                missao = missoes[rng.choice(len(missoes), p=pesos_m)]

            cesta = {c for c, p in MISSOES[missao]["itens"].items() if rng.random() < p}
            n_avulsos = rng.poisson(MISSOES[missao]["avulsos"])
            if n_avulsos:
                cesta |= set(rng.choice(categorias, size=n_avulsos, replace=False, p=popularidade))
            if tem_bebe[cli]:
                cesta |= {c for c, p in ITENS_BEBE.items() if rng.random() < p}
            if tem_criacao[cli]:
                cesta |= {c for c, p in ITENS_CRIACAO.items() if rng.random() < p}
            combo = em_promo and rng.random() < PROMO_ADESAO
            if combo:
                cesta |= set(PROMO)
            if not cesta:
                cesta = {rng.choice(categorias, p=popularidade)}

            # hora da compra: churrasco de manhã no fim de semana; demais com
            # picos no fim da manhã e no início da noite
            if missao == "churrasco" and dsem >= 5:
                hora = rng.normal(10.5, 1.2)
            else:
                hora = rng.choice([rng.normal(11, 1.5), rng.normal(18.5, 1.5)], p=[0.45, 0.55])
            hora = float(np.clip(hora, 7.0, 21.9))
            data_hora = data + pd.Timedelta(hours=hora)
            data_hora = data_hora.floor("min")

            itens_nota = []
            for c in sorted(cesta):
                prods = produtos_cat[c]
                if combo and c in PROMO:
                    cod = cod_promo[c]
                elif em_promo and c in PROMO and rng.random() < 0.5:
                    cod = cod_promo[c]
                else:
                    cod = prods.cod_produto.iloc[rng.integers(len(prods))]
                preco = preco_tabela[cod]
                unidade, qtd_media = CATALOGO[c][1], CATALOGO[c][3]
                if em_promo and c == "biscoito_recheado" and cod == cod_promo[c] and "achocolatado" in cesta:
                    preco = round(preco * (1 - PROMO_DESCONTO_BISCOITO), 2)
                if unidade == "kg":
                    qtd = round(max(0.1, rng.gamma(4, qtd_media / 4)), 3)
                    itens_nota.append((cod, qtd, preco))
                else:
                    qtd = 1 + rng.poisson(qtd_media)
                    if missao == "encomenda" and c in ITENS_ENCOMENDA:
                        qtd += rng.poisson(UNIDADES_A_MAIS)
                    if c == "cerveja":
                        qtd = int(rng.choice([1, 2, 6, 12], p=[.15, .15, .4, .3]))
                    if qtd > 1 and rng.random() < PROB_LINHA_DUPLICADA:
                        # item passado no caixa em duas vezes
                        itens_nota.append((cod, qtd - 1, preco))
                        itens_nota.append((cod, 1, preco))
                    else:
                        itens_nota.append((cod, qtd, preco))
            if rng.random() < PROB_SACOLA:
                itens_nota.append((cod_sacola, int(1 + rng.poisson(len(cesta) / 4)), SACOLA[2]))

            cliente = ids_clientes[cli] if informa_cpf[cli] else ""
            for cod, qtd, preco in itens_nota:
                linhas.append((id_compra, data_hora, cliente, cod, qtd, preco, round(qtd * preco, 2)))

    notas = pd.DataFrame(linhas, columns=["id_compra", "data_hora", "id_cliente", "cod_produto",
                                          "quantidade", "valor_unitario", "valor_total"])
    notas["data_hora"] = notas["data_hora"].dt.strftime("%Y-%m-%d %H:%M")
    notas["quantidade"] = [f"{q:g}" for q in notas["quantidade"]]

    PASTA.mkdir(exist_ok=True)
    notas.to_csv(PASTA / "mercado_notas.csv", index=False)
    catalogo.to_csv(PASTA / "mercado_produtos.csv", index=False)
    clima.to_csv(PASTA / "clima_diario.csv", index=False)
    print(f"{notas.id_compra.nunique()} notas, {len(notas)} linhas, {len(catalogo)} produtos")
    print("dias de temporal:", sorted(str(d) for d in dias_temporal))


if __name__ == "__main__":
    main()
