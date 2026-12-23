-- Liga os termos marcados nos capítulos ao glossário.
--
-- No texto:  [lift]{.termo}   ou   [centroides]{.termo v="centroide"}
-- O identificador (o texto sem acentos, com hífens, ou o valor de "v")
-- corresponde ao verbete {#gl-...} de glossario.qmd, de onde vem a definição
-- mostrada ao passar o mouse. Um termo sem verbete interrompe a renderização.

local definicoes = nil

local function carrega()
  local pasta = quarto.project.directory or "."
  local arq = io.open(pandoc.path.join({ pasta, "glossario.qmd" }), "r")
  if not arq then error("termos.lua: glossario.qmd não encontrado") end
  local doc = pandoc.read(arq:read("a"), "markdown")
  arq:close()
  local defs = {}
  doc:walk({
    Div = function(d)
      if d.classes:includes("verbete") then
        -- o primeiro parágrafo é a definição; o segundo, "Ver ..."
        defs[d.identifier] = pandoc.utils.stringify(d.content[1])
      end
    end
  })
  return defs
end

local acentos = {
  ["á"] = "a", ["à"] = "a", ["â"] = "a", ["ã"] = "a", ["é"] = "e", ["ê"] = "e",
  ["í"] = "i", ["ó"] = "o", ["ô"] = "o", ["õ"] = "o", ["ú"] = "u", ["ç"] = "c"
}

local function identificador(texto)
  local s = pandoc.text.lower(texto)
  s = s:gsub("[\xC3][\x80-\xBF]", acentos)
  return (s:gsub("[%s]+", "-"))
end

function Span(el)
  if not el.classes:includes("termo") then return nil end
  definicoes = definicoes or carrega()
  local id = "gl-" .. (el.attributes["v"] or identificador(pandoc.utils.stringify(el)))
  local def = definicoes[id]
  if not def then error("termos.lua: não há verbete '" .. id .. "' em glossario.qmd") end
  return pandoc.Link(el.content, "glossario.qmd#" .. id, "",
    pandoc.Attr("", { "termo" }, { ["data-definicao"] = def }))
end
