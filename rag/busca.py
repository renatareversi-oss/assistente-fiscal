"""Busca os trechos de norma mais parecidos com uma pergunta.

Uso em Python:
    from rag.busca import buscar
    for r in buscar("quem recolhe o DIFAL na venda para não contribuinte?"):
        print(r["citacao"], r["distancia"])
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rag.modelo import MODELO, vetorizar_pergunta

RAIZ = Path(__file__).resolve().parent.parent
PASTA_INDICE = RAIZ / "indice" / "chroma"
COLECAO = "trechos_vigentes"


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


def buscar(pergunta: str, k: int = 5, normas: list[str] | None = None) -> list[dict]:
    """Devolve os k trechos mais próximos da pergunta.

    normas: lista opcional de norma_id para filtrar, ex.: ["lc-87-1996"].
    Cada resultado traz: id, citacao, texto, distancia (0 = idêntico;
    quanto menor, mais parecido) e os demais metadados do trecho.
    """
    filtro = None
    if normas:
        filtro = {"norma_id": {"$in": list(normas)}}
    res = abrir_colecao().query(
        query_embeddings=[vetorizar_pergunta(pergunta)],
        n_results=k,
        where=filtro,
        include=["documents", "metadatas", "distances"],
    )
    resultados = []
    for id_, doc, meta, dist in zip(
        res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        resultados.append({"id": id_, "texto": doc, "distancia": round(dist, 4), **meta})
    return resultados
