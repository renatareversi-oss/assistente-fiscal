"""Modelo de embeddings usado para transformar textos em vetores.

Embedding (em termos simples): uma lista de números que representa o
*sentido* de um texto. Textos com sentido parecido viram listas de números
parecidas, mesmo que usem palavras diferentes ("DIFAL" e "diferencial de
alíquota", por exemplo).

Usamos o modelo multilingual-e5 (gratuito, roda no próprio computador, sem
chave de API) no formato ONNX (um formato de modelo que roda rápido em CPU sem
precisar do PyTorch, que é pesado demais para a hospedagem gratuita).

Detalhe do e5: ele foi treinado para receber o prefixo "query: " nas
perguntas e "passage: " nos trechos. Esquecer os prefixos piora a busca.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Modelo escolhido. Se trocar aqui, é preciso recriar o índice
# (python scripts/criar_indice.py), porque perguntas e trechos têm de ser
# transformados pelo MESMO modelo.
MODELO = os.environ.get("MODELO_EMBEDDINGS", "intfloat/multilingual-e5-small")

# Versões ONNX publicadas no Hugging Face para cada modelo e5 que testamos.
_MODELOS_E5 = {
    "intfloat/multilingual-e5-small": ("Xenova/multilingual-e5-small", 384, 0.47),
    "intfloat/multilingual-e5-base": ("Xenova/multilingual-e5-base", 768, 1.11),
}

PASTA_CACHE = Path(os.environ.get("FASTEMBED_CACHE_PATH", RAIZ / ".cache" / "modelos"))


@lru_cache(maxsize=1)
def carregar_modelo():
    """Carrega o modelo (baixa do Hugging Face na primeira vez)."""
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    if MODELO in _MODELOS_E5:
        repo, dim, tamanho = _MODELOS_E5[MODELO]
        ja_registrado = {m["model"] for m in TextEmbedding.list_supported_models()}
        if MODELO not in ja_registrado:
            TextEmbedding.add_custom_model(
                model=MODELO,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=repo),
                dim=dim,
                model_file="onnx/model.onnx",
                size_in_gb=tamanho,
            )
    return TextEmbedding(model_name=MODELO, cache_dir=str(PASTA_CACHE))


def _usa_prefixo() -> bool:
    return "e5" in MODELO


def vetorizar_trechos(textos: list[str], lote: int = 32) -> list[list[float]]:
    """Transforma trechos de norma em vetores."""
    if _usa_prefixo():
        textos = ["passage: " + t for t in textos]
    modelo = carregar_modelo()
    return [v.tolist() for v in modelo.embed(textos, batch_size=lote)]


def vetorizar_pergunta(pergunta: str) -> list[float]:
    """Transforma a pergunta do usuário em vetor."""
    texto = ("query: " + pergunta) if _usa_prefixo() else pergunta
    return next(iter(carregar_modelo().embed([texto]))).tolist()
