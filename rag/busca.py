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
ARQUIVO_IMPRESSAO = RAIZ / "indice" / "impressao_digital.txt"


class IndiceDesatualizado(RuntimeError):
    """Os trechos das normas mudaram depois que o índice foi criado."""


def conferir_indice() -> None:
    """Confere se o índice foi criado a partir dos trechos atuais.

    Se alguém reprocessar as normas (processar_normas.py) e esquecer de recriar
    o índice (criar_indice.py), a busca por sentido e a por palavras passariam
    a enxergar bases diferentes, sem nenhum erro visível. Aqui isso vira erro.
    """
    from rag.textos import impressao_digital, textos_do_indice

    if not ARQUIVO_IMPRESSAO.exists():
        raise IndiceDesatualizado(
            f"{ARQUIVO_IMPRESSAO.relative_to(RAIZ)} não existe. Rode: python scripts/criar_indice.py"
        )
    gravada = ARQUIVO_IMPRESSAO.read_text().strip()
    if gravada != impressao_digital(textos_do_indice()):
        raise IndiceDesatualizado(
            "Os trechos das normas mudaram depois que o índice foi criado. "
            "Rode: python scripts/criar_indice.py"
        )

CANDIDATOS = 100  # quantos trechos cada busca traz antes da fusão
RRF_K = 60  # constante padrão da fusão RRF
PESO_SENTIDO = 0.5  # peso da busca por sentido (a de palavras tem peso 1)


@lru_cache(maxsize=1)
def abrir_colecao():
    """Abre o banco vetorial (Chroma) salvo em indice/chroma/."""
    conferir_indice()
    import shutil
    import tempfile

    import chromadb
    from chromadb.config import Settings

    # O Chroma regrava o arquivo chroma.sqlite3 só de abrir o banco. Como o
    # índice fica no repositório, isso deixaria uma alteração de ~43 MB
    # pendente no git a cada execução. Por isso abrimos uma cópia temporária
    # e o original em indice/chroma/ nunca é tocado.
    copia = Path(tempfile.mkdtemp(prefix="indice-chroma-")) / "chroma"
    shutil.copytree(PASTA_INDICE, copia)
    cliente = chromadb.PersistentClient(
        path=str(copia), settings=Settings(anonymized_telemetry=False)
    )
    colecao = cliente.get_collection(COLECAO)
    modelo_do_indice = (colecao.metadata or {}).get("modelo")
    if modelo_do_indice and modelo_do_indice != MODELO:
        raise RuntimeError(
            f"O índice foi criado com {modelo_do_indice}, mas o modelo atual é {MODELO}. "
            "Rode de novo: python scripts/criar_indice.py"
        )
    return colecao


@lru_cache(maxsize=1)
def matriz_vetores():
    """Todos os embeddings do índice numa matriz (cerca de 11 mil x 384 números, ~17 MB)."""
    import numpy as np

    # Lê aos poucos (2 mil por vez) para não ter um pico de memória: pedir
    # tudo de uma vez criava uma cópia temporária de ~160 MB.
    colecao = abrir_colecao()
    total = colecao.count()
    ids, vetores, lote = [], np.empty((total, 0), dtype=np.float32), 2000
    for inicio in range(0, total, lote):
        dados = colecao.get(include=["embeddings"], limit=lote, offset=inicio)
        parte = np.asarray(dados["embeddings"], dtype=np.float32)
        if vetores.shape[1] == 0:
            vetores = np.empty((total, parte.shape[1]), dtype=np.float32)
        vetores[inicio:inicio + len(parte)] = parte
        ids.extend(dados["ids"])
    return ids, vetores


def buscar_sentido(pergunta: str, k: int = CANDIDATOS) -> list[str]:
    """Devolve os ids dos k trechos mais parecidos em sentido.

    A comparação é exata: a pergunta é comparada com TODOS os trechos. A busca
    aproximada do Chroma (HNSW, um "atalho" que compara só com parte dos
    vetores) perdia cerca de 30% dos 100 melhores resultados nesta base, às
    vezes o primeiro colocado. Com 11 mil trechos a comparação exata leva poucos
    milissegundos, então o atalho não compensa.
    """
    import numpy as np

    ids, vetores = matriz_vetores()
    pergunta_vetor = np.asarray(vetorizar_pergunta(pergunta), dtype=np.float32)
    # Os vetores já vêm normalizados (comprimento 1), então o produto escalar
    # é a similaridade de cosseno.
    notas = vetores @ pergunta_vetor
    melhores = np.argsort(-notas)[:k]
    return [ids[i] for i in melhores]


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
