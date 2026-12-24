# Estilo dos gráficos do livro (R). Carregado em um chunk oculto no início de
# cada capítulo: source("estilo/estilo.R"). O código que o leitor vê não depende
# de nada daqui; copiado para outro lugar, ele roda com o visual padrão do ggplot2.
#
# O freeze do Quarto não percebe mudanças neste arquivo: depois de editá-lo,
# renderize de novo os capítulos (quarto render <capitulo>.qmd).
library(ggplot2)

cores <- c(petroleo = "#006666", laranja = "#D55E00", limao = "#B5BD00", roxo = "#8A3FA0",
           cinza = "#A9AEB8", cinza_claro = "#DFE2E6")
tinta  <- "#1c2434"  # títulos e rótulos
tinta2 <- "#5b6170"  # eixos e notas
fonte  <- "Schibsted Grotesk"

# Usa os arquivos do projeto se a fonte não estiver instalada. Isso basta para o
# HTML; para o PDF (cairo_pdf), a fonte precisa estar instalada no sistema.
if (!fonte %in% c(systemfonts::system_fonts()$family, systemfonts::registry_fonts()$family)) {
  systemfonts::register_font(fonte,
                             plain = "estilo/fontes/SchibstedGrotesk-Regular.ttf",
                             bold  = "estilo/fontes/SchibstedGrotesk-Bold.ttf")
}

# O ggplot2:: em margin() é necessário: o randomForest tem uma função com esse nome.
#
# grade: "completa", "horizontal", "vertical", "nenhuma" ou "mapa" (sem eixos)
# paleta: nomes de `cores`, na ordem das categorias, separados por vírgula
theme_livro <- function(grade = "completa", paleta = NULL, base_size = 11) {
  linha <- function(...) {
    if (grade %in% c("completa", ...)) element_line(colour = "#E3E5E8", linewidth = 0.3)
    else element_blank()
  }
  categorias <- if (is.null(paleta)) cores else cores[trimws(strsplit(paleta, ",")[[1]])]
  categorias <- unname(categorias)
  petroleo <- cores[["petroleo"]]
  gradiente <- c("#CFE0DE", "#5E9C99", "#003F40")

  tema <- theme_minimal(base_size = base_size, base_family = fonte) +
    theme(
      # cores padrão das geometrias, das categorias e das escalas contínuas
      geom = element_geom(ink = tinta, family = fonte),
      geom.bar = element_geom(fill = petroleo),
      geom.col = element_geom(fill = petroleo),
      geom.boxplot = element_geom(fill = "#CFE0DE"),
      geom.point = element_geom(colour = petroleo),
      geom.line = element_geom(colour = petroleo),
      geom.hline = element_geom(colour = tinta2),
      geom.abline = element_geom(colour = cores[["laranja"]], linewidth = 1),
      palette.fill.discrete = categorias,
      palette.colour.discrete = categorias,
      palette.shape.discrete = function(n) c(16, 15, 18, 17, 1, 0)[seq_len(n)],
      palette.fill.continuous = gradiente,
      palette.colour.continuous = gradiente,
      # textos
      text = element_text(colour = tinta),
      plot.title = element_text(face = "bold", size = rel(1.25), margin = ggplot2::margin(b = 6)),
      plot.subtitle = element_text(colour = tinta2, margin = ggplot2::margin(b = 8)),
      plot.caption = element_text(colour = tinta2, hjust = 0),
      plot.title.position = "plot", plot.caption.position = "plot",
      axis.title = element_text(colour = tinta2),
      axis.text = element_text(colour = tinta2),
      strip.text = element_text(colour = tinta, face = "bold", size = rel(1), hjust = 0),
      # grade e legenda
      panel.grid.minor = element_blank(),
      panel.grid.major.x = linha("vertical"),
      panel.grid.major.y = linha("horizontal"),
      panel.spacing = unit(1.2, "lines"),
      legend.position = "top", legend.justification = "left", legend.location = "plot",
      legend.box = "vertical", legend.box.just = "left", legend.spacing.y = unit(0, "pt"),
      legend.title = element_text(colour = tinta2, size = rel(0.9)),
      legend.key.size = unit(0.9, "lines"))
  if (grade == "mapa") {
    tema <- tema + theme(axis.text = element_blank(), axis.title = element_blank(),
                         panel.grid.major = element_blank())
  }
  tema
}
theme_set(theme_livro())

# os rótulos do ggrepel não herdam a fonte do tema
if (requireNamespace("ggrepel", quietly = TRUE)) {
  update_geom_defaults(ggrepel::GeomTextRepel, list(family = fonte, colour = tinta))
}

# Opções de chunk `grade` e `paleta`, que ajustam o tema só naquele gráfico:
#   #| grade: horizontal
#   #| paleta: petroleo, cinza
.tema_do_chunk <- function(before, options) {
  if (before) {
    theme_set(theme_livro(grade = if (is.null(options$grade)) "completa" else options$grade,
                          paleta = options$paleta))
  } else {
    theme_set(theme_livro())
  }
  NULL
}
knitr::knit_hooks$set(grade = .tema_do_chunk, paleta = .tema_do_chunk)

# Opção de chunk `graficos_base: true`, para gráficos feitos com plot() em vez do
# ggplot2 (ex.: dendrogramas): aplica a fonte e as cores do livro.
knitr::knit_hooks$set(graficos_base = function(before, options) {
  if (before) {
    par(family = fonte, mar = c(4.5, 4, 0.5, 0.5), mgp = c(2.4, 0.7, 0), las = 1, cex = 0.85,
        fg = tinta2, col = tinta, col.axis = tinta2, col.lab = tinta2)
  }
  NULL
})

# HTML: PNG com o ragg. PDF: figura vetorial com a fonte embutida.
knitr::opts_chunk$set(dev = if (knitr::is_latex_output()) "cairo_pdf" else "ragg_png")

# Argumentos do rpart.plot, que não usa o tema do ggplot2
estilo_arvore <- list(box.palette = c("#F3F7F6", "#CFE0DE", "#9FC3C0"), family = fonte,
                      col = tinta, split.col = tinta, split.family = fonte,
                      border.col = cores[["petroleo"]], branch.col = cores[["cinza"]],
                      yes.text = "yes", no.text = "no")
