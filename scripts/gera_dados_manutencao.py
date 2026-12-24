"""Gera a base simulada do capítulo de manutenção preditiva.

O cenário é uma fábrica fictícia de embalagens plásticas (potes, tampas e
baldes) com 200 injetoras. São três tabelas, gravadas em `data/`:

- `injetoras_maquinas.csv`: o cadastro das máquinas (porte, setor e ano);
- `injetoras_leituras.csv`: as leituras diárias dos sensores e as horas de uso;
- `injetoras_ordens.csv`: as ordens de serviço (quebras, preventivas e trocas
  de molde).

A simulação acompanha cada máquina dia a dia. Três componentes (bomba
hidráulica, resistência e vedação) se desgastam com o uso; o desgaste aparece
nos sensores só na parte final e aumenta a chance de quebra. A manutenção
preventiva, feita por calendário, reduz o desgaste. Além dessas quebras
graduais, há quebras súbitas (comando elétrico), que não dão sinal nos sensores.

Duas informações influenciam as quebras e NÃO estão nas tabelas: a proporção
de plástico reciclado na matéria-prima e a fragilidade própria de cada máquina.
A primeira fica em `injetoras_materia_prima.csv`, com um registro por lote, e a
natureza de cada quebra (gradual ou súbita), em `injetoras_gabarito.csv`. As duas
são usadas apenas no fim do capítulo.

Os meses de julho de 2024 a junho de 2025 são gravados à parte, com o sufixo
`_monitoramento`, para um capítulo futuro sobre o acompanhamento do modelo.
Nesse período há três mudanças plantadas (ver MUDANCAS).

Uso, a partir da raiz do projeto:

    python scripts/gera_dados_manutencao.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEMENTE = 2024
N_MAQUINAS = 200

INICIO_SIMULACAO = "2022-01-01"   # aquecimento: o desgaste não começa do zero
INICIO_ORDENS = "2022-07-01"
INICIO_LEITURAS = "2022-11-28"
FIM_CAPITULO = "2024-06-30"
FIM = "2025-06-29"

COMPONENTES = ["bomba hidráulica", "resistência", "vedação"]
DIAS_ATE_GASTAR = np.array([190, 225, 210])  # uso típico até o desgaste chegar a 1
CICLO_PREVENTIVA = 90                        # dias entre preventivas
RISCO_SUBITA = 0.62 / 365                    # quebras súbitas por máquina e dia
EFEITO_RECICLADO = 1.0                       # aceleração do desgaste (log)

# mudanças plantadas no período de monitoramento
MUDANCAS = {
    "bombas_novo_fornecedor": "2024-10-01",   # bombas gastam 40% mais rápido em Potes
    "vibracao_recalibrada": "2025-01-13",     # sensor passa a marcar 15% a mais em Tampas
    "preventiva_120_dias": "2025-04-01",      # a preventiva passa de 90 para 120 dias
}

PASTA = Path(__file__).resolve().parents[1] / "data"


def sinal(desgaste):
    """Parte do desgaste que aparece nos sensores: nada até 70%, depois cresce."""
    return np.clip((desgaste - 0.70) / 0.30, 0, 1.4) ** 1.5


def simula(semente=SEMENTE, adia_preventivas=True):
    rng = np.random.default_rng(semente)
    n = N_MAQUINAS
    dias = pd.date_range(INICIO_SIMULACAO, FIM)
    mudanca = {k: pd.Timestamp(v) for k, v in MUDANCAS.items()}

    # ---------------------------------------------------------------- cadastro
    porte = rng.choice(["Pequena", "Média", "Grande"], n, p=[0.45, 0.35, 0.20])
    setor = rng.choice(["Potes", "Tampas", "Baldes"], n, p=[0.45, 0.35, 0.20])
    ano = 2021 - np.floor(rng.beta(1.3, 1.8, n) * 18).astype(int)
    ids = np.array([f"INJ-{i:03d}" for i in range(1, n + 1)])
    maquinas = pd.DataFrame({"id_maquina": ids, "porte": porte, "setor": setor,
                             "ano_fabricacao": ano})
    idade = 2023 - ano
    # limitada nas pontas: a fábrica trocaria uma máquina que quebrasse sem parar
    fragilidade = np.exp(np.clip(rng.normal(0, 0.25, n), -0.45, 0.45))

    # nível normal de cada máquina
    turno = rng.choice([14.0, 18.0, 21.0], n, p=[0.25, 0.45, 0.30])
    temp0 = rng.normal(46, 2.2, n) + 0.12 * (idade - 8)
    pres0 = pd.Series(porte).map({"Pequena": 125, "Média": 140, "Grande": 155}).to_numpy() \
        + rng.normal(0, 5, n)
    vib0 = np.clip(rng.normal(2.4, 0.45, n) + 0.05 * (idade - 8), 1.2, None)
    atraso0 = rng.normal(2.0, 1.2, n)       # % acima do ciclo padrão
    ciclo_porte = pd.Series(porte).map({"Pequena": 14, "Média": 22, "Grande": 38}).to_numpy()
    padrao = ciclo_porte * rng.uniform(0.8, 1.25, n)

    # --------------------------------------------------- reciclado (não medido)
    reciclado = pd.DataFrame(0.0, index=dias, columns=["Potes", "Tampas", "Baldes"])
    for s in reciclado.columns:
        d = 0
        while d < len(dias):
            dura = int(rng.integers(14, 42))
            reciclado.iloc[d:d + dura, reciclado.columns.get_loc(s)] = \
                rng.choice([0.0, 0.15, 0.30, 0.50], p=[0.35, 0.30, 0.20, 0.15])
            d += dura
    rec = reciclado[setor].to_numpy()

    # ----------------------------------------------------------- dia a dia
    desgaste = rng.uniform(0, 0.6, (n, 3))
    proxima_prev = rng.integers(1, CICLO_PREVENTIVA, n)
    proximo_molde = rng.integers(5, 60, n)
    volta = np.zeros(n, dtype=int)            # dia em que a máquina volta a operar
    ruido = np.zeros((n, 4))
    demanda = 0.0
    leituras, ordens, gabarito = [], [], []

    def abre(d, i, tipo, componente, horas_paradas, conclusao):
        atraso = 0 if tipo != "quebra" or rng.random() > 0.30 else int(rng.integers(1, 7))
        ordens.append((ids[i], tipo, componente, dias[d], dias[d] + pd.Timedelta(days=atraso),
                       dias[min(conclusao, len(dias) - 1)], horas_paradas))

    for d, dia in enumerate(dias):
        # uso: demanda comum da fábrica (maior no fim do ano) e folga aos domingos
        demanda = 0.95 * demanda + rng.normal(0, 0.015)
        sazonal = 0.06 * np.cos(2 * np.pi * (dia.dayofyear - 320) / 365)
        horas = np.clip(turno * (1 + sazonal + demanda + rng.normal(0, 0.07, n)), 4, 24)
        if dia.dayofweek == 6:
            horas = np.where(rng.random(n) < 0.6, 0, horas * 0.7)
        horas = np.where(volta > d, 0, horas)

        # a mudança de prazo também adia as preventivas já marcadas
        if adia_preventivas and dia == mudanca["preventiva_120_dias"]:
            proxima_prev = proxima_prev + (120 - CICLO_PREVENTIVA)
        # preventivas (em dias úteis) e trocas de molde
        fazer = (proxima_prev <= d) & (volta <= d) & (dia.dayofweek < 5)
        for i in np.flatnonzero(fazer):
            desgaste[i] *= rng.uniform(0.10, 0.45, 3)
            ciclo = 120 if dia >= mudanca["preventiva_120_dias"] else CICLO_PREVENTIVA
            proxima_prev[i] = d + int(rng.normal(ciclo, 8))
            horas[i] = 0
            abre(d, i, "preventiva", "", round(rng.uniform(6, 12), 1), d)
        for i in np.flatnonzero((proximo_molde <= d) & (horas > 0)):
            padrao[i] = ciclo_porte[i] * rng.uniform(0.8, 1.25)
            proximo_molde[i] = d + int(rng.integers(15, 75))
            abre(d, i, "troca de molde", "", round(rng.uniform(1, 4), 1), d)

        # desgaste do dia
        ritmo = (horas / 18) * np.exp(0.035 * (idade - 8) + EFEITO_RECICLADO * rec[d]) * fragilidade
        passo = ritmo[:, None] / DIAS_ATE_GASTAR * rng.gamma(2.0, 0.5, (n, 3))
        if dia >= mudanca["bombas_novo_fornecedor"]:
            passo[:, 0] *= np.where(setor == "Potes", 1.4, 1.0)
        desgaste += passo

        # quebras do dia
        ativo = horas > 0
        risco = 0.16 / (1 + np.exp(-(desgaste - 1.0) / 0.07)) * (horas / 18)[:, None]
        gradual = (rng.random((n, 3)) < risco) & ativo[:, None]
        subita = (rng.random(n) < RISCO_SUBITA * (horas / 16) * np.exp(0.02 * (idade - 8))) & ativo
        quebrou = gradual.any(axis=1) | subita

        # leituras do dia
        s = sinal(desgaste)
        bomba, resist, veda = s.T
        ruido = 0.6 * ruido + rng.normal(0, 0.8, (n, 4))
        ambiente = 3.0 * np.cos(2 * np.pi * (dia.dayofyear - 25) / 365)
        temp = temp0 + ambiente + 0.12 * (horas - 18) + 3.8 * bomba + 3.0 * veda + 1.3 * ruido[:, 0]
        pres = pres0 - 4.0 * bomba - 8.0 * veda \
            + 2.6 * ruido[:, 1] * (1 + 0.9 * bomba + 0.6 * veda)
        atraso = atraso0 + 3.8 * resist + 2.0 * veda + 1.2 * bomba + 2.0 * rec[d] \
            + 1.4 * ruido[:, 2]
        vib = vib0 * (1 + 0.42 * bomba + 0.10 * ruido[:, 3])
        pico = rng.random(n) < 0.01            # esbarrões e outras perturbações
        vib = np.where(pico, vib * rng.uniform(1.4, 2.2, n), vib)
        horas_reg = np.where(quebrou, horas * rng.uniform(0.1, 0.9, n), horas)
        for i in np.flatnonzero(ativo):
            leituras.append((dia, ids[i], horas_reg[i], temp[i], pres[i],
                             padrao[i] * (1 + atraso[i] / 100), padrao[i], max(vib[i], 0.3)))

        for i in np.flatnonzero(quebrou):
            if gradual[i].any():
                c = int(np.argmax(np.where(gradual[i], desgaste[i], -1)))
                componente, natureza = COMPONENTES[c], "gradual"
                desgaste[i, c] = rng.uniform(0, 0.10)
            else:
                componente, natureza = "comando elétrico", "súbita"
            parada = int(rng.choice([1, 2, 3, 5], p=[0.45, 0.30, 0.17, 0.08]))
            volta[i] = d + 1 + parada
            abre(d, i, "quebra", componente, round(24 * parada * rng.uniform(0.6, 1.0), 1),
                 d + parada)
            gabarito.append((ids[i], dia, natureza))

    leituras = pd.DataFrame(leituras, columns=["data", "id_maquina", "horas_uso", "temp_oleo",
                                               "pressao", "ciclo", "ciclo_padrao", "vibracao"])
    ordens = pd.DataFrame(ordens, columns=["id_maquina", "tipo", "componente", "data_ocorrencia",
                                           "data_registro", "data_conclusao", "horas_paradas"])
    gabarito = pd.DataFrame(gabarito, columns=["id_maquina", "data_ocorrencia", "natureza"])
    return maquinas, leituras, ordens, gabarito, reciclado


def suja(leituras, ordens, semente=SEMENTE):
    """Acrescenta os defeitos de registro e devolve as tabelas como a fábrica as teria."""
    rng = np.random.default_rng(semente + 1)
    lei = leituras.sort_values(["id_maquina", "data"], ignore_index=True)
    sensores = ["temp_oleo", "pressao", "ciclo", "vibracao"]
    recal = (lei["data"] >= MUDANCAS["vibracao_recalibrada"]) & lei["id_maquina"].isin(
        ordens.attrs["tampas"])
    lei.loc[recal, "vibracao"] *= 1.15
    lei[sensores + ["ciclo_padrao"]] = lei[sensores + ["ciclo_padrao"]].round(2)
    lei["horas_uso"] = lei["horas_uso"].round(1)

    n = len(lei)
    for c in sensores:                                   # falhas isoladas de leitura
        lei.loc[rng.random(n) < 0.012, c] = np.nan
    inicio = lei.groupby("id_maquina").head(1).index.to_numpy()
    fim = np.append(inicio[1:], n)
    meses = n / N_MAQUINAS / 26                          # dias com leitura por mês
    for _ in range(int(5 * meses)):                      # coletor fora do ar
        m = rng.integers(N_MAQUINAS)
        a = rng.integers(inicio[m], fim[m] - 1)
        lei.loc[a:min(a + rng.integers(3, 13), fim[m] - 1), sensores] = np.nan
    for _ in range(int(3 * meses)):                      # sensor travado
        m = rng.integers(N_MAQUINAS)
        a = rng.integers(inicio[m], fim[m] - 1)
        c = rng.choice(["temp_oleo", "pressao", "vibracao"])
        lei.loc[a:min(a + rng.integers(5, 19), fim[m] - 1), c] = lei.loc[a, c]

    copia = ordens[(ordens["tipo"] == "quebra") & (rng.random(len(ordens)) < 0.05)].copy()
    copia["data_registro"] += pd.to_timedelta(rng.integers(0, 3, len(copia)), unit="D")
    ords = pd.concat([ordens, copia]).sort_values(["data_registro", "id_maquina"],
                                                  ignore_index=True)
    ords.insert(0, "id_ordem", [f"OS-{i:05d}" for i in range(1, len(ords) + 1)])
    return lei.sort_values(["data", "id_maquina"], ignore_index=True), ords


def historia(semente, adia_preventivas):
    maquinas, leituras, ordens, gabarito, reciclado = simula(semente, adia_preventivas)
    leituras = leituras[leituras["data"] >= INICIO_LEITURAS]
    ordens = ordens[ordens["data_ocorrencia"] >= INICIO_ORDENS].reset_index(drop=True)
    ordens.attrs["tampas"] = maquinas.loc[maquinas["setor"] == "Tampas", "id_maquina"].tolist()
    leituras, ordens = suja(leituras, ordens, semente)
    gabarito = gabarito[gabarito["data_ocorrencia"] >= INICIO_ORDENS].reset_index(drop=True)
    return maquinas, leituras, ordens, gabarito, reciclado


def gera(semente=SEMENTE, monitoramento=True):
    """Devolve as tabelas. Sem `monitoramento`, só o período do capítulo 2 deve ser usado.

    Adiar as preventivas muda o número de linhas e, com ele, o sorteio dos defeitos
    em toda a base. Para que o capítulo 2 não mude, os dados anteriores ao adiamento
    vêm da história sem ele; as duas são iguais até essa data.
    """
    antes = historia(semente, False)
    if not monitoramento:
        return antes
    depois = historia(semente, True)
    corte = pd.Timestamp(MUDANCAS["preventiva_120_dias"])

    def junta(a, b, coluna):
        return pd.concat([a[a[coluna] < corte], b[b[coluna] >= corte]], ignore_index=True)

    leituras = junta(antes[1], depois[1], "data")
    ordens = junta(antes[2], depois[2], "data_ocorrencia")
    ordens = ordens.sort_values(["data_registro", "id_maquina"], ignore_index=True)
    ordens["id_ordem"] = [f"OS-{i:05d}" for i in range(1, len(ordens) + 1)]
    gabarito = junta(antes[3], depois[3], "data_ocorrencia")
    return antes[0], leituras, ordens, gabarito, antes[4]


if __name__ == "__main__":
    maquinas, leituras, ordens, gabarito, reciclado = gera()
    lotes = reciclado.rename_axis("data_inicio").reset_index().melt(
        "data_inicio", var_name="setor", value_name="reciclado")
    lotes = lotes[lotes.groupby("setor")["reciclado"].diff().ne(0)]
    lotes = lotes.sort_values(["data_inicio", "setor"])
    opcoes = dict(index=False, encoding="utf-8", lineterminator="\n")
    maquinas.to_csv(PASTA / "injetoras_maquinas.csv", **opcoes)
    for nome, tab, col in [("leituras", leituras, "data"), ("ordens", ordens, "data_ocorrencia"),
                           ("gabarito", gabarito, "data_ocorrencia"),
                           ("materia_prima", lotes, "data_inicio")]:
        ate = tab[col] <= FIM_CAPITULO
        tab[ate].to_csv(PASTA / f"injetoras_{nome}.csv", **opcoes)
        tab[~ate].to_csv(PASTA / f"injetoras_{nome}_monitoramento.csv", **opcoes)
        print(f"{nome}: {ate.sum()} linhas no capítulo, {(~ate).sum()} no monitoramento")
