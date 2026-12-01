"""Testa a busca com perguntas de DIFAL cujas respostas já conhecemos.

Uso:
    python scripts/testar_busca.py          # resumo + 5 primeiros de cada pergunta
    python scripts/testar_busca.py -q       # só o resumo

Para cada pergunta, listamos os trechos que uma boa busca deveria trazer.
Medimos:
- acerto@5: a busca trouxe pelo menos um trecho esperado entre os 5 primeiros?
- posição média: em que lugar apareceu o primeiro trecho esperado.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.busca import buscar  # noqa: E402

# (pergunta, prefixos de id considerados corretos)
CASOS = [
    ("Quem deve recolher o DIFAL na venda para consumidor final não contribuinte em outro estado?",
     ["lc-87-1996:art-4:par-2", "convenio-icms-236-2021:clausula-primeira:par-1",
      "lc-190-2022:art-1:altera-lc-87-1996-art-4-2", "lei-sp-6374-1989:art-7:par-2",
      "ricms-sp-2000:art-10-A"]),
    ("Na compra interestadual para uso e consumo por empresa contribuinte, quem paga o diferencial de alíquota?",
     ["lc-87-1996:art-4:par-2:inc-I", "lc-190-2022:art-1:altera-lc-87-1996-art-4-2-inciso-i",
      "ricms-sp-2000:art-2:inc-VI", "ricms-sp-2000:art-2:par-5", "lei-sp-6374-1989:art-2:par-5",
      "lc-87-1996:art-12:inc-XV"]),
    ("Como se calcula o DIFAL? Qual alíquota uso para o estado de destino e qual para a origem?",
     ["convenio-icms-236-2021:clausula-segunda", "lc-87-1996:art-13:par-3", "lc-87-1996:art-13:par-6",
      "lc-87-1996:art-13:par-7", "lc-190-2022:art-1:altera-lc-87-1996-art-13", "ricms-sp-2000:art-56",
      "lei-sp-6374-1989:art-24:par-8"]),
    ("Qual é a base de cálculo do diferencial de alíquotas?",
     ["convenio-icms-236-2021:clausula-segunda:par-1", "lc-87-1996:art-13:inc-IX", "lc-87-1996:art-13:inc-X",
      "lc-87-1996:art-13:par-3", "ricms-sp-2000:art-56", "lc-190-2022:art-1:altera-lc-87-1996-art-13"]),
    ("Qual é o local da operação para cobrança do DIFAL?",
     ["lc-87-1996:art-11:inc-V", "convenio-icms-236-2021:clausula-primeira:par-2",
      "lc-190-2022:art-1:altera-lc-87-1996-art-11-inciso-v", "lei-sp-6374-1989:art-23:inc-VI",
      "ricms-sp-2000:art-36:inc-VI"]),
    ("Quando ocorre o fato gerador do DIFAL na venda a não contribuinte de outro estado?",
     ["lc-87-1996:art-12:inc-XVI", "lc-190-2022:art-1:altera-lc-87-1996-art-12-inciso-xvi",
      "lei-sp-6374-1989:art-2:inc-XVIII", "ricms-sp-2000:art-2:inc-XVII"]),
    ("Qual guia usar para recolher o DIFAL e em que prazo?",
     ["convenio-icms-236-2021:clausula-quinta", "convenio-icms-236-2021:clausula-sexta:par-2",
      "ricms-sp-2000:art-61:par-18"]),
    ("Empresa de outro estado precisa ter inscrição estadual em São Paulo para pagar o DIFAL?",
     ["convenio-icms-236-2021:clausula-sexta", "ricms-sp-2000:art-10-A"]),
    ("O DIFAL incide sobre o serviço de transporte interestadual de passageiros?",
     ["lc-87-1996:art-11:par-8", "convenio-icms-236-2021:clausula-primeira:par-3",
      "lc-190-2022:art-1:altera-lc-87-1996-art-11-8"]),
    ("O adicional do fundo de combate à pobreza entra no DIFAL?",
     ["convenio-icms-236-2021:clausula-segunda:par-4", "convenio-icms-236-2021:clausula-quinta:par-2"]),
    ("A partir de quando a LC 190/2022 passou a produzir efeitos?",
     ["lc-190-2022:art-3", "lc-87-1996:art-24-A:par-4", "lc-190-2022:art-1:altera-lc-87-1996-art-24-a-4",
      "convenio-icms-236-2021:clausula-décima-primeira"]),
    ("Optante do Simples Nacional paga diferencial de alíquota na compra de outro estado?",
     ["ricms-sp-2000:art-2:inc-VI", "ricms-sp-2000:art-2:par-5", "ricms-sp-2000:art-117",
      "lei-sp-6374-1989:art-2"]),
    ("O crédito das operações anteriores pode ser abatido no cálculo do DIFAL?",
     ["convenio-icms-236-2021:clausula-terceira", "lc-87-1996:art-20-A",
      "lc-190-2022:art-1:altera-lc-87-1996-art-20-a"]),
    ("Benefício fiscal de redução de base de cálculo vale também para o DIFAL?",
     ["convenio-icms-236-2021:clausula-segunda:par-5"]),
    ("Se a mercadoria for entregue em estado diferente do estado do comprador, para qual estado vai o DIFAL?",
     ["lc-87-1996:art-11:par-7", "lc-190-2022:art-1:altera-lc-87-1996-art-11-7",
      "lei-sp-6374-1989:art-23:par-5", "ricms-sp-2000:art-36:par-5"]),
    ("Os estados precisam manter um portal com as informações para apurar o DIFAL?",
     ["lc-87-1996:art-24-A", "lc-190-2022:art-1:altera-lc-87-1996-art-24-a"]),
    ("Qual era o percentual do DIFAL devido ao estado de destino em 2017?",
     ["ricms-sp-2000:art-35", "ec-87-2015:art-2:altera-adct-art-99"]),
    ("Quais documentos fiscais devem acobertar as vendas com DIFAL?",
     ["convenio-icms-236-2021:clausula-quarta"]),
]


def correto(id_: str, esperados: list[str]) -> bool:
    return any(id_ == e or id_.startswith(e + ":") for e in esperados)


def main():
    silencioso = "-q" in sys.argv
    acertos, posicoes = 0, []
    for pergunta, esperados in CASOS:
        resultados = buscar(pergunta, k=10)
        pos = next((i + 1 for i, r in enumerate(resultados) if correto(r["id"], esperados)), None)
        if pos and pos <= 5:
            acertos += 1
        posicoes.append(pos or 11)
        if not silencioso:
            print(f"\n### {pergunta}\n    primeiro trecho esperado na posição: {pos or 'fora dos 10'}")
            for i, r in enumerate(resultados[:5], 1):
                marca = "✔" if correto(r["id"], esperados) else " "
                print(f"  {marca} {i}. [{r['pontos']:5.2f}] {r['citacao']}")
                print(f"       {r['texto'][:140]}")
    print(f"\nacerto@5: {acertos}/{len(CASOS)}   posição média do 1º correto: "
          f"{sum(posicoes) / len(posicoes):.1f} (11 = não achou)")


if __name__ == "__main__":
    main()
