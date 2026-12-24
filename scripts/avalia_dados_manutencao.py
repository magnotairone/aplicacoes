"""Avalia se a base simulada de manutenção é plausível.

Repete a simulação com várias sementes, compara os modelos com regras simples e
grava as figuras e os números usados em `relatorios/dados_manutencao.md`.

    python scripts/avalia_dados_manutencao.py [n_sementes]   (20 sementes: cerca de 2 min)
    python scripts/avalia_dados_manutencao.py figuras        (só as figuras, sem repetir as rodadas)
"""

import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import gera_dados_manutencao as gerador  # noqa: E402

SENSORES = ["temp_oleo", "pressao", "atraso_ciclo", "vibracao"]
INSPECAO, REPARO, QUEBRA = 500, 2_000, 10_000
PERIODOS = {"treino": ("2023-01-02", "2023-12-25"), "validacao": ("2024-01-01", "2024-03-25"),
            "teste": ("2024-04-01", "2024-06-24")}


def limpa(leituras, ordens):
    lei = leituras.sort_values(["id_maquina", "data"], ignore_index=True)
    for c in ["temp_oleo", "pressao", "ciclo", "vibracao"]:
        mudou = lei.groupby("id_maquina")[c].diff().ne(0)
        lei[c] = lei[c].where(lei.groupby(mudou.cumsum())[c].transform("size") < 4)
    lei["atraso_ciclo"] = 100 * (lei["ciclo"] / lei["ciclo_padrao"] - 1)
    ords = (ordens.sort_values("data_registro")
            .drop_duplicates(["id_maquina", "tipo", "data_ocorrencia"]))
    return lei, ords


def tabela_semanal(maquinas, lei, ords, segundas):
    calendario = pd.MultiIndex.from_product(
        [maquinas["id_maquina"], pd.date_range(lei["data"].min(), segundas[-1])],
        names=["id_maquina", "data"])
    dia = lei.set_index(["id_maquina", "data"]).reindex(calendario).reset_index()
    dia["sem_leitura"] = (dia["horas_uso"].notna() & dia[SENSORES].isna().any(axis=1)).astype(int)
    dia["horas_uso"] = dia["horas_uso"].fillna(0)

    manut = ords[ords["tipo"].isin(["quebra", "preventiva"])].copy()
    manut["conhecida"] = manut[["data_registro", "data_conclusao"]].max(axis=1)
    manut = manut.sort_values("conhecida")
    dia = pd.merge_asof(dia.sort_values("data"), manut[["id_maquina", "conhecida"]],
                        left_on="data", right_on="conhecida", by="id_maquina")
    dia["conhecida"] = dia["conhecida"].fillna(pd.Timestamp("2022-07-01"))
    dia = dia.sort_values(["id_maquina", "data"], ignore_index=True)

    trecho = dia.groupby(["id_maquina", "conhecida"], sort=False)
    dia["horas_desde_manut"] = trecho["horas_uso"].cumsum()

    def janela(coluna, n, medida):
        r = trecho[coluna].rolling(n, min_periods=1)
        return getattr(r, medida)().reset_index(level=[0, 1], drop=True)

    for c in SENSORES:
        soma7, n7 = janela(c, 7, "sum"), janela(c, 7, "count")
        soma28, n28 = janela(c, 28, "sum"), janela(c, 28, "count")
        dia[f"{c}_7d"] = soma7 / n7.where(n7 > 0)
        antes = (soma28 - soma7) / (n28 - n7).where(n28 > n7)
        dia[f"{c}_tend"] = (dia[f"{c}_7d"] - antes).fillna(0)
    dia["pressao_dp"] = janela("pressao", 7, "std")
    dia["atraso_ciclo_dp"] = janela("atraso_ciclo", 7, "std")
    dia["vibracao_max"] = janela("vibracao", 7, "max")
    por_maq = dia.groupby("id_maquina")
    for origem, novo in [("horas_uso", "horas_7d"), ("sem_leitura", "dias_sem_leitura")]:
        dia[novo] = por_maq[origem].rolling(7, min_periods=1).sum().reset_index(level=0, drop=True)

    # cada segunda-feira usa o que se sabia até o domingo
    dia["segunda"] = dia["data"] + pd.Timedelta(days=1)
    sem = dia[dia["segunda"].isin(segundas)].copy()
    sem["dias_desde_manut"] = (sem["segunda"] - sem["conhecida"]).dt.days
    sem = sem.merge(maquinas, on="id_maquina")
    sem["idade"] = sem["segunda"].dt.year - sem["ano_fabricacao"]

    q = ords[ords["tipo"] == "quebra"]
    par = sem[["id_maquina", "segunda"]].merge(q, on="id_maquina")
    ate7 = par["data_ocorrencia"].between(par["segunda"], par["segunda"] + pd.Timedelta(days=6))
    parada = (par["data_ocorrencia"] < par["segunda"]) & (par["data_conclusao"] >= par["segunda"])
    hist = (par["data_registro"] < par["segunda"]) & \
        (par["data_ocorrencia"] >= par["segunda"] - pd.Timedelta(days=180))
    chave = ["id_maquina", "segunda"]
    for nome, filtro in [("quebra_7d", ate7), ("parada", parada), ("quebras_180d", hist)]:
        sem = sem.merge(par[filtro].groupby(chave).size().rename(nome).reset_index(),
                        on=chave, how="left")
        sem[nome] = sem[nome].fillna(0).astype(int)
    sem = sem[sem["parada"] == 0].copy()
    sem["quebra_7d"] = sem["quebra_7d"].clip(upper=1)
    return sem.sort_values(chave[::-1], ignore_index=True)


CADASTRO = ["idade"]
NIVEL = [f"{c}_7d" for c in SENSORES]
TENDENCIA = [f"{c}_tend" for c in SENSORES]
OUTRAS = ["pressao_dp", "atraso_ciclo_dp", "vibracao_max", "horas_7d", "horas_desde_manut",
          "dias_desde_manut", "quebras_180d", "dias_sem_leitura"]
NUMERICAS = CADASTRO + NIVEL + TENDENCIA + OUTRAS


def custo(y, alerta):
    y, alerta = np.asarray(y).astype(bool), np.asarray(alerta).astype(bool)
    return int(INSPECAO * alerta.sum() + REPARO * (alerta & y).sum() + QUEBRA * (~alerta & y).sum())


def base(semente):
    maquinas, leituras, ordens, gabarito, reciclado = gerador.gera(semente, monitoramento=False)
    corte = leituras["data"] <= gerador.FIM_CAPITULO
    lei, ords = limpa(leituras[corte], ordens[ordens["data_ocorrencia"] <= gerador.FIM_CAPITULO])
    sem = tabela_semanal(maquinas, lei, ords, pd.date_range("2023-01-02", "2024-06-24", freq="W-MON"))
    return sem, lei, ords, gabarito


def rodada(semente):
    warnings.filterwarnings("ignore")
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    sem, _, _, gab = base(semente)
    p = {k: sem[sem["segunda"].between(*v)] for k, v in PERIODOS.items()}
    tr, va, te = p["treino"], p["validacao"], p["teste"]
    r = {"semente": semente, "taxa": sem["quebra_7d"].mean(),
         "graduais": (gab.loc[gab["data_ocorrencia"].between("2023-01-01", "2024-06-30"),
                              "natureza"] == "gradual").mean(),
         "quebras_teste": int(te["quebra_7d"].sum()),
         "maior_auc_isolada": max(max(a, 1 - a) for a in (
             roc_auc_score(tr["quebra_7d"], tr[c].fillna(tr[c].median())) for c in NUMERICAS))}
    limiares = np.round(np.arange(0.01, 0.51, 0.01), 2)

    def pipe(modelo, colunas):
        prep = ColumnTransformer([
            ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), colunas),
            ("cat", OneHotEncoder(drop="first"), ["porte"])])
        return make_pipeline(prep, modelo)

    modelos = {
        "Regressão Logística": LogisticRegression(max_iter=2000),
        "Random Forest": RandomForestClassifier(300, min_samples_leaf=5, random_state=42),
        "KNN": KNeighborsClassifier(25),
        "Rede Neural": MLPClassifier((16,), alpha=1.0, max_iter=500, random_state=42)}
    nunca = custo(te["quebra_7d"], np.zeros(len(te)))
    escolhas = {}
    for nome, m in modelos.items():
        m = pipe(m, NUMERICAS).fit(tr, tr["quebra_7d"])
        pv = m.predict_proba(va)[:, 1]
        t = limiares[np.argmin([custo(va["quebra_7d"], pv >= x) for x in limiares])]
        m = m.fit(pd.concat([tr, va]), pd.concat([tr, va])["quebra_7d"])
        pt = m.predict_proba(te)[:, 1]
        r[f"auc|{nome}"] = roc_auc_score(te["quebra_7d"], pt)
        r[f"ap|{nome}"] = average_precision_score(te["quebra_7d"], pt)
        r[f"custo|{nome}"] = custo(te["quebra_7d"], pt >= t) / nunca
    # regra: alerta se a vibração ou o atraso do ciclo passarem de um limite
    tv = pd.concat([tr, va])
    grade = [(a, b) for a in np.append(np.quantile(tv["vibracao_7d"].dropna(), np.arange(0.70, 0.99, 0.02)), 99)
             for b in np.append(np.quantile(tv["atraso_ciclo_7d"].dropna(), np.arange(0.70, 0.99, 0.02)), 99)]
    regra = lambda d, a, b: (d["vibracao_7d"] >= a) | (d["atraso_ciclo_7d"] >= b)  # noqa: E731
    a, b = min(grade, key=lambda g: custo(tv["quebra_7d"], regra(tv, *g)))
    r["custo|Regra de dois limites"] = custo(te["quebra_7d"], regra(te, a, b)) / nunca
    lim = min(range(20, 130, 5), key=lambda x: custo(tv["quebra_7d"], tv["dias_desde_manut"] >= x))
    r["custo|Calendário"] = custo(te["quebra_7d"], te["dias_desde_manut"] >= lim) / nunca
    r["custo|Inspecionar tudo"] = custo(te["quebra_7d"], np.ones(len(te))) / nunca
    return r


def figuras(res):
    """Figuras do relatório: as três primeiras descrevem a base do capítulo; a última, as sementes."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sys.path.insert(0, str(RAIZ / "estilo"))
    import estilo_livro  # noqa: F401
    pasta = RAIZ / "relatorios" / "figuras"
    pasta.mkdir(exist_ok=True)

    def salva(nome):
        plt.tight_layout()
        plt.savefig(pasta / f"manutencao_{nome}.png", dpi=130)
        plt.close()

    sem, lei, ords, gab = base(gerador.SEMENTE)

    # 1. desvio dos sensores antes da quebra, por natureza
    nomes = {"temp_oleo": "Temperatura do óleo (°C)", "pressao": "Pressão (bar)",
             "atraso_ciclo": "Atraso do ciclo (p.p.)", "vibracao": "Vibração (mm/s)"}
    g = gab[gab["data_ocorrencia"] >= "2023-02-01"].reset_index(names="id")
    j = g.merge(lei, on="id_maquina")
    j["dias"] = (j["data_ocorrencia"] - j["data"]).dt.days
    j = j[j["dias"].between(1, 60)]
    normal = j[j["dias"] > 40].groupby("id")[SENSORES].mean()
    d = j[SENSORES] - normal.reindex(j["id"]).to_numpy()
    d["semana"], d["natureza"] = -((j["dias"] - 1) // 7 + 1), j["natureza"]
    perfil = d[d["semana"] >= -8].groupby(["natureza", "semana"])[SENSORES].mean()
    fig, axes = plt.subplots(2, 2, figsize=(9, 5.5), sharex=True)
    for ax, s in zip(axes.ravel(), SENSORES):
        for nat in ["gradual", "súbita"]:
            ax.plot(perfil.loc[nat].index, perfil.loc[nat][s], marker="o", label=nat)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(nomes[s])
    axes[0, 0].legend(title="")
    for ax in axes[1]:
        ax.set_xlabel("Semanas até a quebra")
    salva("sinais")

    # 2. quebras por máquina
    q = ords[(ords["tipo"] == "quebra") & (ords["data_ocorrencia"] >= "2023-01-01")]
    n = q.groupby("id_maquina").size().reindex(lei["id_maquina"].unique(), fill_value=0)
    cont = n.value_counts().sort_index()
    plt.figure(figsize=(8, 4))
    plt.bar(cont.index, cont)
    plt.grid(axis="x", visible=False)
    plt.xlabel("Quebras da máquina em 18 meses")
    plt.ylabel("Número de máquinas")
    salva("quebras_por_maquina")

    # 3. taxa por dias desde a manutenção
    faixa = pd.cut(sem["dias_desde_manut"], [0, 15, 30, 45, 60, 75, 130],
                   labels=["1–15", "16–30", "31–45", "46–60", "61–75", "76 ou +"])
    t = 100 * sem.groupby(faixa, observed=True)["quebra_7d"].mean()
    plt.figure(figsize=(8, 4))
    plt.bar(t.index.astype(str), t)
    plt.axhline(100 * sem["quebra_7d"].mean(), color="C1", linestyle="--")
    plt.grid(axis="x", visible=False)
    plt.xlabel("Dias desde a última manutenção")
    plt.ylabel("% com quebra em 7 dias")
    salva("dias_desde_manutencao")

    # 4. economia nas sementes; o ponto cheio é a base do capítulo
    ordem = ["Calendário", "Regra de dois limites", "KNN", "Random Forest",
             "Regressão Logística", "Rede Neural"]
    plt.figure(figsize=(9, 4.5))
    for i, nome in enumerate(ordem):
        eco = 100 * (1 - res[f"custo|{nome}"])
        livro = res["semente"] == gerador.SEMENTE
        plt.scatter(eco[~livro], np.full((~livro).sum(), i), color="C0", alpha=0.35,
                    label="Outras sementes" if i == 0 else None)
        plt.scatter(eco[livro], [i], color="C1", s=70, zorder=3,
                    label="Base do capítulo" if i == 0 else None)
        plt.plot([eco.mean()] * 2, [i - 0.3, i + 0.3], color="black", label="Média" if i == 0 else None)
    plt.axvline(0, color="black", linewidth=0.8)
    plt.yticks(range(len(ordem)), ordem)
    plt.xlabel("Economia no teste em relação a nunca inspecionar (%)")
    plt.legend(title="", loc="upper left", bbox_to_anchor=(1, 1))
    salva("sementes")


if __name__ == "__main__":
    arquivo = RAIZ / "relatorios" / "dados_manutencao_sementes.csv"
    if sys.argv[1:] == ["figuras"]:
        figuras(pd.read_csv(arquivo))
        sys.exit()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    sementes = [gerador.SEMENTE] + list(range(1, n))
    with ProcessPoolExecutor(4) as ex:
        res = pd.DataFrame(list(ex.map(rodada, sementes)))
    res.to_csv(arquivo, index=False, float_format="%.4f")
    figuras(res)
    print(res.set_index("semente").T.round(3).to_string())
    print(res.drop(columns="semente").describe().T[["mean", "min", "max"]].round(3).to_string())
