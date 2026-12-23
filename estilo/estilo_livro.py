"""Estilo dos gráficos do livro (Python).

Carregado em um chunk oculto no início de cada capítulo:

    import sys
    sys.path.insert(0, "estilo")
    import estilo_livro

O código que o leitor vê não depende de nada daqui; copiado para outro lugar,
ele roda com o visual padrão do matplotlib e do seaborn.

O freeze do Quarto não percebe mudanças neste arquivo: depois de editá-lo,
renderize de novo os capítulos (quarto render <capitulo>.qmd).
"""
from pathlib import Path

import matplotlib as mpl
import seaborn as sns
from cycler import cycler
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import ScalarFormatter

# mesmas cores e mesma ordem de estilo/estilo.R
CORES = {"petroleo": "#006666", "laranja": "#D55E00", "limao": "#B5BD00",
         "roxo": "#8A3FA0", "cinza": "#A9AEB8", "cinza_claro": "#DFE2E6"}
TINTA = "#1c2434"   # títulos e rótulos
TINTA2 = "#5b6170"  # eixos e notas

for arquivo in (Path(__file__).parent / "fontes").glob("*.ttf"):
    font_manager.fontManager.addfont(str(arquivo))

mpl.rcParams.update({
    "font.family": "Schibsted Grotesk",
    "font.size": 10,
    "text.color": TINTA,
    "axes.prop_cycle": cycler(color=list(CORES.values())),
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlecolor": TINTA,
    "axes.titlelocation": "left",
    "axes.titlepad": 10,
    "axes.labelcolor": TINTA2,
    "axes.edgecolor": CORES["cinza"],
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": "#E3E5E8",
    "grid.linewidth": 0.8,
    "xtick.color": TINTA2,
    "ytick.color": TINTA2,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "legend.frameon": False,
    "figure.titlesize": 13,
    "figure.titleweight": "bold",
    "lines.linewidth": 2,
    "pdf.fonttype": 42,  # fonte embutida como texto no PDF
})

# Mapas de cores usados pelo seaborn quando o gráfico não define `cmap`:
# sequencial (sem centro) e divergente (com center=0)
sns.cm.rocket = LinearSegmentedColormap.from_list(
    "livro_seq", ["#CFE0DE", "#5E9C99", "#003F40"])
sns.cm.icefire = LinearSegmentedColormap.from_list(
    "livro_div", [CORES["laranja"], "#F4F4F2", CORES["petroleo"]])

# Números dos eixos no formato brasileiro (1.234,5), sem mudar o locale, que
# afetaria também o R
_formato_original = ScalarFormatter.__call__


def _formato_br(self, x, pos=None):
    texto = _formato_original(self, x, pos)
    if abs(x) >= 1000 and texto.lstrip("\N{MINUS SIGN}-").isdigit():
        texto = f"{x:,.0f}".replace("-", "\N{MINUS SIGN}")
    return texto.translate(str.maketrans(",.", ".,"))


ScalarFormatter.__call__ = _formato_br
