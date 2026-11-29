"""Gera data/manual_clube_cafe.pdf a partir de data/manual_clube_cafe.md.

Usa o Typst que vem com o Quarto. A conversão é feita em uma pasta temporária,
fora do projeto do livro, para não passar pela renderização dos capítulos.

Uso, na pasta do projeto:  python scripts/gera_manual_pdf.py
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ORIGEM = Path("data/manual_clube_cafe.md")
DESTINO = Path("data/manual_clube_cafe.pdf")

texto = ORIGEM.read_text(encoding="utf-8")
# espaço que não quebra a linha: evita que "seção 6.2" seja partido e que uma
# linha comece por "6.2", o que se confundiria com um título de seção
texto = re.sub(r"(seção) (\d+\.\d+)", "\\1\u00a0\\2", texto)
texto = texto.replace("R$ ", "R\\$\u00a0")

with tempfile.TemporaryDirectory() as pasta:
    qmd = Path(pasta) / "manual.qmd"
    qmd.write_text(texto, encoding="utf-8")
    quarto = shutil.which("quarto")
    subprocess.run([quarto, "render", qmd.name, "--to", "typst"], cwd=pasta, check=True)
    shutil.copy(qmd.with_suffix(".pdf"), DESTINO)

print("PDF gerado em", DESTINO)
