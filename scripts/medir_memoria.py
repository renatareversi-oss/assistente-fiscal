"""Mede o pico de memória do app (modelo + índice + busca), sem a tela.

Uso:
    python scripts/medir_memoria.py

O Streamlit Community Cloud gratuito derruba o app quando ele passa de cerca
de 1 GB de memória. Este script carrega tudo o que o app carrega (Streamlit,
biblioteca do Claude, índice, modelo de embeddings, busca por palavras), faz
algumas buscas e mostra o pico de memória (RSS, a memória que o processo
realmente ocupa).
"""

import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PERGUNTAS = [
    "Quem recolhe o DIFAL na venda para consumidor final não contribuinte?",
    "Qual é a base de cálculo do diferencial de alíquotas?",
    "Qual guia usar para recolher o DIFAL e em que prazo?",
    "O ICMS incide sobre o transporte interestadual de passageiros?",
    "Empresa de outro estado precisa de inscrição estadual em São Paulo?",
]


def pico_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: KB


def main():
    import anthropic  # noqa: F401
    import streamlit  # noqa: F401

    print(f"bibliotecas carregadas: {pico_mb():.0f} MB")
    from rag.busca import buscar
    from rag.modelo import MODELO

    inicio = time.time()
    buscar(PERGUNTAS[0])
    print(f"modelo {MODELO} + índice carregados em {time.time() - inicio:.1f} s: {pico_mb():.0f} MB")
    for p in PERGUNTAS:
        inicio = time.time()
        buscar(p, k=8)
        print(f"  busca em {time.time() - inicio:.2f} s")
    print(f"PICO DE MEMÓRIA: {pico_mb():.0f} MB")


if __name__ == "__main__":
    main()
