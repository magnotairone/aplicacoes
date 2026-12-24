"""Baixa e prepara os dados do capítulo de análise descritiva (voos nos
aeroportos de São Paulo em 2025).

Fontes:

- Voo Regular Ativo (VRA), da Agência Nacional de Aviação Civil (ANAC): um
  registro por etapa de voo regular, com horários previstos e realizados.
  https://siros.anac.gov.br/siros/registros/diversos/vra/
- Observações meteorológicas de aeródromo (METAR) dos três aeroportos, obtidas
  no arquivo do Iowa Environmental Mesonet (IEM), da Iowa State University.
  https://mesonet.agron.iastate.edu/request/download.phtml
- Coordenadas e nomes dos aeroportos, da base OurAirports (domínio público).
  https://github.com/davidmegginson/ourairports-data

São mantidos os voos de passageiros (linhas nacionais e internacionais) com
horário previsto que partem de ou chegam a Guarulhos (SBGR), Congonhas (SBSP)
ou Viracopos (SBKP). Ficam de fora os voos cargueiros e os voos sem horário
previsto (extras e não regulares). Os horários do VRA estão no horário de
Brasília, e os do METAR foram pedidos no mesmo fuso.

Arquivos gravados em data/:

- voos_sp_2025.csv.gz     um registro por voo (compactado);
- companhias_sp_2025.csv  nome de cada companhia aérea;
- aeroportos_sp_2025.csv  nome, local e coordenadas de cada aeroporto;
- clima_sp_2025.csv       condições do tempo, hora a hora, nos três aeroportos.

Uso, a partir da raiz do projeto:

    python scripts/baixa_dados_voos_sp.py

Os arquivos mensais do VRA (cerca de 30 MB cada) ficam guardados em
scripts/.cache_voos/, para não serem baixados de novo.
"""

import io
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ANO = 2025
AEROPORTOS_SP = {"SBGR": "GRU", "SBSP": "CGH", "SBKP": "VCP"}
RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "data"
CACHE = Path(__file__).resolve().parent / ".cache_voos"

URL_VRA = "https://siros.anac.gov.br/siros/registros/diversos/vra/{ano}/VRA_{ano}_{mes:02d}.csv"
URL_METAR = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
URL_AEROPORTOS = "https://davidmegginson.github.io/ourairports-data/airports.csv"

COLUNAS_VRA = {
    "Sigla ICAO Empresa Aérea": "companhia",
    "Empresa Aérea": "nome_companhia",
    "Número Voo": "voo",
    "Código DI": "codigo_di",
    "Código Tipo Linha": "tipo_linha",
    "Modelo Equipamento": "aeronave",
    "Número de Assentos": "assentos",
    "Sigla ICAO Aeroporto Origem": "origem",
    "Partida Prevista": "partida_prevista",
    "Partida Real": "partida_real",
    "Sigla ICAO Aeroporto Destino": "destino",
    "Chegada Prevista": "chegada_prevista",
    "Chegada Real": "chegada_real",
    "Situação Voo": "situacao",
}


def baixa(url, tentativas=4, timeout=300):
    """Baixa uma URL e devolve o conteúdo em bytes, com novas tentativas."""
    pedido = urllib.request.Request(url, headers={"User-Agent": "livro-aplicacoes-ds"})
    for tentativa in range(1, tentativas + 1):
        try:
            with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
                return resposta.read()
        except Exception as erro:  # noqa: BLE001 - qualquer falha de rede: tenta de novo
            if tentativa == tentativas:
                raise
            print(f"  falhou ({erro}); tentando de novo...")
            time.sleep(10 * tentativa)


def le_vra_mes(mes):
    """Lê um mês do VRA, do cache ou da ANAC, e devolve só os voos de interesse."""
    CACHE.mkdir(exist_ok=True)
    arquivo = CACHE / f"VRA_{ANO}_{mes:02d}.csv"
    if not arquivo.exists():
        print(f"Baixando o VRA de {mes:02d}/{ANO}...")
        arquivo.write_bytes(baixa(URL_VRA.format(ano=ANO, mes=mes)))
    vra = pd.read_csv(arquivo, sep=";", dtype=str, encoding="utf-8")
    vra = vra.rename(columns=COLUNAS_VRA)[list(COLUNAS_VRA.values())]

    sp = vra["origem"].isin(AEROPORTOS_SP) | vra["destino"].isin(AEROPORTOS_SP)
    # linhas nacionais e internacionais de passageiros; os cargueiros que voam
    # nessas linhas aparecem com zero assentos
    passageiros = vra["tipo_linha"].isin(["N", "I"]) & pd.to_numeric(vra["assentos"], errors="coerce").gt(0)
    previsto = vra["partida_prevista"].notna()
    return vra[sp & passageiros & previsto]


def prepara_voos(vra, aeroportos):
    voos = vra.copy()
    for col in ["partida_prevista", "partida_real", "chegada_prevista", "chegada_real"]:
        voos[col] = pd.to_datetime(voos[col], format="%d/%m/%Y %H:%M")

    # os voos de 31/12/2024 que chegam em 2025 aparecem no arquivo de janeiro
    voos = voos[voos["partida_prevista"].dt.year == ANO]
    # poucos voos aparecem repetidos, com a mesma companhia, número e horário
    voos = voos.drop_duplicates(["companhia", "voo", "partida_prevista"])

    voos["cancelado"] = voos["situacao"].eq("CANCELADO")
    voos["internacional"] = voos["tipo_linha"].eq("I")
    voos["atraso_partida"] = (voos["partida_real"] - voos["partida_prevista"]).dt.total_seconds() / 60
    voos["atraso_chegada"] = (voos["chegada_real"] - voos["chegada_prevista"]).dt.total_seconds() / 60
    voos["tempo_voo"] = (voos["chegada_real"] - voos["partida_real"]).dt.total_seconds() / 60
    voos["assentos"] = pd.to_numeric(voos["assentos"], errors="coerce").astype("Int64")

    # distância em linha reta (ortodrômica) entre os aeroportos, em quilômetros
    coord = aeroportos.set_index("icao")[["latitude", "longitude"]]
    o = coord.reindex(voos["origem"]).to_numpy()
    d = coord.reindex(voos["destino"]).to_numpy()
    lat1, lon1, lat2, lon2 = map(np.radians, [o[:, 0], o[:, 1], d[:, 0], d[:, 1]])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    voos["distancia"] = np.round(6371 * 2 * np.arcsin(np.sqrt(a)))
    voos["distancia"] = voos["distancia"].astype("Int64")

    p = voos["partida_prevista"]
    voos["ano"], voos["mes"], voos["dia"] = p.dt.year, p.dt.month, p.dt.day
    voos["hora"], voos["minuto"] = p.dt.hour, p.dt.minute

    for col in ["atraso_partida", "atraso_chegada", "tempo_voo"]:
        voos[col] = voos[col].round().astype("Int64")
    for col in ["partida_prevista", "partida_real", "chegada_prevista", "chegada_real"]:
        voos[col] = voos[col].dt.strftime("%Y-%m-%d %H:%M")

    colunas = ["ano", "mes", "dia", "hora", "minuto", "companhia", "voo", "origem", "destino",
               "internacional", "partida_prevista", "partida_real", "atraso_partida",
               "chegada_prevista", "chegada_real", "atraso_chegada", "tempo_voo", "distancia",
               "aeronave", "assentos", "cancelado"]
    return voos[colunas].sort_values(["partida_prevista", "origem", "companhia", "voo"])


# nomes pelos quais as companhias mais frequentes são conhecidas; o VRA traz a razão social
NOMES_CURTOS = {
    "TAM": "LATAM Brasil", "AZU": "Azul", "GLO": "GOL", "ACN": "Azul Conecta",
    "PTB": "Voepass", "LAN": "LATAM Airlines", "LAP": "LATAM Paraguai", "ARE": "LATAM Colômbia",
    "CMP": "Copa", "AAL": "American", "AVA": "Avianca", "UAL": "United",
    "ARG": "Aerolíneas Argentinas", "THY": "Turkish", "TAP": "TAP", "DAL": "Delta",
    "ACA": "Air Canada", "QTR": "Qatar", "AFR": "Air France", "IBE": "Iberia",
    "ETH": "Ethiopian", "BOV": "BoA", "SKU": "Sky Airline", "ITY": "ITA Airways",
    "SWR": "Swiss", "DLH": "Lufthansa", "BAW": "British Airways", "DWI": "Arajet",
    "UAE": "Emirates", "KLM": "KLM", "AEA": "Air Europa", "FBZ": "Flybondi",
    "AMX": "Aeroméxico", "SAA": "South African", "RAM": "Royal Air Maroc",
    "DTA": "TAAG", "CCA": "Air China", "AZP": "Paranair", "JAT": "JetSMART Chile",
    "JAP": "JetSMART Peru", "JES": "JetSMART Argentina", "LPE": "LATAM Peru",
    "SKX": "Sky Airline Peru", "SRU": "Star Peru", "ICE": "Icelandair", "ANS": "Andes",
    "SID": "Sideral", "PLS": "Placar", "AEB": "Avion Express Brasil", "AJB": "American Jet",
    "AXY": "Air X Charter", "BUY": "Freedom II", "CKS": "Kalitta Air", "CXB": "Comlux",
    "ETR": "Estelar", "EUS": "Eurus Aviation", "GJW": "Global Jet", "HFM": "Hi Fly",
    "OAE": "Omni Air", "RER": "Regair", "USY": "USC",
}


def prepara_companhias(vra):
    nomes = (vra.groupby("companhia")["nome_companhia"]
             .agg(lambda s: s.value_counts().index[0]).reset_index()
             .rename(columns={"nome_companhia": "razao_social"}))
    nomes["nome"] = nomes["companhia"].map(NOMES_CURTOS).fillna(nomes["razao_social"].str.title())
    return nomes[["companhia", "nome", "razao_social"]].sort_values("companhia")


def baixa_aeroportos():
    print("Baixando a base de aeroportos do OurAirports...")
    base = pd.read_csv(io.BytesIO(baixa(URL_AEROPORTOS)), dtype=str, keep_default_na=False)
    base = base.rename(columns={"latitude_deg": "latitude", "longitude_deg": "longitude"})
    # o código ICAO está em icao_code; quando falta, gps_code costuma trazê-lo
    base["icao"] = base["icao_code"].where(base["icao_code"] != "", base["gps_code"])
    base = base[base["icao"] != ""].drop_duplicates("icao")
    base["latitude"] = pd.to_numeric(base["latitude"])
    base["longitude"] = pd.to_numeric(base["longitude"])
    return base[["icao", "iata_code", "name", "municipality", "iso_region", "iso_country",
                 "latitude", "longitude"]].rename(columns={
        "iata_code": "iata", "name": "nome", "municipality": "cidade",
        "iso_region": "regiao", "iso_country": "pais"})


def baixa_clima():
    """METAR de rotina (de hora em hora) dos três aeroportos, no horário de Brasília."""
    print("Baixando o METAR dos três aeroportos...")
    parametros = [("station", s) for s in AEROPORTOS_SP] + [
        ("data", d) for d in ["tmpc", "dwpc", "relh", "drct", "sknt", "gust", "vsby", "wxcodes"]
    ] + [
        ("year1", ANO), ("month1", 1), ("day1", 1),
        ("year2", ANO + 1), ("month2", 1), ("day2", 1),
        ("tz", "America/Sao_Paulo"), ("format", "onlycomma"), ("latlon", "no"),
        ("elev", "no"), ("missing", "empty"), ("trace", "empty"), ("direct", "no"),
        ("report_type", 3),
    ]
    url = URL_METAR + "?" + urllib.parse.urlencode(parametros)
    CACHE.mkdir(exist_ok=True)
    arquivo = CACHE / f"metar_{ANO}.csv"
    if not arquivo.exists():
        arquivo.write_bytes(baixa(url, timeout=600))
    metar = pd.read_csv(arquivo, dtype={"wxcodes": str})

    metar["data_hora"] = pd.to_datetime(metar["valid"]).dt.floor("h")
    metar = metar.sort_values("valid").drop_duplicates(["station", "data_hora"], keep="first")
    fenomenos = metar["wxcodes"].fillna("")

    clima = pd.DataFrame({
        "aeroporto": metar["station"],
        "data_hora": metar["data_hora"].dt.strftime("%Y-%m-%d %H:%M"),
        "temperatura": metar["tmpc"],                          # °C
        "ponto_orvalho": metar["dwpc"],                        # °C
        "umidade": metar["relh"].round(),                      # %
        "direcao_vento": metar["drct"],                        # graus
        "vento": (metar["sknt"] * 1.852).round(),              # nós -> km/h
        "rajada": (metar["gust"] * 1.852).round(),             # nós -> km/h
        "visibilidade": (metar["vsby"] * 1.609344).round(1),   # milhas -> km
        "fenomenos": fenomenos,
        # chuva, chuvisco ou pancada; trovoada; nevoeiro ou névoa
        "chuva": fenomenos.str.contains("RA|DZ"),
        "trovoada": fenomenos.str.contains("TS"),
        "nevoeiro": fenomenos.str.contains("FG|BR"),
    })
    for col in ["umidade", "direcao_vento", "vento", "rajada"]:
        clima[col] = clima[col].astype("Int64")
    return clima.sort_values(["aeroporto", "data_hora"])


def main():
    DADOS.mkdir(exist_ok=True)
    aeroportos_base = baixa_aeroportos()

    vra = pd.concat([le_vra_mes(m) for m in range(1, 13)], ignore_index=True)
    voos = prepara_voos(vra, aeroportos_base)
    # compactado: o arquivo descompactado passa de 70 MB; o read_csv lê o .gz direto
    voos.to_csv(DADOS / f"voos_sp_{ANO}.csv.gz", index=False, compression="gzip")
    print(f"{len(voos)} voos gravados ({voos['origem'].isin(AEROPORTOS_SP).sum()} partidas de SP)")

    companhias = prepara_companhias(vra)
    companhias = companhias[companhias["companhia"].isin(voos["companhia"])]
    companhias.to_csv(DADOS / f"companhias_sp_{ANO}.csv", index=False)

    usados = set(voos["origem"]) | set(voos["destino"])
    aeroportos = aeroportos_base[aeroportos_base["icao"].isin(usados)].sort_values("icao")
    faltando = sorted(usados - set(aeroportos["icao"]))
    aeroportos.to_csv(DADOS / f"aeroportos_sp_{ANO}.csv", index=False)
    print(f"{len(aeroportos)} aeroportos gravados; sem coordenadas: {faltando or 'nenhum'}")

    clima = baixa_clima()
    clima.to_csv(DADOS / f"clima_sp_{ANO}.csv", index=False)
    print(f"{len(clima)} registros de clima gravados")


if __name__ == "__main__":
    main()
