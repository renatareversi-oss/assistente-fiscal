"""Modelo de embeddings usado para transformar textos em vetores.

Embedding (em termos simples): uma lista de números que representa o
*sentido* de um texto. Textos com sentido parecido viram listas de números
parecidas, mesmo que usem palavras diferentes ("DIFAL" e "diferencial de
alíquota", por exemplo).

Usamos o modelo multilingual-e5 (gratuito, roda no próprio computador, sem
chave de API) no formato ONNX (um formato de modelo que roda rápido em CPU sem
precisar do PyTorch, que é pesado demais para a hospedagem gratuita).

Para economizar memória, o modelo roda direto no onnxruntime e o texto é
cortado em "tokens" (pedaços de palavra que o modelo entende) com o
SentencePiece. O tokenizador que vinha junto (tokenizer.json, usado pela
biblioteca fastembed) ocupava sozinho cerca de 280 MB de memória; o
SentencePiece faz exatamente os mesmos cortes (conferido nos 11 mil trechos)
com poucos MB.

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
#
# Padrão: e5-small QUANTIZADO. "Quantizar" é guardar os números do modelo com
# menos precisão (8 bits em vez de 32), o que reduz o arquivo de ~470 MB para
# ~118 MB e a memória usada pelo app de ~740 MB para ~430 MB. Os vetores
# continuam quase iguais aos do modelo completo (semelhança de 0,996). Isso é
# o que faz o app caber no limite de ~1 GB do Streamlit Community Cloud.
MODELO = os.environ.get("MODELO_EMBEDDINGS", "intfloat/multilingual-e5-small-quantizado")

# Versões ONNX publicadas no Hugging Face para cada modelo e5 que testamos:
# nome -> (repositório, tamanho do vetor, tamanho em GB, arquivo do modelo)
_MODELOS_E5 = {
    "intfloat/multilingual-e5-small-quantizado": (
        "Xenova/multilingual-e5-small", 384, 0.12, "onnx/model_quantized.onnx"),
    "intfloat/multilingual-e5-small": ("Xenova/multilingual-e5-small", 384, 0.47, "onnx/model.onnx"),
    "intfloat/multilingual-e5-base": ("Xenova/multilingual-e5-base", 768, 1.11, "onnx/model.onnx"),
}

PASTA_CACHE = Path(os.environ.get("PASTA_MODELOS", RAIZ / ".cache" / "modelos"))
MAX_TOKENS = 512  # o e5 lê no máximo 512 tokens; o resto do texto é ignorado

# Números especiais do vocabulário do e5 (o mesmo do XLM-RoBERTa): início e fim
# de texto, preenchimento e "palavra desconhecida".
_INICIO, _PREENCHE, _FIM, _DESCONHECIDO = 0, 1, 2, 3


@lru_cache(maxsize=1)
def carregar_modelo():
    """Carrega o modelo e o tokenizador (baixa do Hugging Face na primeira vez)."""
    import onnxruntime as ort
    import sentencepiece as spm
    from huggingface_hub import hf_hub_download

    if MODELO not in _MODELOS_E5:
        raise ValueError(f"Modelo desconhecido: {MODELO}. Opções: {', '.join(_MODELOS_E5)}")
    repo, _dim, _tamanho, arquivo = _MODELOS_E5[MODELO]
    baixar = lambda nome: hf_hub_download(repo, nome, cache_dir=str(PASTA_CACHE))  # noqa: E731
    tokenizador = spm.SentencePieceProcessor(model_file=baixar("sentencepiece.bpe.model"))
    opcoes = ort.SessionOptions()
    opcoes.enable_cpu_mem_arena = False  # devolve a memória depois de cada lote
    sessao = ort.InferenceSession(baixar(arquivo), opcoes, providers=["CPUExecutionProvider"])
    return tokenizador, sessao


def _tokens(tokenizador, texto: str) -> list[int]:
    # O SentencePiece numera as peças a partir de 0; o vocabulário do e5 tem
    # 4 números especiais no começo, por isso o deslocamento de 1 (e a peça
    # desconhecida 0 vira o número 3).
    pecas = [(i + 1) if i else _DESCONHECIDO for i in tokenizador.encode(texto)]
    return [_INICIO] + pecas[: MAX_TOKENS - 2] + [_FIM]


def _vetorizar(textos: list[str], lote: int = 32) -> list[list[float]]:
    import numpy as np

    tokenizador, sessao = carregar_modelo()
    entradas = {e.name for e in sessao.get_inputs()}
    vetores = []
    for i in range(0, len(textos), lote):
        ids = [_tokens(tokenizador, t) for t in textos[i:i + lote]]
        largura = max(len(x) for x in ids)
        matriz = np.full((len(ids), largura), _PREENCHE, dtype=np.int64)
        mascara = np.zeros((len(ids), largura), dtype=np.int64)
        for j, x in enumerate(ids):
            matriz[j, : len(x)] = x
            mascara[j, : len(x)] = 1
        dados = {"input_ids": matriz, "attention_mask": mascara}
        if "token_type_ids" in entradas:
            dados["token_type_ids"] = np.zeros_like(matriz)
        saida = sessao.run(None, dados)[0]  # um vetor por token
        # Média dos vetores dos tokens (sem contar o preenchimento) e
        # normalização para comprimento 1, como o e5 pede.
        m = mascara[..., None].astype(np.float64)
        media = (saida * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
        media /= np.linalg.norm(media, axis=1, keepdims=True)
        vetores.extend(media.astype(np.float32).tolist())
    return vetores


def _usa_prefixo() -> bool:
    return "e5" in MODELO


def vetorizar_trechos(textos: list[str], lote: int = 1) -> list[list[float]]:
    """Transforma trechos de norma em vetores.

    Um trecho por vez (lote=1), de propósito: no modelo quantizado, juntar
    textos de tamanhos diferentes num lote muda um pouco o vetor de cada um
    (o "preenchimento" dos textos curtos entra na conta da quantização), e a
    pergunta é sempre vetorizada sozinha. Um por vez deixa trechos e perguntas
    na mesma condição e, sem preenchimento, ainda fica mais rápido.
    """
    if _usa_prefixo():
        textos = ["passage: " + t for t in textos]
    return _vetorizar(textos, lote)


def vetorizar_pergunta(pergunta: str) -> list[float]:
    """Transforma a pergunta do usuário em vetor."""
    texto = ("query: " + pergunta) if _usa_prefixo() else pergunta
    return _vetorizar([texto])[0]
