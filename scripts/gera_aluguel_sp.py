"""Gera a base simulada de aluguel de apartamentos em São Paulo.

São cinco tabelas, gravadas em `data/`, como se fossem extraídas do sistema de
uma plataforma de anúncios em 31/12/2025:

- `aluguel_imoveis.csv`: uma linha por apartamento, com suas características;
- `aluguel_anuncios.csv`: uma linha por publicação de um imóvel (datas de
  entrada e saída, preço inicial, condomínio, IPTU e situação);
- `aluguel_historico_precos.csv`: uma linha por mudança de preço de um anúncio;
- `aluguel_contratos.csv`: uma linha por anúncio que terminou em aluguel, com o
  valor fechado;
- `aluguel_distritos.csv`: zona, distância ao centro e renda média do distrito.

E um gabarito, `aluguel_gabarito.csv`, com o que não se observa na prática: o
valor de mercado de cada anúncio e os valores que foram apagados ou estragados.
Ele serve para conferir os tratamentos, e nunca para treinar um modelo.

Como os dados nascem:

1. cada imóvel tem um valor de mercado, que depende das características, da
   localização, do mês e de uma parte não registrada (reforma, vista, barulho);
2. o proprietário anuncia por um preço em torno desse valor, em geral acima;
3. semana a semana, o imóvel pode ser alugado (quanto mais caro em relação ao
   mercado, menor a chance), ter o preço alterado ou sair do ar;
4. o desconto no fechamento cresce com o excesso de preço e com o tempo no ar;
5. por fim, a base "limpa" recebe os problemas de registro (`estraga`).

Calibração. As relações entre área, quartos, vagas, distrito e preço e a
posição dos distritos partem dos anúncios de abril de 2019
(`sao-paulo-properties-april-2019.csv`); nenhum anúncio dela é copiado. O nível
e a evolução dos preços seguem o Índice FipeZAP de locação residencial para a
cidade: R$ 57,59/m² em dezembro de 2024, com altas de 11,51% em 2024 e de 7,98%
em 2025. O desconto médio, perto de 3%, segue o Índice de Aluguel QuintoAndar
Imovelweb. O restante (tempo no ar, retiradas, renda dos distritos, taxas de
preenchimento) é hipótese da simulação, e não medida do mercado.

Uso, a partir da raiz do projeto:

    python scripts/gera_aluguel_sp.py
"""

from pathlib import Path
import unicodedata

import numpy as np
import pandas as pd

SEMENTE = 2026
N_IMOVEIS = 12_000
INICIO = pd.Timestamp("2024-01-01")
EXTRACAO = pd.Timestamp("2025-12-31")
ALTA_ANUAL = {2024: 0.1151, 2025: 0.0798}
PRECO_M2_DEZ24 = 57.59
PASTA = Path(__file__).resolve().parents[1] / "data"
CENTRO = (-23.5505, -46.6333)     # Praça da Sé

# distrito: (zona, latitude, longitude, raio aproximado em km, efeito no log do preço, peso)
DISTRITOS = {
    "Água Rasa": ("Leste", -23.5626, -46.5698, 0.9, -0.04, 60),
    "Alto de Pinheiros": ("Oeste", -23.5457, -46.7133, 0.9, 0.43, 90),
    "Aricanduva": ("Leste", -23.5738, -46.5156, 0.9, -0.27, 45),
    "Artur Alvim": ("Leste", -23.5462, -46.4841, 0.8, -0.46, 60),
    "Barra Funda": ("Oeste", -23.5236, -46.6698, 0.8, 0.27, 120),
    "Bela Vista": ("Centro", -23.5610, -46.6482, 0.6, 0.30, 220),
    "Belém": ("Leste", -23.5387, -46.5940, 0.8, -0.09, 100),
    "Bom Retiro": ("Centro", -23.5263, -46.6391, 0.6, -0.07, 70),
    "Brasilândia": ("Norte", -23.4699, -46.6897, 1.0, -0.43, 40),
    "Brás": ("Centro", -23.5465, -46.6183, 0.6, -0.03, 130),
    "Butantã": ("Oeste", -23.5722, -46.7190, 1.1, 0.05, 140),
    "Cachoeirinha": ("Norte", -23.4697, -46.6596, 1.0, -0.39, 50),
    "Cambuci": ("Centro", -23.5672, -46.6200, 0.6, 0.04, 130),
    "Campo Belo": ("Sul", -23.6229, -46.6731, 0.9, 0.37, 160),
    "Campo Grande": ("Sul", -23.6694, -46.6878, 1.1, -0.09, 130),
    "Campo Limpo": ("Sul", -23.6340, -46.7614, 1.1, -0.39, 100),
    "Cangaíba": ("Leste", -23.5064, -46.5268, 1.1, -0.35, 45),
    "Capão Redondo": ("Sul", -23.6641, -46.7673, 1.0, -0.40, 80),
    "Carrão": ("Leste", -23.5526, -46.5371, 0.9, -0.20, 90),
    "Casa Verde": ("Norte", -23.5096, -46.6579, 0.8, -0.10, 85),
    "Cidade Ademar": ("Sul", -23.6671, -46.6660, 1.0, -0.31, 60),
    "Cidade Dutra": ("Sul", -23.7146, -46.7027, 1.2, -0.36, 45),
    "Cidade Líder": ("Leste", -23.5602, -46.4785, 1.0, -0.45, 50),
    "Cidade Tiradentes": ("Leste", -23.5848, -46.4008, 1.1, -0.53, 35),
    "Consolação": ("Centro", -23.5517, -46.6540, 0.6, 0.50, 190),
    "Cursino": ("Sul", -23.6207, -46.6207, 1.0, -0.06, 80),
    "Ermelino Matarazzo": ("Leste", -23.4936, -46.4775, 0.9, -0.38, 40),
    "Freguesia do Ó": ("Norte", -23.4940, -46.6992, 1.0, -0.26, 95),
    "Ipiranga": ("Sul", -23.5882, -46.6057, 1.1, 0.06, 180),
    "Itaim Bibi": ("Oeste", -23.5920, -46.6800, 1.0, 0.74, 330),
    "Itaquera": ("Leste", -23.5384, -46.4516, 1.1, -0.40, 90),
    "Jabaquara": ("Sul", -23.6477, -46.6428, 1.1, -0.12, 140),
    "Jaçanã": ("Norte", -23.4636, -46.5835, 0.8, -0.45, 35),
    "Jaguaré": ("Oeste", -23.5499, -46.7472, 0.8, -0.10, 90),
    "Jaraguá": ("Norte", -23.4560, -46.7390, 1.1, -0.36, 50),
    "Jardim Paulista": ("Oeste", -23.5677, -46.6589, 0.8, 0.56, 300),
    "José Bonifácio": ("Leste", -23.5474, -46.4376, 0.9, -0.52, 40),
    "Lapa": ("Oeste", -23.5250, -46.7030, 1.0, 0.13, 150),
    "Liberdade": ("Centro", -23.5640, -46.6351, 0.6, 0.12, 160),
    "Limão": ("Norte", -23.5005, -46.6768, 0.8, -0.20, 75),
    "Mandaqui": ("Norte", -23.4731, -46.6362, 1.0, -0.28, 70),
    "Moema": ("Sul", -23.6030, -46.6636, 0.9, 0.51, 270),
    "Mooca": ("Leste", -23.5609, -46.5973, 0.9, -0.02, 200),
    "Morumbi": ("Oeste", -23.5990, -46.7140, 1.0, -0.02, 130),
    "Pari": ("Centro", -23.5272, -46.6175, 0.5, -0.12, 30),
    "Penha": ("Leste", -23.5237, -46.5423, 0.9, -0.27, 100),
    "Perdizes": ("Oeste", -23.5360, -46.6777, 0.8, 0.26, 230),
    "Pinheiros": ("Oeste", -23.5614, -46.6885, 0.9, 0.59, 330),
    "Pirituba": ("Norte", -23.4900, -46.7251, 1.2, -0.24, 100),
    "Raposo Tavares": ("Oeste", -23.5924, -46.7856, 1.0, -0.30, 40),
    "República": ("Centro", -23.5430, -46.6440, 0.4, 0.15, 220),
    "Rio Pequeno": ("Oeste", -23.5670, -46.7535, 0.9, -0.17, 80),
    "Sacomã": ("Sul", -23.6192, -46.6004, 1.1, -0.14, 110),
    "Santa Cecília": ("Centro", -23.5369, -46.6560, 0.6, 0.25, 190),
    "Santana": ("Norte", -23.4960, -46.6283, 1.0, -0.12, 150),
    "Santo Amaro": ("Sul", -23.6435, -46.7006, 1.1, 0.20, 190),
    "São Lucas": ("Leste", -23.5892, -46.5404, 1.0, -0.29, 80),
    "São Mateus": ("Leste", -23.5974, -46.4759, 1.0, -0.47, 45),
    "São Miguel": ("Leste", -23.5011, -46.4408, 0.9, -0.45, 40),
    "Sapopemba": ("Leste", -23.6056, -46.5095, 1.0, -0.40, 45),
    "Saúde": ("Sul", -23.6158, -46.6370, 1.0, 0.14, 240),
    "Sé": ("Centro", -23.5477, -46.6314, 0.4, -0.08, 60),
    "Socorro": ("Sul", -23.6802, -46.7091, 0.9, -0.14, 50),
    "Tatuapé": ("Leste", -23.5394, -46.5676, 1.0, -0.02, 210),
    "Tremembé": ("Norte", -23.4570, -46.6120, 0.9, -0.33, 40),
    "Tucuruvi": ("Norte", -23.4772, -46.6061, 0.9, -0.18, 95),
    "Vila Andrade": ("Sul", -23.6289, -46.7368, 0.9, -0.15, 210),
    "Vila Curuçá": ("Leste", -23.5100, -46.4157, 0.9, -0.50, 30),
    "Vila Formosa": ("Leste", -23.5667, -46.5439, 0.8, -0.18, 80),
    "Vila Guilherme": ("Norte", -23.5110, -46.6041, 0.8, -0.14, 60),
    "Vila Jacuí": ("Leste", -23.5054, -46.4534, 0.8, -0.45, 35),
    "Vila Leopoldina": ("Oeste", -23.5284, -46.7315, 0.8, 0.23, 150),
    "Vila Maria": ("Norte", -23.5140, -46.5867, 0.9, -0.30, 50),
    "Vila Mariana": ("Sul", -23.5864, -46.6367, 0.9, 0.34, 330),
    "Vila Matilde": ("Leste", -23.5387, -46.5237, 0.9, -0.28, 70),
    "Vila Prudente": ("Leste", -23.5901, -46.5785, 1.0, -0.12, 140),
    "Vila Sônia": ("Oeste", -23.5990, -46.7338, 0.9, -0.12, 120),
}

# imobiliária: (participação, tendência a pedir acima do mercado, proporção de
# anúncios sem condomínio, como a falta é registrada: 0, vazio)
IMOBILIARIAS = {
    "IM01": (0.18, 0.00, 0.01, "vazio"),
    "IM02": (0.14, 0.01, 0.02, "vazio"),
    "IM03": (0.12, 0.02, 0.30, "zero"),
    "IM04": (0.11, -0.01, 0.03, "vazio"),
    "IM05": (0.09, 0.00, 0.02, "vazio"),
    "IM06": (0.09, 0.04, 0.22, "vazio"),
    "IM07": (0.08, 0.00, 0.04, "zero"),
    "IM08": (0.06, -0.02, 0.02, "vazio"),
    "IM09": (0.05, 0.03, 0.35, "zero"),
    "IM10": (0.04, 0.00, 0.03, "vazio"),
    "IM11": (0.02, 0.01, 0.05, "vazio"),
    "IM12": (0.02, 0.05, 0.10, "zero"),
}

# procura por mês, de janeiro a dezembro (pico no início do ano letivo)
PROCURA = [1.25, 1.20, 1.05, 0.95, 0.92, 0.92, 1.08, 1.00, 0.97, 0.95, 0.90, 0.80]


def tendencia(data):
    """Log do índice de preços desde INICIO, com alta constante em cada ano."""
    dias_2024 = min((data - INICIO).days, 366)
    dias_2025 = max((data - INICIO).days - 366, 0)
    return (np.log1p(ALTA_ANUAL[2024]) * dias_2024 / 366
            + np.log1p(ALTA_ANUAL[2025]) * dias_2025 / 365)


def arredonda_preco(x):
    """Preços de anúncio terminam em 0 ou 50; os altos, em centenas."""
    passo = 50 if x < 4_000 else 100 if x < 12_000 else 500
    return int(round(x / passo) * passo)


def distancia_km(lat, lon, lat0=CENTRO[0], lon0=CENTRO[1]):
    return np.hypot((lat - lat0) * 111, (lon - lon0) * 111 * np.cos(np.radians(lat0)))


# --------------------------------------------------------------------------
# Imóveis e valor de mercado
# --------------------------------------------------------------------------
def simula_posicoes(rng, lat0, lon0, raio):
    """Sorteia posições onde havia anúncios em 2019, deslocadas cerca de 300 m.

    Assim, os imóveis seguem as áreas de fato ocupadas por prédios, e não
    círculos em torno do centro do distrito.
    """
    antigos = pd.read_csv(PASTA / "sao-paulo-properties-april-2019.csv",
                          usecols=["Latitude", "Longitude"]).drop_duplicates().to_numpy()
    lat, lon = np.empty(len(lat0)), np.empty(len(lat0))
    for y, x, r in np.unique(np.column_stack([lat0, lon0, raio]), axis=0):
        quais = np.flatnonzero((lat0 == y) & (lon0 == x))
        perto = antigos[distancia_km(antigos[:, 0], antigos[:, 1], y, x) < 1.9 * r]
        escolha = perto[rng.integers(0, len(perto), len(quais))]
        lat[quais] = escolha[:, 0] + rng.normal(0, 0.3, len(quais)) / 111
        lon[quais] = escolha[:, 1] + rng.normal(0, 0.3, len(quais)) / 101.7
    return lat, lon


def simula_imoveis(rng):
    nomes = np.array(list(DISTRITOS))
    peso = np.array([DISTRITOS[d][5] for d in nomes], dtype=float)
    distrito = rng.choice(nomes, N_IMOVEIS, p=peso / peso.sum())
    zona, lat0, lon0, raio, efeito = (
        np.array([DISTRITOS[d][j] for d in distrito]) for j in range(5))
    efeito = 0.88 * efeito     # parte da diferença entre distritos em 2019 é ruído
    n = N_IMOVEIS

    lat, lon = simula_posicoes(rng, lat0, lon0, raio)

    # quartos: mais studios e um quarto no centro e nos distritos valorizados
    central = np.isin(zona, ["Centro"]).astype(float)
    pesos_q = np.column_stack([
        0.20 + 0.30 * central + 0.22 * np.clip(efeito, 0, None),
        np.full(n, 0.46),
        0.27 + 0.10 * np.clip(efeito, 0, None) - 0.12 * central,
        0.035 + 0.12 * np.clip(efeito, 0, None),
        0.002 + 0.008 * np.clip(efeito, 0, None),
    ])
    acum = np.cumsum(pesos_q / pesos_q.sum(1, keepdims=True), axis=1)
    quartos = 1 + (rng.random(n)[:, None] > acum[:, :4]).sum(1)

    mediana_area = np.array([0, 39, 60, 92, 170, 290])[quartos]
    dp_area = np.array([0, 0.26, 0.20, 0.28, 0.33, 0.35])[quartos]
    minimo = np.array([0, 20, 36, 55, 90, 150])[quartos]
    area = mediana_area * np.exp(0.22 * efeito + rng.normal(0, dp_area))
    area = np.maximum(area, minimo + rng.integers(0, 6, n)).clip(max=450).round().astype(int)

    # prédio
    ano = np.clip(np.where(rng.random(n) < 0.42, rng.normal(2015, 5, n),
                           rng.normal(1985, 13, n)), 1945, 2024).round().astype(int)
    novo = ano >= 2000
    elevador = rng.random(n) < np.clip(0.55 + 0.35 * novo + 0.30 * efeito, 0.10, 0.99)
    andares = np.where(elevador, rng.integers(6, 28, n), rng.integers(3, 5, n))
    andar = 1 + np.floor(rng.random(n) * andares).astype(int)
    piscina = elevador & (rng.random(n) < np.where(novo, 0.68, 0.17))

    # suítes, banheiros e vagas acompanham o tamanho e a idade do prédio
    folga = np.log(area / mediana_area)
    suites = np.where(
        quartos == 1, 0,
        rng.binomial(np.maximum(quartos - 1, 0),
                     np.clip(0.27 + 0.18 * novo + 0.45 * folga + 0.07 * (quartos - 2), 0.02, 0.97)))
    banheiros = np.clip(1 + suites + (rng.random(n) < np.clip(
        0.05 + 0.22 * (quartos - 1) + 0.4 * folga, 0.02, 0.95)), 1, quartos + 2)
    media_vagas = np.clip(0.50 + 0.0095 * area + 0.35 * novo - 0.55 * central
                          - 0.30 * (area < 35), 0.10, 5)
    vagas = np.clip(np.round(media_vagas + rng.normal(0, 0.42, n)), 0, 6).astype(int)
    mobiliado = rng.random(n) < np.clip(
        0.10 + 0.18 * (quartos == 1) + 0.12 * np.clip(efeito, 0, None), 0, 1)

    # parte do valor que a base não registra: vizinhança imediata e qualidade
    fase = rng.uniform(0, 2 * np.pi, 4)
    y, x = lat * 111, lon * 101.7
    vizinhanca = 0.035 * (np.sin(1.9 * x + fase[0]) + np.sin(1.7 * y + fase[1])
                          + np.sin(1.1 * (x + y) + fase[2]) + np.sin(1.3 * (x - y) + fase[3]))
    qualidade = rng.normal(0, 0.17, n)

    log_area = np.log(area / 65)
    log_valor = (
        efeito + (0.72 + 0.06 * efeito) * log_area
        + 0.075 * (vagas - 1) + 0.055 * suites + 0.02 * (banheiros - 1)
        + 0.17 * mobiliado + 0.09 * piscina + 0.05 * elevador
        - 0.0035 * (2024 - ano - 20) + 0.005 * np.minimum(andar, 20)
        + vizinhanca + qualidade
    )
    # prédios sem elevador e sem piscina podem não ter condomínio formal
    condominio = 11.8 * area ** 0.98 * np.exp(
        0.28 * efeito + 0.16 * piscina + 0.12 * elevador + 0.35 * qualidade
        + rng.normal(0, 0.24, n))
    sem_condominio = ~elevador & (rng.random(n) < 0.12)
    condominio = np.where(sem_condominio, 0, np.maximum(80, condominio)).round(-1).astype(int)

    # valor venal, base do IPTU: a prefeitura olha área, local e idade do prédio,
    # e não a reforma, a mobília ou a vista
    log_venal = (0.9 * efeito + 0.95 * log_area + 0.05 * elevador
                 - 0.006 * (2024 - ano - 20) + rng.normal(0, 0.28, n))

    ids = 100_000 + np.sort(rng.choice(80_000, n, replace=False))
    return pd.DataFrame(dict(
        id_imovel=ids, distrito=distrito, latitude=lat.round(6), longitude=lon.round(6),
        area=area, quartos=quartos, suites=suites, banheiros=banheiros, vagas=vagas,
        andar=andar, ano_construcao=ano, elevador=elevador.astype(int),
        piscina=piscina.astype(int), mobiliado=mobiliado.astype(int),
        _log_valor=log_valor, _log_venal=log_venal, _condominio=condominio))


def calibra_nivel(imoveis):
    """Ajusta o valor de mercado e o IPTU ao preço médio por m² do FipeZAP.

    O índice mede preços anunciados, que ficam em média 5% acima do valor.
    """
    alvo = PRECO_M2_DEZ24 / np.exp(0.05 + tendencia(pd.Timestamp("2024-12-15")))
    por_m2 = np.exp(imoveis["_log_valor"]) / imoveis["area"]
    nivel = np.log(alvo / por_m2.mean())
    imoveis["_log_valor"] += nivel
    iptu = 0.080 * np.exp(imoveis.pop("_log_venal") + nivel)
    # imóveis de menor valor venal são isentos: aqui, o zero é verdadeiro
    imoveis["_iptu"] = np.where(iptu < 95, 0, iptu).round().astype(int)


# --------------------------------------------------------------------------
# Vida de um anúncio
# --------------------------------------------------------------------------
def simula_anuncio(rng, log_valor, entrada, excesso):
    """Acompanha um anúncio semana a semana até alugar, sair do ar ou a extração."""
    preco = arredonda_preco(np.exp(log_valor + tendencia(entrada) + excesso))
    inicial, mudancas, ultima_mudanca = preco, [], 0
    for semana in range(200):
        dia = entrada + pd.Timedelta(days=7 * semana + int(rng.integers(1, 8)))
        if dia > EXTRACAO:
            break
        acima = np.log(preco) - log_valor - tendencia(dia)   # excesso atual de preço
        chance = min(0.115 * np.exp(-7 * acima) * PROCURA[dia.month - 1], 0.60)
        sorteio = rng.random()
        if sorteio < chance:
            desconto = 0.0
            if rng.random() < min(0.30 + 0.03 * semana + 1.5 * max(acima, 0), 0.92):
                desconto = 0.012 + 0.20 * max(acima, 0) + 0.0015 * semana + abs(rng.normal(0, 0.028))
            fechado = int(round(preco * (1 - min(desconto, 0.22)) / 10) * 10)
            return inicial, mudancas, "alugado", dia, fechado
        if sorteio < chance + 0.018 + 0.0006 * semana:
            return inicial, mudancas, "retirado", dia, None
        if semana - ultima_mudanca >= 3 and rng.random() < 0.07 + 0.6 * max(acima, 0):
            fator = rng.uniform(1.02, 1.05) if rng.random() < 0.04 else 1 - rng.uniform(0.03, 0.09)
            novo = arredonda_preco(preco * fator)
            if novo != preco:
                preco, ultima_mudanca = novo, semana
                mudancas.append((dia, novo))
    return inicial, mudancas, "ativo", pd.NaT, None


def simula_anuncios(rng, imoveis):
    nomes = list(IMOBILIARIAS)
    peso = np.array([IMOBILIARIAS[i][0] for i in nomes])
    dias = (EXTRACAO - INICIO).days
    anuncios, historico, contratos = [], [], []
    for im in imoveis.itertuples(index=False):
        # _asdict() não serve: o pandas renomeia colunas iniciadas por "_"
        log_valor, condominio, iptu = im[-3], im[-2], im[-1]
        entrada = INICIO + pd.Timedelta(days=int(rng.integers(0, dias - 7)))
        # proprietários de imóveis caros erram mais o preço pedido
        disp = 0.085 + 0.03 * np.clip(log_valor - 8, 0, 1.5)
        otimismo = rng.normal(0.045, disp)
        while entrada < EXTRACAO - pd.Timedelta(days=7):
            imob = rng.choice(nomes, p=peso)
            excesso = otimismo + IMOBILIARIAS[imob][1]
            inicial, mudancas, situacao, saida, fechado = simula_anuncio(rng, log_valor, entrada, excesso)
            chave = len(anuncios)
            anuncios.append(dict(
                _chave=chave, id_imovel=im.id_imovel, imobiliaria=imob, data_publicacao=entrada,
                data_saida=saida, situacao=situacao, preco_inicial=inicial,
                condominio=condominio, iptu_mensal=iptu,
                _valor=np.exp(log_valor + tendencia(entrada))))
            historico += [dict(_chave=chave, data=d, preco_novo=p) for d, p in mudancas]
            if situacao == "alugado":
                contratos.append(dict(
                    _chave=chave, data_contrato=saida, valor_fechado=fechado,
                    garantia=rng.choice(["seguro-fiança", "fiador", "caução", "sem garantia"],
                                        p=[0.46, 0.22, 0.24, 0.08])))
                if rng.random() > 0.10:
                    break
                entrada = saida + pd.Timedelta(days=int(rng.integers(300, 560)))
                otimismo = rng.normal(0.045, disp)
            elif situacao == "retirado":
                if rng.random() > 0.50:
                    break
                entrada = saida + pd.Timedelta(days=int(rng.integers(5, 75)))
                otimismo = 0.4 * otimismo + rng.normal(0.01, 0.05)   # volta com preço mais realista
            else:
                break

    anuncios = pd.DataFrame(anuncios).sort_values(["data_publicacao", "_chave"])
    anuncios.insert(0, "id_anuncio", 500_000 + np.arange(len(anuncios)) + 1)
    codigo = anuncios.set_index("_chave")["id_anuncio"]
    tabelas = []
    for t, data in [(pd.DataFrame(historico), "data"), (pd.DataFrame(contratos), "data_contrato")]:
        t.insert(0, "id_anuncio", t.pop("_chave").map(codigo))
        tabelas.append(t.sort_values([data, "id_anuncio"]))
    tabelas[1].insert(0, "id_contrato", 900_000 + np.arange(len(tabelas[1])) + 1)
    return anuncios.drop(columns="_chave"), *tabelas


# --------------------------------------------------------------------------
# Problemas de registro
# --------------------------------------------------------------------------
def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def estraga(rng, imoveis, anuncios):
    """Aplica, sobre os dados limpos, os problemas que o capítulo trata."""
    n = len(imoveis)

    # coordenadas: falha ao acaso na geocodificação (zero, vazio ou trocadas)
    u = rng.random(n)
    lat, lon = imoveis["latitude"].copy(), imoveis["longitude"].copy()
    imoveis.loc[u < 0.035, ["latitude", "longitude"]] = 0
    imoveis.loc[(u >= 0.035) & (u < 0.050), ["latitude", "longitude"]] = np.nan
    trocada = (u >= 0.050) & (u < 0.055)
    imoveis.loc[trocada, "latitude"], imoveis.loc[trocada, "longitude"] = lon[trocada], lat[trocada]

    # área digitada sem a vírgula: 65,0 vira 650
    erro = rng.random(n) < 0.004
    imoveis.loc[erro, "area"] *= 10

    # distrito preenchido à mão em parte dos cadastros
    formas = [str.upper, str.lower, sem_acento, lambda s: s + " - SP", lambda s: s + "/São Paulo"]
    for i in np.flatnonzero(rng.random(n) < 0.08):
        imoveis.loc[i, "distrito"] = formas[rng.integers(len(formas))](imoveis.loc[i, "distrito"])

    # condomínio: a omissão depende da imobiliária, que está na base
    taxa = anuncios["imobiliaria"].map({k: v[2] for k, v in IMOBILIARIAS.items()})
    como = anuncios["imobiliaria"].map({k: v[3] for k, v in IMOBILIARIAS.items()})
    omitido = rng.random(len(anuncios)) < taxa
    anuncios["condominio"] = anuncios["condominio"].astype("Int64")
    anuncios.loc[omitido & (como == "zero"), "condominio"] = 0
    anuncios.loc[omitido & (como == "vazio"), "condominio"] = pd.NA

    # IPTU: quanto maior em relação ao preço, mais o anunciante o omite. A causa
    # é o próprio valor que falta.
    pesado = anuncios["iptu_mensal"] / anuncios["_valor"]
    chance = np.where(anuncios["iptu_mensal"] == 0, 0.03,
                      0.03 + 0.55 / (1 + np.exp(-(pesado - 0.115) / 0.018)))
    anuncios["iptu_mensal"] = anuncios["iptu_mensal"].astype("Int64")
    anuncios.loc[rng.random(len(anuncios)) < chance, "iptu_mensal"] = pd.NA

    # linhas repetidas na extração
    repetidas = anuncios.sample(frac=0.015, random_state=SEMENTE)
    return imoveis, pd.concat([anuncios, repetidas]).sort_values("id_anuncio", kind="stable")


def main():
    rng = np.random.default_rng(SEMENTE)
    imoveis = simula_imoveis(rng)
    calibra_nivel(imoveis)
    anuncios, historico, contratos = simula_anuncios(rng, imoveis)

    reais = imoveis.rename(columns={
        c: f"{c}_real" for c in ["distrito", "latitude", "longitude", "area"]})
    gabarito = anuncios[["id_anuncio", "id_imovel", "condominio", "iptu_mensal", "_valor"]].rename(
        columns={"condominio": "condominio_real", "iptu_mensal": "iptu_real", "_valor": "valor_mercado"}
    ).merge(reais[["id_imovel", "distrito_real", "latitude_real", "longitude_real", "area_real"]],
            on="id_imovel")
    gabarito["valor_mercado"] = gabarito["valor_mercado"].round(2)

    # renda simulada: acompanha o preço do distrito, com variação própria
    distritos = pd.DataFrame([dict(
        distrito=d, zona=v[0], dist_centro_km=round(float(distancia_km(v[1], v[2])), 1),
        renda_media=int(round(6_200 * np.exp(1.05 * v[4] + rng.normal(0, 0.10)), -2)))
        for d, v in DISTRITOS.items()])

    imoveis = imoveis.drop(columns=["_log_valor", "_condominio", "_iptu"])
    imoveis, anuncios = estraga(rng, imoveis, anuncios)
    anuncios = anuncios.drop(columns="_valor")

    PASTA.mkdir(exist_ok=True)
    for nome, tabela in dict(imoveis=imoveis, anuncios=anuncios, historico_precos=historico,
                             contratos=contratos, distritos=distritos, gabarito=gabarito).items():
        tabela.to_csv(PASTA / f"aluguel_{nome}.csv", index=False, date_format="%Y-%m-%d")
        print(f"aluguel_{nome}.csv: {len(tabela)} linhas")


if __name__ == "__main__":
    main()
