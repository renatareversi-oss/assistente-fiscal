"""Mede a busca com as 30 perguntas de avaliacao/perguntas.jsonl.

Uso:
    python scripts/avaliar_busca.py        # resumo + perguntas que erraram
    python scripts/avaliar_busca.py -v     # mostra os 3 primeiros de cada pergunta

As 30 perguntas são um conjunto SEPARADO das 18 de scripts/testar_busca.py:
não use estas para escolher pesos ou modelos, senão o número deixa de medir
de verdade (fica "viciado" nas próprias perguntas).

Medidas:
- acerto@3 (principal): o trecho esperado aparece entre os 3 primeiros?
- acerto@5 e acerto@8 (8 é quantos trechos a resposta recebe no app).
- MRR (média de 1/posição do primeiro acerto; 1,0 = sempre em 1º lugar).

Regra de acerto: o id devolvido é igual ao esperado, ou é um "filho" dele
(ex.: esperado "art-52:par-2:item-1" aceita "art-52:par-2:item-1:ali-a").
Quando o esperado é um artigo inteiro (só o caput), vale só o caput, para
não contar como acerto um parágrafo que trata de outro assunto. Um esperado
terminado em ":*" aceita o artigo e qualquer parte dele.

Cada pergunta lista o dispositivo da lei federal E os equivalentes da lei
paulista e do RICMS, quando existem: citar qualquer um deles está correto.
"""

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from rag.busca import buscar  # noqa: E402

ARQUIVO = RAIZ / "avaliacao" / "perguntas.jsonl"
SO_ARTIGO = re.compile(r"^[^:]+:(anexo-[^:]+:)?(art|clausula)-[^:]+$")


def acertou(id_: str, esperados: list[str]) -> bool:
    for e in esperados:
        if e.endswith(":*"):
            if id_ == e[:-2] or id_.startswith(e[:-1]):
                return True
            continue
        if id_ == e:
            return True
        if not SO_ARTIGO.match(e) and id_.startswith(e + ":"):
            return True
    return False


def main():
    detalhado = "-v" in sys.argv
    perguntas = [json.loads(linha) for linha in ARQUIVO.open(encoding="utf-8")]
    a3 = a5 = a8 = 0
    rr = 0.0
    erros = []
    for p in perguntas:
        resultados = buscar(p["pergunta"], k=8)
        pos = next((i + 1 for i, r in enumerate(resultados) if acertou(r["id"], p["trechos_esperados"])), None)
        a3 += bool(pos and pos <= 3)
        a5 += bool(pos and pos <= 5)
        a8 += bool(pos)
        rr += 1 / pos if pos else 0
        if not pos or pos > 3:
            erros.append((p, pos, resultados[:3]))
        if detalhado:
            print(f"\n{p['n']:2}. {p['pergunta']}  -> posição {pos or 'fora dos 8'}")
            for i, r in enumerate(resultados[:3], 1):
                print(f"     {i}. {r['citacao']}")
    n = len(perguntas)
    print(f"\n{n} perguntas")
    print(f"acerto@3: {a3}/{n} ({100 * a3 / n:.0f}%)")
    print(f"acerto@5: {a5}/{n} ({100 * a5 / n:.0f}%)")
    print(f"acerto@8: {a8}/{n} ({100 * a8 / n:.0f}%)")
    print(f"MRR:      {rr / n:.2f}")
    if erros and not detalhado:
        print("\nFora dos 3 primeiros:")
        for p, pos, top in erros:
            print(f"  {p['n']:2}. {p['pergunta']} (posição: {pos or 'fora dos 8'})")
            print(f"      esperado: {', '.join(p['trechos_esperados'])}")
            print(f"      1º lugar: {top[0]['citacao'] if top else '-'}")


if __name__ == "__main__":
    main()
