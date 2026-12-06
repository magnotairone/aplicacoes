"""Saídas salvas das chamadas à API no capítulo de RAG (07_rag.qmd).

Importado num chunk oculto no início do capítulo, este módulo troca
OpenAIEmbeddings, init_chat_model e create_agent por versões que leem os
resultados guardados em data/rag/. Assim o livro é renderizado sem chamar a
API, sem custo e sempre com os mesmos resultados, e o código mostrado ao leitor
continua sendo o código real.

- data/rag/embeddings.npz: o vetor de cada texto enviado ao modelo de embedding;
- data/rag/respostas_modelo.json: as respostas do modelo de chat e do agente,
  com as mensagens exatas que as produziram.

Uma resposta só é reaproveitada se as mensagens forem idênticas às salvas. Se o
capítulo mudar (outra pergunta, outro prompt, outros trechos recuperados), a
renderização para com um erro. Para pedir à API só o que falta e acrescentar aos
arquivos, renderize com a variável de ambiente RAG_GRAVAR=1. Para refazer tudo,
apague os arquivos de data/rag/ e renderize com RAG_GRAVAR=1.
"""

import json
import os

import numpy as np
import langchain.agents
import langchain.chat_models
import langchain_openai
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

PASTA = "data/rag"
ARQ_VETORES = os.path.join(PASTA, "embeddings.npz")
ARQ_RESPOSTAS = os.path.join(PASTA, "respostas_modelo.json")
GRAVAR = os.environ.get("RAG_GRAVAR") == "1"

_OpenAIEmbeddings = langchain_openai.OpenAIEmbeddings
_init_chat_model = langchain.chat_models.init_chat_model
_create_agent = langchain.agents.create_agent


def _faltando(o_que, exemplo):
    return RuntimeError(
        f"{o_que} não está salvo em {PASTA}/ (por exemplo: {exemplo!r}). "
        "Renderize o capítulo com RAG_GRAVAR=1 para pedir à API o que falta.")


# --- embeddings --------------------------------------------------------------

def _ler_vetores():
    if not os.path.exists(ARQ_VETORES):
        return {}
    z = np.load(ARQ_VETORES)
    return {(str(m), str(t)): v for m, t, v in zip(z["modelos"], z["textos"], z["vetores"])}


def _salvar_vetores():
    os.makedirs(PASTA, exist_ok=True)
    chaves = sorted(_VETORES)
    np.savez_compressed(
        ARQ_VETORES,
        modelos=np.array([m for m, _ in chaves]),
        textos=np.array([t for _, t in chaves]),
        vetores=np.array([_VETORES[c] for c in chaves], dtype=np.float32))


_VETORES = _ler_vetores()


class EmbeddingsSalvos(Embeddings):
    def __init__(self, model="text-embedding-ada-002", **kwargs):
        self.model = model
        self._kwargs = kwargs

    def _vetores(self, textos):
        faltam = [t for t in dict.fromkeys(textos) if (self.model, t) not in _VETORES]
        if faltam:
            if not GRAVAR:
                raise _faltando(f"O embedding de {len(faltam)} texto(s)", faltam[0])
            api = _OpenAIEmbeddings(model=self.model, **self._kwargs)
            for t, v in zip(faltam, api.embed_documents(faltam)):
                _VETORES[(self.model, t)] = np.asarray(v, dtype=np.float32)
            _salvar_vetores()
        return [_VETORES[(self.model, t)].astype(float).tolist() for t in textos]

    def embed_documents(self, texts):
        return self._vetores(list(texts))

    def embed_query(self, text):
        return self._vetores([text])[0]


# --- respostas do modelo de chat e do agente ---------------------------------

def _ler_respostas():
    if not os.path.exists(ARQ_RESPOSTAS):
        return {"chat": [], "agente": []}
    with open(ARQ_RESPOSTAS, encoding="utf-8") as f:
        return json.load(f)


def _salvar_respostas():
    os.makedirs(PASTA, exist_ok=True)
    with open(ARQ_RESPOSTAS, "w", encoding="utf-8") as f:
        json.dump(_RESPOSTAS, f, ensure_ascii=False, indent=2)
        f.write("\n")


_RESPOSTAS = _ler_respostas()


class ModeloSalvo:
    """Modelo de chat que devolve a resposta salva para as mesmas mensagens."""

    def __init__(self, model, **kwargs):
        self.model = model
        self._kwargs = kwargs
        self._api = None

    def modelo_api(self):
        if self._api is None:
            self._api = _init_chat_model(self.model, **self._kwargs)
        return self._api

    def _chamar_api(self, mensagens):
        return self.modelo_api().invoke([tuple(m) for m in mensagens]).text

    def invoke(self, mensagens, **kwargs):
        mensagens = [list(m) for m in mensagens]
        for r in _RESPOSTAS["chat"]:
            if r["modelo"] == self.model and r["mensagens"] == mensagens:
                return AIMessage(content=r["resposta"])
        if not GRAVAR:
            raise _faltando("A resposta do modelo de chat", mensagens[-1][1])
        resposta = self._chamar_api(mensagens)
        _RESPOSTAS["chat"].append({"modelo": self.model, "mensagens": mensagens, "resposta": resposta})
        _salvar_respostas()
        return AIMessage(content=resposta)


def _simplificar(m):
    """Guarda de cada mensagem do agente só o que o capítulo usa."""
    if m.type == "ai":
        return {"tipo": "ai", "texto": m.text,
                "consultas": [c["args"]["consulta"] for c in (m.tool_calls or [])]}
    if m.type == "tool":
        return {"tipo": "tool", "trechos": [d.metadata for d in (m.artifact or [])]}
    return {"tipo": m.type, "texto": m.text}


def _remontar(mensagens):
    remontadas, id_chamada = [], 0
    for m in mensagens:
        if m["tipo"] == "ai":
            chamadas = []
            for consulta in m["consultas"]:
                id_chamada += 1
                chamadas.append({"name": "buscar_no_manual", "args": {"consulta": consulta},
                                 "id": f"chamada-{id_chamada}"})
            remontadas.append(AIMessage(content=m["texto"], tool_calls=chamadas))
        elif m["tipo"] == "tool":
            trechos = [Document(page_content="", metadata=t) for t in m["trechos"]]
            remontadas.append(ToolMessage(content="", artifact=trechos,
                                          tool_call_id=f"chamada-{id_chamada}"))
        else:
            remontadas.append(HumanMessage(content=m["texto"]))
    return remontadas


class AgenteSalvo:
    """Agente que devolve as mensagens salvas para a mesma pergunta, na mesma
    posição da mesma conversa."""

    def __init__(self, modelo, args, kwargs):
        self.modelo = modelo
        self._args, self._kwargs = args, kwargs
        self._api = None
        self._historico = {}   # id da conversa -> mensagens
        self._conversas_api = set()   # conversas em que toda pergunta foi à API

    def _chamar_api(self, entrada, config):
        if self._api is None:
            self._api = _create_agent(self.modelo.modelo_api(), *self._args, **self._kwargs)
        resultado = self._api.invoke(entrada, config=config)
        mensagens = resultado["messages"]
        inicio = max(i for i, m in enumerate(mensagens) if m.type == "human")
        return [_simplificar(m) for m in mensagens[inicio:]]

    def invoke(self, entrada, config=None, **kwargs):
        id_sessao = config["configurable"]["thread_id"]
        pergunta = entrada["messages"][-1]["content"]
        historico = self._historico.setdefault(id_sessao, [])
        anteriores = [m.text for m in historico if m.type == "human"]
        chave = {"modelo": self.modelo.model, "instrucoes": self._kwargs.get("system_prompt"),
                 "perguntas_anteriores": anteriores, "pergunta": pergunta}
        salvo = next((r for r in _RESPOSTAS["agente"]
                      if {c: r[c] for c in chave} == chave), None)
        if salvo is None:
            if not GRAVAR:
                raise _faltando("A resposta do agente", pergunta)
            if anteriores and id_sessao not in self._conversas_api:
                # o agente da API não conhece o início desta conversa, que veio
                # dos arquivos: é preciso gravar a conversa inteira de novo
                raise RuntimeError(
                    f"A conversa {id_sessao!r} começou com respostas salvas. Apague as "
                    f"respostas dessa conversa em {ARQ_RESPOSTAS} para gravá-la inteira.")
            self._conversas_api.add(id_sessao)
            salvo = dict(chave, mensagens=self._chamar_api(entrada, config))
            _RESPOSTAS["agente"].append(salvo)
            _salvar_respostas()
        historico.extend(_remontar(salvo["mensagens"]))
        return {"messages": list(historico)}


def _criar_agente(model, *args, **kwargs):
    return AgenteSalvo(model, args, kwargs)


langchain_openai.OpenAIEmbeddings = EmbeddingsSalvos
langchain.chat_models.init_chat_model = ModeloSalvo
langchain.agents.create_agent = _criar_agente
