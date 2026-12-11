"""Cria o índice de busca: embeddings dos trechos em vigor, salvos no Chroma.

Uso:
    pip install -r requirements.txt
    python scripts/criar_indice.py

O que faz, passo a passo:
1. Lê normas/processadas/*/trechos.jsonl e fica só com os trechos "vigente"
   (em vigor). Revogados e redações anteriores ficam de fora da busca.
2. Descarta trechos que são só pontilhado ("§ 1º .......").
3. Para cada trecho monta um texto com contexto (norma, capítulo, caput...),
   veja rag/textos.py.
4. Transforma cada texto em embedding (lista de números que representa o
   sentido) com o modelo definido em rag/modelo.py.
5. Grava tudo em indice/chroma/ (o banco vetorial: um banco de dados feito para
   achar rapidamente os vetores mais parecidos com o da pergunta), junto com a
   citação pronta e os demais metadados (informações sobre o trecho).

O resultado (indice/chroma/) vai para o repositório, assim o app no Streamlit
Community Cloud não precisa recalcular nada: só carrega o banco e o modelo.
"""

import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from rag.busca import ARQUIVO_IMPRESSAO, COLECAO, PASTA_INDICE  # noqa: E402
from rag.modelo import MODELO, vetorizar_trechos  # noqa: E402
from rag.textos import (  # noqa: E402
    ORDEM_ESTRUTURA, carregar_trechos, e_vazio, impressao_digital, montar_textos,
)

CAMPOS = ("norma_id", "norma", "citacao", "anexo", "artigo", "paragrafo", "inciso",
          "alinea", "item", "situacao", "altera", "fonte_url", "data_consulta")


def metadados(t: dict) -> dict:
    # O Chroma só aceita texto, número ou booleano nos metadados (nada vazio).
    meta = {c: t[c] for c in CAMPOS if t.get(c) not in (None, "")}
    estrutura = " > ".join(t["estrutura"][k] for k in ORDEM_ESTRUTURA if t["estrutura"].get(k))
    if estrutura:
        meta["estrutura"] = estrutura
    return meta


def main():
    import chromadb
    from chromadb.config import Settings

    trechos = [t for t in carregar_trechos() if not e_vazio(t["texto"])]
    textos = montar_textos(trechos)
    print(f"{len(trechos)} trechos em vigor para vetorizar com {MODELO}")

    inicio = time.time()
    vetores = vetorizar_trechos([textos[t["id"]] for t in trechos])
    print(f"embeddings prontos em {time.time() - inicio:.0f} s")

    if PASTA_INDICE.exists():
        shutil.rmtree(PASTA_INDICE)
    cliente = chromadb.PersistentClient(
        path=str(PASTA_INDICE), settings=Settings(anonymized_telemetry=False)
    )
    colecao = cliente.create_collection(
        COLECAO,
        configuration={"hnsw": {"space": "cosine"}},
        metadata={"modelo": MODELO},
    )
    lote = 2000
    for i in range(0, len(trechos), lote):
        parte = trechos[i:i + lote]
        colecao.add(
            ids=[t["id"] for t in parte],
            embeddings=vetores[i:i + lote],
            documents=[t["texto"] for t in parte],
            metadatas=[metadados(t) for t in parte],
        )
    print(f"{colecao.count()} trechos gravados em {PASTA_INDICE.relative_to(RAIZ)}")
    ARQUIVO_IMPRESSAO.write_text(impressao_digital(textos) + "\n")
    print(f"impressão digital gravada em {ARQUIVO_IMPRESSAO.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
