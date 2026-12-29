"""Gera a base simulada usada nas figuras do capítulo de treinamento de modelos.

Cada linha é um profissional que aderiu ao programa da MagnObra, com o que a
rede sabia dele no dia da adesão e o valor que ele comprou nos 12 meses
seguintes, que é o alvo:

- `id_profissional`: identificador;
- `mes_adesao`: mês de adesão ao programa;
- `tipo_profissional`: pedreiro, eletricista, encanador, pintor, arquiteto ou
  construtora pequena;
- `n_enderecos_entrega`: endereços de entrega nos 12 meses antes da adesão;
- `compras_ano_anterior`: valor comprado nos 12 meses antes da adesão, em R$;
- `compras_ano_seguinte`: valor comprado nos 12 meses após a adesão, em R$.

A base é fictícia e serve só às figuras. Os números citados no texto do
capítulo são exemplos escolhidos à mão e não saem dela.

O alvo só é conhecido um ano depois da adesão. Por isso o histórico cobre
quatro anos, para que as figuras possam treinar o modelo apenas com quem já
tinha completado os 12 meses quando começa o período de avaliação.

Uso, a partir da raiz do projeto:

    python scripts/gera_treino_magnobra.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEMENTE = 2024
N_PROFISSIONAIS = 600
MESES = pd.period_range("2021-01", "2024-12", freq="M")
SAIDA = Path(__file__).resolve().parents[1] / "data" / "magnobra_compras_profissionais.csv"

# peso no sorteio, mediana das compras do ano anterior (R$), dispersão da
# lognormal, média de endereços de entrega e efeito do tipo no alvo (R$)
TIPOS = {
    "pedreiro": (0.32, 12_000, 0.55, 4.0, 0),
    "eletricista": (0.24, 11_000, 0.55, 2.5, 0),
    "encanador": (0.16, 10_500, 0.55, 2.5, -500),
    "pintor": (0.14, 11_000, 0.55, 2.5, -500),
    "arquiteto": (0.09, 12_000, 0.75, 2.0, -3_000),
    "construtora pequena": (0.05, 28_000, 0.80, 6.0, 6_000),
}

# sinal: cresce com as compras anteriores e satura nos valores altos
TETO = 26_000            # efeito máximo das compras anteriores, em R$
MEIA_SATURACAO = 14_000  # compras anteriores que dão metade do efeito máximo
POTENCIA = 2.0           # quanto maior, mais marcada é a curva em S
POR_ENDERECO = 900       # R$ por endereço de entrega
RUIDO = 0.22             # desvio padrão do ruído, em escala logarítmica

# imprevistos: um contrato grande que surge ou uma obra cancelada
P_IMPREVISTO = 0.05
SALTO = (1.6, 2.2)
QUEDA = (0.3, 0.6)


def main():
    rng = np.random.default_rng(SEMENTE)
    n = N_PROFISSIONAIS

    tipo = rng.choice(list(TIPOS), size=n, p=[t[0] for t in TIPOS.values()])
    _, mediana, dispersao, enderecos, efeito = (
        np.array(v, dtype=float) for v in zip(*(TIPOS[t] for t in tipo)))

    anterior = mediana * rng.lognormal(0, dispersao)
    n_enderecos = rng.poisson(enderecos)

    x = anterior ** POTENCIA
    sinal = (3_000 + TETO * x / (x + MEIA_SATURACAO ** POTENCIA)
             + POR_ENDERECO * n_enderecos + efeito)
    seguinte = sinal.clip(min=1_500) * rng.lognormal(0, RUIDO, n)

    imprevisto = rng.random(n) < P_IMPREVISTO
    fator = np.where(rng.random(n) < 0.5, rng.uniform(*SALTO, n), rng.uniform(*QUEDA, n))
    seguinte = np.where(imprevisto, seguinte * fator, seguinte)

    df = pd.DataFrame({
        "mes_adesao": np.sort(rng.choice(MESES.astype(str), size=n)),
        "tipo_profissional": tipo,
        "n_enderecos_entrega": n_enderecos,
        "compras_ano_anterior": anterior.round(-1).astype(int),
        "compras_ano_seguinte": seguinte.round(-1).astype(int),
    })
    df.insert(0, "id_profissional", np.arange(1, n + 1))

    SAIDA.parent.mkdir(exist_ok=True)
    df.to_csv(SAIDA, index=False)
    print(f"{len(df)} profissionais gravados em {SAIDA}")


if __name__ == "__main__":
    main()
