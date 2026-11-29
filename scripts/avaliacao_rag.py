"""Avalia o assistente do capítulo de RAG (Clube Vereda Café).

A avaliação roda fora do livro, porque faz cerca de 200 chamadas à API e os
resultados mudariam a cada renderização. O script grava uma linha por
pergunta e sistema em data/avaliacao_rag.csv, que o capítulo lê.

Sistemas comparados:
    sem documento        o modelo responde só com o que aprendeu no treinamento
    documento inteiro    o manual completo vai no prompt, sem busca
    RAG de duas etapas   busca os trechos com a pergunta original
    agente               o modelo escreve a consulta (a primeira busca é obrigatória)

Uso, na pasta do projeto, com a chave OPENAI_API_KEY definida (no ambiente
ou no arquivo .Renviron):

    python scripts/avaliacao_rag.py              # avaliação completa
    python scripts/avaliacao_rag.py --piloto 2   # só as 2 primeiras perguntas
    python scripts/avaliacao_rag.py --corrigir   # só recalcula a correção automática
"""

import argparse
import os
import re
import time

import pandas as pd

# ---- mesmos parâmetros do capítulo ----
CAMINHO_PDF = "data/manual_clube_cafe.pdf"
CAMINHO_PERGUNTAS = "data/perguntas_manual.csv"
CAMINHO_SAIDA = "data/avaliacao_rag.csv"
TAMANHO_PEDACO = 600
SOBREPOSICAO = 100
K = 4
MODELO_EMBEDDING = "text-embedding-3-small"
FRASE_ABSTENCAO = "Não encontrei essa informação no manual."

INSTRUCOES = (
    "Você ajuda a equipe de atendimento do Clube Vereda Café a consultar o manual de atendimento. "
    "Responda em português do Brasil, de forma objetiva, somente com base nos trechos do manual, "
    "e cite a seção e a página (por exemplo: seção 4.1, p. 2). "
    f"Se a resposta não estiver nos trechos, responda apenas: \"{FRASE_ABSTENCAO}\""
)
INSTRUCOES_AGENTE = INSTRUCOES + (
    " Use a ferramenta buscar_no_manual para encontrar os trechos. "
    "Se a resposta depender de mais de uma regra, faça mais de uma busca."
)
INSTRUCOES_SEM_DOCUMENTO = (
    "Você ajuda a equipe de atendimento do Clube Vereda Café. "
    "Responda em português do Brasil, de forma objetiva. "
    "Se você não souber a resposta, responda apenas: \"Não sei.\""
)

# Modelos com raciocínio interno (como a família gpt-5) não aceitam
# temperature = 0, por isso cada modelo tem os próprios parâmetros.
MODELOS = {
    "gpt-4o-mini": {"model": "openai:gpt-4o-mini", "temperature": 0},
    "gpt-5.5": {"model": "openai:gpt-5.5"},
}
SISTEMAS = {
    "gpt-4o-mini": ["sem documento", "documento inteiro", "RAG de duas etapas", "agente"],
    "gpt-5.5": ["agente"],
}


def carregar_chave():
    """Usa a chave do ambiente ou, se não houver, a do .Renviron (sem exibi-la)."""
    if os.environ.get("OPENAI_API_KEY") or not os.path.exists(".Renviron"):
        return
    for linha in open(".Renviron", encoding="utf-8"):
        m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)\s*$", linha)
        if m:
            os.environ.setdefault(m.group(1), m.group(2).strip().strip('"').strip("'"))


# ---- leitura e divisão: mesmo código do capítulo ----
def ler_secoes():
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_core.documents import Document

    secoes = []
    for p in PyPDFLoader(CAMINHO_PDF).load():
        pagina = p.metadata["page"] + 1
        for linha in p.page_content.replace(" ", " ").split("\n"):
            titulo = re.match(r"(\d+\.\d+) ([A-ZÀ-Ú].*)", linha)
            if titulo:
                secoes.append(Document(page_content="", metadata={
                    "secao": titulo[1], "titulo": titulo[2], "pagina": pagina}))
            elif secoes and not re.fullmatch(r"\d+|\d+ [A-ZÀ-Ú].*", linha.strip()):
                secoes[-1].page_content += linha + "\n"
    return secoes


def dividir(secoes):
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    divisor = RecursiveCharacterTextSplitter(chunk_size=TAMANHO_PEDACO, chunk_overlap=SOBREPOSICAO)
    partes = divisor.split_documents(secoes)
    for p in partes:
        p.page_content = f"Seção {p.metadata['secao']} {p.metadata['titulo']}\n{p.page_content}"
    return partes


def formatar(trechos):
    return "\n\n".join(f"[p. {d.metadata['pagina']}] {d.page_content}" for d in trechos)


# ---- os quatro sistemas: cada um devolve (resposta, trechos, consultas, tokens) ----
def tokens(mensagens):
    usos = [getattr(m, "usage_metadata", None) or {} for m in mensagens]
    return (sum(u.get("input_tokens", 0) for u in usos), sum(u.get("output_tokens", 0) for u in usos))


def chamar(llm, sistema, pergunta):
    r = llm.invoke([("system", sistema), ("human", pergunta)])
    return r.text, tokens([r])


def criar_agente(llm, vector_store):
    from langchain.agents import create_agent
    from langchain.agents.middleware import wrap_model_call
    from langchain.tools import tool

    @tool(response_format="content_and_artifact")
    def buscar_no_manual(consulta: str):
        """Busca no manual de atendimento os trechos relevantes para a consulta."""
        trechos = vector_store.similarity_search(consulta, k=K)
        return formatar(trechos), trechos

    @wrap_model_call
    def primeira_busca_obrigatoria(request, handler):
        if request.messages[-1].type == "human":
            request = request.override(tool_choice="buscar_no_manual")
        return handler(request)

    return create_agent(llm, tools=[buscar_no_manual], system_prompt=INSTRUCOES_AGENTE,
                        middleware=[primeira_busca_obrigatoria])


def responder(sistema, llm, vector_store, secoes, pergunta):
    if sistema == "sem documento":
        texto, tok = chamar(llm, INSTRUCOES_SEM_DOCUMENTO, pergunta)
        return texto, [], [], tok
    if sistema == "documento inteiro":
        manual = "\n\n".join(f"[p. {s.metadata['pagina']}] Seção {s.metadata['secao']} "
                             f"{s.metadata['titulo']}\n{s.page_content}" for s in secoes)
        texto, tok = chamar(llm, f"{INSTRUCOES}\n\nTrechos do manual:\n{manual}", pergunta)
        return texto, [], [], tok
    if sistema == "RAG de duas etapas":
        trechos = vector_store.similarity_search(pergunta, k=K)
        texto, tok = chamar(llm, f"{INSTRUCOES}\n\nTrechos do manual:\n{formatar(trechos)}", pergunta)
        return texto, trechos, [pergunta], tok
    r = criar_agente(llm, vector_store).invoke({"messages": [{"role": "user", "content": pergunta}]})
    mensagens = r["messages"]
    trechos = [d for m in mensagens if m.type == "tool" and m.artifact for d in m.artifact]
    consultas = [c["args"].get("consulta", "") for m in mensagens if m.type == "ai" for c in (m.tool_calls or [])]
    return mensagens[-1].text, trechos, consultas, tokens(m for m in mensagens if m.type == "ai")


# ---- correção automática ----
def normalizar(texto):
    return re.sub(r"\s+", " ", texto.replace(" ", " "))


def recuperou_tudo(evidencias, trechos):
    """Todas as evidências da resposta estão nos trechos recuperados?"""
    texto = normalizar("\n".join(d.page_content for d in trechos))
    return all(normalizar(e) in texto for e in evidencias.split("|"))


def se_absteve(resposta):
    return bool(re.search(r"não encontrei|não sei\b", resposta, flags=re.IGNORECASE)) and len(resposta) < 120


def acertou(linha, resposta):
    """No escopo: todos os fatos-chave aparecem. Fora do escopo: o sistema se absteve."""
    if not linha["fatos"]:
        return se_absteve(resposta)
    return not se_absteve(resposta) and all(
        re.search(f, resposta.replace("*", ""), flags=re.IGNORECASE) for f in linha["fatos"].split(";"))


def secoes_citadas(resposta):
    return sorted(set(re.findall(r"\b(\d{1,2}\.\d)\b(?![\d%])", resposta)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--piloto", type=int, default=0, help="só as N primeiras perguntas, sem gravar")
    parser.add_argument("--corrigir", action="store_true", help="recalcula a correção do arquivo já gravado")
    args = parser.parse_args()
    perguntas = pd.read_csv(CAMINHO_PERGUNTAS, dtype=str, keep_default_na=False)

    if args.corrigir:
        tabela = pd.read_csv(CAMINHO_SAIDA, dtype=str, keep_default_na=False)
        por_id = perguntas.set_index("id")
        tabela["tipo"] = [por_id.loc[i, "tipo"] for i in tabela["id"]]
        # cada seção do manual coube em um único pedaço: basta comparar as seções
        tabela["recuperou_tudo"] = [
            set(por_id.loc[i, "secoes"].split()) <= set(r.split()) if r and por_id.loc[i, "secoes"] else ""
            for i, r in zip(tabela["id"], tabela["secoes_recuperadas"])]
        tabela["absteve"] = [se_absteve(r) for r in tabela["resposta"]]
        tabela["acertou"] = [acertou(por_id.loc[i], r) for i, r in zip(tabela["id"], tabela["resposta"])]
        tabela.to_csv(CAMINHO_SAIDA, index=False, encoding="utf-8", lineterminator="\n")
        print(tabela.groupby(["modelo", "sistema", "tipo"])["acertou"].sum().unstack().to_string())
        return

    from langchain.chat_models import init_chat_model
    from langchain_core.vectorstores import InMemoryVectorStore
    from langchain_openai import OpenAIEmbeddings

    carregar_chave()
    if args.piloto:
        perguntas = perguntas.head(args.piloto)
    secoes = ler_secoes()
    vector_store = InMemoryVectorStore(OpenAIEmbeddings(model=MODELO_EMBEDDING))
    vector_store.add_documents(dividir(secoes))

    linhas = []
    for modelo, parametros in MODELOS.items():
        llm = init_chat_model(**parametros, max_retries=4)
        for sistema in SISTEMAS[modelo]:
            for _, linha in perguntas.iterrows():
                inicio = time.perf_counter()
                texto, trechos, consultas, (entrada, saida) = responder(
                    sistema, llm, vector_store, secoes, linha["pergunta"])
                linhas.append({
                    "modelo": modelo, "sistema": sistema, "id": linha["id"], "tipo": linha["tipo"],
                    "pergunta": linha["pergunta"], "consultas": " | ".join(consultas),
                    "secoes_recuperadas": " ".join(sorted({d.metadata["secao"] for d in trechos})),
                    "secoes_citadas": " ".join(secoes_citadas(texto)),
                    "recuperou_tudo": recuperou_tudo(linha["evidencias"], trechos)
                    if trechos and linha["evidencias"] else "",
                    "absteve": se_absteve(texto), "acertou": acertou(linha, texto),
                    "tokens_entrada": entrada, "tokens_saida": saida,
                    "segundos": round(time.perf_counter() - inicio, 1), "resposta": texto,
                })
            print(modelo, "|", sistema, "|", sum(l["acertou"] for l in linhas[-len(perguntas):]), "de", len(perguntas))

    tabela = pd.DataFrame(linhas)
    if args.piloto:
        print(tabela.drop(columns="resposta").to_string())
        print("Piloto: arquivo não gravado.")
    else:
        tabela.to_csv(CAMINHO_SAIDA, index=False, encoding="utf-8", lineterminator="\n")
        print("Resultados gravados em", CAMINHO_SAIDA)


if __name__ == "__main__":
    main()
