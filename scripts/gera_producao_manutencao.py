"""Simula o modelo de manutenção em uso, de janeiro a junho de 2025.

Parte da mesma história de `gera_dados_manutencao.py`. O modelo é treinado com os
dados até dezembro de 2024 e não é atualizado. Toda segunda-feira ele lê os dados
registrados até o domingo e aponta as máquinas acima do limiar:

- 40 máquinas sorteadas no início formam o grupo de controle: o modelo as avalia, mas
  elas seguem só a preventiva;
- as demais máquinas apontadas são inspecionadas de segunda a sexta, do maior para o menor risco;
- a inspeção encontra um componente com desgaste acima de 75% em 90% das vezes, e
  ele é trocado no mesmo dia; as quebras súbitas não são detectadas;
- se a máquina estiver parada no dia marcado, a inspeção é cancelada.

Grava em `data/`, com o sufixo `_monitoramento`, as leituras, as ordens e o gabarito,
em `injetoras_previsoes.csv` o registro das previsões de cada semana e em
`injetoras_semanas.csv` a tabela semanal de 2023 e 2024, usada no treinamento.

    python scripts/gera_producao_manutencao.py            (cerca de 1 min)
    python scripts/gera_producao_manutencao.py futuros    (20 futuros possíveis, cerca de 3 min)

O segundo comando grava `injetoras_futuros.csv`: cada linha é um sorteio diferente do
semestre, com e sem o modelo, a partir do mesmo passado.

A lista de cada semana depende do modelo. Outra versão do scikit-learn pode gerar
dados um pouco diferentes, e por isso o capítulo deve ler os arquivos gravados.
"""

import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import avalia_dados_manutencao as aval
import gera_dados_manutencao as gerador

LIMIAR = 0.10                  # escolhido na validação do capítulo 2
N_CONTROLE = 40
DESGASTE_VISIVEL = 0.75
CHANCE_DE_ACHAR = 0.90
INICIO = pd.Timestamp("2025-01-06")
SEGUNDAS = pd.date_range(INICIO, "2025-06-23", freq="W-MON")
BRUTOS = ["temp_oleo", "pressao", "ciclo", "vibracao"]
COLUNAS_LEITURAS = ["data", "id_maquina", "horas_uso", "temp_oleo", "pressao", "ciclo",
                    "ciclo_padrao", "vibracao"]
COLUNAS_ORDENS = ["id_maquina", "tipo", "componente", "data_ocorrencia", "data_registro",
                  "data_conclusao", "horas_paradas"]


def passado(semente=gerador.SEMENTE):
    """Cadastro, leituras e ordens até dezembro de 2024, como estão nos arquivos."""
    maquinas, lei, ords, gab, _ = gerador.gera(semente)
    ate = gerador.FIM_CAPITULO
    return (maquinas, lei[lei["data"] <= ate], ords[ords["data_ocorrencia"] <= ate],
            gab[gab["data_ocorrencia"] <= ate])


def treina(maquinas, lei, ords, limite=INICIO):
    """Modelo do capítulo 2, com as semanas já encerradas e registradas até `limite`."""
    segundas = pd.date_range("2023-01-02", limite - pd.Timedelta(days=14), freq="W-MON")
    sem = aval.tabela_semanal(maquinas, *aval.limpa(lei, ords), segundas)
    prep = ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), aval.NUMERICAS),
        ("cat", OneHotEncoder(drop="first"), ["porte"])])
    modelo = make_pipeline(prep, RandomForestClassifier(300, min_samples_leaf=5, random_state=42))
    return modelo.fit(sem, sem["quebra_7d"]), sem


class Producao:
    """Ligação entre a simulação e o modelo. `futuro` escolhe um dos futuros possíveis."""

    def __init__(self, historia, modelo, futuro=0, usa_modelo=True):
        self.maquinas, self.lei, self.ords, _ = historia
        self.modelo, self.futuro, self.usa_modelo = modelo, futuro, usa_modelo
        self.rng = np.random.default_rng([gerador.SEMENTE, futuro, 1])   # inspeções e sorteio
        self.rng_registro = np.random.default_rng([gerador.SEMENTE, futuro, 2])
        self.controle = set(self.rng.choice(self.maquinas["id_maquina"], N_CONTROLE, replace=False))
        self.tampas = set(self.maquinas.loc[self.maquinas["setor"] == "Tampas", "id_maquina"])
        self.lidas, self.registradas, self.previsoes, self.fila = 0, [], [], {}
        # coletor fora do ar, na mesma frequência do passado (5 vezes por mês)
        dias = pd.date_range("2025-01-01", gerador.FIM)
        self.fora = {(self.maquinas["id_maquina"].iloc[m], dia)
                     for m, a, k in zip(self.rng_registro.integers(gerador.N_MAQUINAS, size=30),
                                        self.rng_registro.integers(len(dias), size=30),
                                        self.rng_registro.integers(3, 13, size=30))
                     for dia in dias[a:a + k]}

    def registra(self, leituras):
        """Passa as leituras novas pelo sistema de coleta, com os defeitos de sempre."""
        novas = pd.DataFrame([x for x in leituras[self.lidas:]
                              if x[0] > pd.Timestamp(gerador.FIM_CAPITULO)], columns=COLUNAS_LEITURAS)
        self.lidas = len(leituras)
        if novas.empty:
            return
        recal = (novas["data"] >= gerador.MUDANCAS["vibracao_recalibrada"]) \
            & novas["id_maquina"].isin(self.tampas)
        novas.loc[recal, "vibracao"] *= 1.15
        novas[BRUTOS + ["ciclo_padrao"]] = novas[BRUTOS + ["ciclo_padrao"]].round(2)
        novas["horas_uso"] = novas["horas_uso"].round(1)
        for c in BRUTOS:
            novas.loc[self.rng_registro.random(len(novas)) < 0.012, c] = np.nan
        fora = [x in self.fora for x in zip(novas["id_maquina"], novas["data"])]
        novas.loc[fora, BRUTOS] = np.nan
        self.registradas.append(novas)

    def tabelas(self, ordens):
        lei = pd.concat([self.lei] + self.registradas, ignore_index=True)
        novas = pd.DataFrame(ordens, columns=COLUNAS_ORDENS)
        novas = novas[novas["data_ocorrencia"] > gerador.FIM_CAPITULO]
        return lei, pd.concat([self.ords, novas], ignore_index=True)

    def agenda(self, d, dia, ids, leituras, ordens):
        if not self.usa_modelo or dia < INICIO:
            return []
        if dia in SEGUNDAS:
            self.registra(leituras)
            lei, ords = self.tabelas(ordens)
            # as janelas nunca passam de uma manutenção; 230 dias bastam
            lei, ords = aval.limpa(lei[lei["data"] >= dia - pd.Timedelta(days=230)], ords)
            sem = aval.tabela_semanal(self.maquinas, lei, ords, pd.DatetimeIndex([dia]))
            sem = sem.drop(columns=["quebra_7d", "parada"])
            sem["prob"] = self.modelo.predict_proba(sem)[:, 1]
            sem["alerta"] = sem["prob"] >= LIMIAR
            sem["grupo"] = np.where(sem["id_maquina"].isin(self.controle), "controle", "modelo")
            sem["data_inspecao"], sem["resultado"] = pd.NaT, ""
            fila = sem[sem["alerta"] & (sem["grupo"] == "modelo")].sort_values("prob", ascending=False)
            self.fila = {}
            for k, linha in enumerate(fila.index):
                quando = 5 * k // len(fila)
                self.fila.setdefault(d + quando, []).append(linha)
                sem.loc[linha, "data_inspecao"] = dia + pd.Timedelta(days=quando)
            self.previsoes.append(sem)
        self.posicao = {int(self.previsoes[-1].at[k, "id_maquina"][4:]) - 1: k
                        for k in self.fila.get(d, [])}
        return list(self.posicao)

    def anota(self, i, texto):
        self.previsoes[-1].loc[self.posicao[i], "resultado"] = texto

    def cancela(self, i):
        self.anota(i, "cancelada")

    def inspeciona(self, i, desgaste):
        achados = np.flatnonzero((desgaste >= DESGASTE_VISIVEL)
                                 & (self.rng.random(3) < CHANCE_DE_ACHAR))
        self.anota(i, "problema encontrado" if len(achados) else "nada encontrado")
        return list(achados)


def roda(historia, modelo, futuro=0, usa_modelo=True):
    p = Producao(historia, modelo, futuro, usa_modelo)
    _, leituras, ordens, gabarito, _ = gerador.simula(gerador.SEMENTE, p)
    p.registra(list(leituras.itertuples(index=False, name=None)))
    lei, ords = p.tabelas(ordens)
    novo = gabarito["data_ocorrencia"] > gerador.FIM_CAPITULO
    prev = pd.concat(p.previsoes, ignore_index=True) if p.previsoes else None
    return lei, ords, gabarito[novo], prev


def sem_recalibracao(historia, modelo, lei, ords, prev):
    """Probabilidade de cada previsão se as leituras de Tampas fossem corrigidas.

    As inspeções e as quebras são as que ocorreram; só a escala do sensor muda.
    """
    maquinas, lei = historia[0], lei[lei["data"] >= "2024-05-01"].copy()
    tampas = maquinas.loc[maquinas["setor"] == "Tampas", "id_maquina"]
    recal = (lei["data"] >= gerador.MUDANCAS["vibracao_recalibrada"]) & lei["id_maquina"].isin(tampas)
    lei.loc[recal, "vibracao"] /= 1.15
    sem = aval.tabela_semanal(maquinas, *aval.limpa(lei, ords), SEGUNDAS)
    sem["prob_corrigida"] = modelo.predict_proba(sem)[:, 1]
    return prev.merge(sem[["segunda", "id_maquina", "prob_corrigida"]], how="left",
                      on=["segunda", "id_maquina"], validate="one_to_one")


def compara(futuro):
    """O mesmo semestre com e sem o modelo; as quebras são contadas a partir de INICIO."""
    historia, modelo = compara.base
    _, _, sem_modelo, _ = roda(historia, modelo, futuro, usa_modelo=False)
    _, ords, gab, prev = roda(historia, modelo, futuro)
    ords, gab = ords[ords["data_ocorrencia"] >= INICIO], gab[gab["data_ocorrencia"] >= INICIO]
    sem_modelo = sem_modelo[sem_modelo["data_ocorrencia"] >= INICIO]
    controle = prev.loc[prev["grupo"] == "controle", "id_maquina"].unique()
    return {"futuro": futuro, "quebras_sem_modelo": len(sem_modelo), "quebras_com_modelo": len(gab),
            "inspecoes": int((ords["tipo"] == "inspeção").sum()),
            "reparos": int((ords["tipo"] == "reparo planejado").sum()),
            "quebras_controle": int(gab["id_maquina"].isin(controle).sum()),
            "quebras_modelo": int((~gab["id_maquina"].isin(controle)).sum())}


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    opcoes = dict(index=False, encoding="utf-8", lineterminator="\n")
    historia = passado()
    modelo, _ = treina(*historia[:3])
    if sys.argv[1:] == ["futuros"]:
        compara.base = historia, modelo
        with ProcessPoolExecutor(4) as ex:
            futuros = pd.DataFrame(ex.map(compara, range(20)))
        futuros.to_csv(gerador.PASTA / "injetoras_futuros.csv", **opcoes)
        print(futuros.to_string(index=False))
        sys.exit()
    lei, ords, gab, prev = roda(historia, modelo)
    prev = sem_recalibracao(historia, modelo, lei, ords, prev)
    corte = gerador.FIM_CAPITULO
    lei, ords = lei[lei["data"] > corte], ords[ords["data_ocorrencia"] > corte].copy()
    # 5% das quebras são digitadas duas vezes
    rng = np.random.default_rng([gerador.SEMENTE, 0, 3])
    copia = ords[(ords["tipo"] == "quebra") & (rng.random(len(ords)) < 0.05)].copy()
    copia["data_registro"] += pd.to_timedelta(rng.integers(0, 3, len(copia)), unit="D")
    ords = pd.concat([ords, copia]).sort_values(["data_registro", "id_maquina"], ignore_index=True)
    ords["id_ordem"] = [f"OS-{i:05d}" for i in range(len(historia[2]) + 1,
                                                     len(historia[2]) + len(ords) + 1)]
    semanas = aval.tabela_semanal(historia[0], *aval.limpa(*historia[1:3]),
                                  pd.date_range("2023-01-02", "2024-12-23", freq="W-MON"))
    colunas = ["segunda", "id_maquina", "setor", "porte"] + aval.NUMERICAS
    for nome, tab in [("leituras_monitoramento", lei), ("gabarito_monitoramento", gab),
                      ("ordens_monitoramento", ords[["id_ordem"] + COLUNAS_ORDENS]),
                      ("previsoes", prev[colunas + ["prob", "prob_corrigida", "alerta", "grupo", "data_inspecao", "resultado"]]
                       .round({c: 4 for c in aval.NUMERICAS + ["prob"]} | {"prob_corrigida": 8})),
                      ("semanas", semanas[colunas + ["quebra_7d"]].round(4))]:
        tab.to_csv(gerador.PASTA / f"injetoras_{nome}.csv", **opcoes)
        print(f"{nome}: {len(tab)} linhas")
