"""Busca por palavras (BM25), que complementa a busca por sentido.

BM25 (em termos simples): a busca "clássica" dos buscadores. Dá nota alta
ao trecho que contém as palavras da pergunta, principalmente as palavras raras
(como "GNRE" ou "não contribuinte"). Em textos de lei ela é muito boa, porque
as perguntas costumam repetir os termos técnicos da norma.

Antes de comparar, cada palavra é "normalizada": tudo em minúsculas, sem
acento e cortada nas 6 primeiras letras, para que "contribuinte" e
"contribuintes", ou "alíquota" e "aliquotas", contem como a mesma palavra.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from rag.textos import carregar_trechos, e_vazio, montar_textos

PALAVRAS_VAZIAS = set(
    "a o e de da do das dos em no na nos nas para por com que se um uma ao aos as os ou "
    "qual quais quem como quando deve onde ser é sobre pelo pela isso este esta".split()
)


def normalizar(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return [p[:6] for p in re.findall(r"[a-z0-9]+", texto) if p not in PALAVRAS_VAZIAS]


@lru_cache(maxsize=1)
def indice_palavras():
    """Monta o índice BM25 a partir dos trechos em vigor (leva poucos segundos)."""
    from rank_bm25 import BM25Okapi

    trechos = [t for t in carregar_trechos() if not e_vazio(t["texto"])]
    textos = montar_textos(trechos)
    ids = [t["id"] for t in trechos]
    return ids, BM25Okapi([normalizar(textos[i]) for i in ids])


def buscar_palavras(pergunta: str, k: int = 100) -> list[str]:
    """Devolve os ids dos k trechos com melhor nota BM25, do melhor para o pior."""
    ids, bm25 = indice_palavras()
    notas = bm25.get_scores(normalizar(pergunta))
    melhores = sorted(range(len(ids)), key=lambda i: notas[i], reverse=True)[:k]
    return [ids[i] for i in melhores if notas[i] > 0]
