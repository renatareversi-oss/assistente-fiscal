"""Busca os trechos de norma mais relevantes para uma pergunta.

A busca é "híbrida" (combina duas buscas):
1. Por sentido: compara o embedding da pergunta com os embeddings dos
   trechos guardados no Chroma (acha "diferencial de alíquota" mesmo quando a
   norma escreve "diferença entre a alíquota interna e a interestadual").
2. Por palavras (BM25, veja rag/palavras.py): acha trechos que usam os mesmos
   termos técnicos da pergunta.
As duas listas são juntadas pela "fusão por posição" (RRF, Reciprocal Rank
Fusion): cada trecho ganha pontos conforme a posição em que aparece em cada
lista; quem aparece bem colocado nas duas sobe para o topo.

Uso em Python:
    from rag.busca import buscar
    for r in buscar("quem recolhe o DIFAL na venda para não contribuinte?"):
        print(r["citacao"])
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rag.modelo import MODELO, vetorizar_pergunta
from rag.palavras import buscar_palavras

RAIZ = Path(__file__).resolve().parent.parent
PASTA_INDICE = RAIZ / "indice" / "chroma"
COLECAO = "trechos_vigentes"

CANDIDATOS = 100  # quantos trechos cada busca traz antes da fusão
RRF_K = 60  # constante padrão da fusão RRF
PESO_SENTIDO = 0.5  # peso da busca por sentido (a de palavras tem peso 1)


@lru_cache(maxsize=1)
def abrir_colecao():
    """Abre o banco vetorial (Chroma) salvo em indice/chroma/."""
    import chromadb
    from chromadb.config import Settings

    cliente = chromadb.PersistentClient(
        path=str(PASTA_INDICE), settings=Settings(anonymized_telemetry=False)
    )
    colecao = cliente.get_collection(COLECAO)
    modelo_do_indice = (colecao.metadata or {}).get("modelo")
    if modelo_do_indice and modelo_do_indice != MODELO:
        raise RuntimeError(
            f"O índice foi criado com {modelo_do_indice}, mas o modelo atual é {MODELO}. "
            "Rode de novo: python scripts/criar_indice.py"
        )
    return colecao


def buscar_sentido(pergunta: str, k: int = CANDIDATOS) -> list[str]:
    """Devolve os ids dos k trechos mais parecidos em sentido."""
    res = abrir_colecao().query(
        query_embeddings=[vetorizar_pergunta(pergunta)], n_results=k, include=[]
    )
    return res["ids"][0]


def buscar(pergunta: str, k: int = 5, normas: list[str] | None = None) -> list[dict]:
    """Devolve os k trechos mais relevantes para a pergunta.

    normas: lista opcional de norma_id para filtrar, ex.: ["lc-87-1996"].
    Cada resultado traz: id, citacao, texto, pontos (nota da fusão; quanto
    maior, mais relevante) e os demais metadados do trecho (norma, artigo,
    fonte_url, data_consulta...).
    """
    pontos: dict[str, float] = {}
    for peso, lista in ((PESO_SENTIDO, buscar_sentido(pergunta)), (1.0, buscar_palavras(pergunta))):
        for posicao, id_ in enumerate(lista):
            pontos[id_] = pontos.get(id_, 0.0) + peso / (RRF_K + posicao)

    ordem = sorted(pontos, key=pontos.get, reverse=True)
    if normas:  # o id de cada trecho começa pelo id da norma, ex.: "lc-87-1996:art-4"
        ordem = [i for i in ordem if i.split(":", 1)[0] in normas]
    dados = abrir_colecao().get(ids=ordem[: max(k * 4, 40)], include=["documents", "metadatas"])
    por_id = {i: (doc, meta) for i, doc, meta in zip(dados["ids"], dados["documents"], dados["metadatas"])}

    resultados = []
    for id_ in ordem:
        if id_ not in por_id:
            continue
        doc, meta = por_id[id_]
        resultados.append({"id": id_, "texto": doc, "pontos": round(pontos[id_] * 1000, 2), **meta})
        if len(resultados) == k:
            break
    return resultados
