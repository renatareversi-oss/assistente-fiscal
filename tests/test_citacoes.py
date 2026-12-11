"""Testes das citações geradas pela base de normas.

Rodar:
    pip install pytest
    python -m pytest tests/

Há dois tipos de teste:
1. Testes do "montador" (scripts/trechos.py) com textos pequenos inventados,
   que mostram as regras de numeração (alínea dentro de item e vice-versa).
2. Testes dos arquivos já processados (normas/processadas/), com citações
   conferidas à mão no site oficial. Se o site mudar o texto, ajuste aqui.
"""

import json
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from bs4 import BeautifulSoup  # noqa: E402

from ler_planalto import fracao_riscada  # noqa: E402
from trechos import Montador  # noqa: E402

NORMA = {"id": "teste", "citacao_curta": "Norma Teste"}


def montar(linhas):
    m = Montador(NORMA)
    for linha in linhas:
        m.texto(linha, anterior=False, url="x")
    return [t.citacao for t in m.trechos]


# --- 1. Regras de numeração -----------------------------------------------------

def test_sp_item_acima_de_alinea():
    """RICMS/SP: § > item > alínea."""
    citacoes = montar([
        "Artigo 52 - As alíquotas são:",
        "§ 2º - Nas operações com importados:",
        "1 - a alíquota de 4% será aplicada quando:",
        "a) não tenham sido industrializados;",
        "b) tenham conteúdo de importação acima de 40%;",
        "2 - a alíquota de 4% não será aplicada:",
        "a) sem similar nacional;",
    ])
    assert citacoes[2:] == [
        "Norma Teste, art. 52, § 2º, item 1",
        'Norma Teste, art. 52, § 2º, item 1, alínea "a"',
        'Norma Teste, art. 52, § 2º, item 1, alínea "b"',
        "Norma Teste, art. 52, § 2º, item 2",
        'Norma Teste, art. 52, § 2º, item 2, alínea "a"',
    ]


def test_federal_alinea_acima_de_item():
    """Leis federais: inciso > alínea > item."""
    citacoes = montar([
        "Art. 1º Considera-se:",
        "I - operação:",
        "a) a saída de mercadoria:",
        "1. para outro estado;",
        "2. para o exterior;",
        "b) o fornecimento de alimentação;",
        "II - prestação.",
    ])
    assert citacoes[1:] == [
        "Norma Teste, art. 1º, inciso I",
        'Norma Teste, art. 1º, inciso I, alínea "a"',
        'Norma Teste, art. 1º, inciso I, alínea "a", item 1',
        'Norma Teste, art. 1º, inciso I, alínea "a", item 2',
        'Norma Teste, art. 1º, inciso I, alínea "b"',
        "Norma Teste, art. 1º, inciso II",
    ]


def test_rotulo_com_letra_separada_por_espacos():
    citacoes = montar([
        "Artigo 254 - A - O contribuinte de outra unidade federada...",
        "Parágrafo único - Os débitos...",
        "Artigo 255 - A guia será entregue...",  # "A" aqui é artigo definido, não sufixo
        "§ 3º - A - Poderá ser exigido...",
    ])
    assert citacoes == [
        "Norma Teste, art. 254-A",
        "Norma Teste, art. 254-A, parágrafo único",
        "Norma Teste, art. 255",
        "Norma Teste, art. 255, § 3º-A",
    ]


def test_riscado_por_css_conta_como_redacao_antiga():
    html = ('<p><span style="font-family: Arial; text-decoration:line-through">'
            "d) a partir de 1º de janeiro de 2011</span></p>")
    p = BeautifulSoup(html, "lxml").p
    assert fracao_riscada(p) == 1.0


# --- 2. Base processada -----------------------------------------------------------

def carregar(norma_id):
    caminho = RAIZ / "normas" / "processadas" / norma_id / "trechos.jsonl"
    return [json.loads(linha) for linha in caminho.open(encoding="utf-8")]


def vigentes_por_citacao(norma_id):
    return Counter(t["citacao"] for t in carregar(norma_id) if t["situacao"] == "vigente")


def test_ricms_art_52_aliquota_4_por_cento():
    textos = {t["citacao"]: t["texto"] for t in carregar("ricms-sp-2000") if t["situacao"] == "vigente"}
    cit = 'RICMS/SP (Decreto 45.490/2000), art. 52, § 2º, item 1, alínea "a"'
    assert textos[cit].startswith("a) não tenham sido submetidos a processo de industrialização")
    cit = 'RICMS/SP (Decreto 45.490/2000), art. 52, § 2º, item 2, alínea "c"'
    assert textos[cit].startswith("c) gás natural importado")


def test_ricms_art_254_A():
    cont = vigentes_por_citacao("ricms-sp-2000")
    assert cont["RICMS/SP (Decreto 45.490/2000), art. 254-A"] == 1
    assert cont["RICMS/SP (Decreto 45.490/2000), art. 254-A, parágrafo único"] == 1


def test_lc87_art_33_so_uma_redacao_vigente():
    vig = [t for t in carregar("lc-87-1996")
           if t["citacao"] == 'LC 87/1996, art. 33, inciso II, alínea "d"' and t["situacao"] == "vigente"]
    assert len(vig) == 1
    assert "2033" in vig[0]["texto"]


def test_normas_federais_sem_citacao_vigente_repetida():
    for norma in ("lc-87-1996", "ec-87-2015", "lc-190-2022", "convenio-icms-236-2021"):
        repetidas = [c for c, n in vigentes_por_citacao(norma).items() if n > 1]
        assert repetidas == [], f"{norma}: {repetidas}"


# Citações vigentes que ainda se repetem nas normas de SP (casos isolados de
# formatação do site, ex.: RICMS arts. 395-H e 426). Este limite só pode
# DIMINUIR: se o número subir, alguma mudança no leitor criou citações
# ambíguas novas.
LIMITE_REPETIDAS = {"ricms-sp-2000": 27, "lei-sp-6374-1989": 1}


def test_sp_citacoes_repetidas_nao_aumentam():
    for norma, limite in LIMITE_REPETIDAS.items():
        repetidas = [c for c, n in vigentes_por_citacao(norma).items() if n > 1]
        assert len(repetidas) <= limite, f"{norma}: {len(repetidas)} citações repetidas (limite {limite})"


def vigentes(norma_id, citacao):
    return [t for t in carregar(norma_id) if t["situacao"] == "vigente" and t["citacao"] == citacao]


def test_ricms_caputs_antigos_em_azul_viram_redacao_anterior():
    """O site mostra a redação antiga destes artigos em azul, sem a classe "revogado"."""
    casos = {
        "art. 250": "poderão ser efetuadas por sistema eletrônico",
        "art. 254": "Salvo disposição em contrário, o contribuinte deverá entregar",
        "art. 465": "Nas operações com mercadoria realizadas a título de consignação mercantil",
    }
    for artigo, inicio in casos.items():
        vig = vigentes("ricms-sp-2000", f"RICMS/SP (Decreto 45.490/2000), {artigo}")
        assert len(vig) == 1, artigo
        assert inicio in vig[0]["texto"], artigo


def test_ricms_disposicoes_transitorias_tem_citacao_propria():
    cit = "RICMS/SP (Decreto 45.490/2000), art. 7º das Disposições Transitórias (DDTT)"
    vig = vigentes("ricms-sp-2000", cit)
    assert len(vig) == 1
    assert vig[0]["id"] == "ricms-sp-2000:ddtt-art-7"
    # e o art. 7º do corpo do regulamento continua sendo o da não incidência
    corpo = vigentes("ricms-sp-2000", "RICMS/SP (Decreto 45.490/2000), art. 7º")
    assert len(corpo) == 1 and "não incide" in corpo[0]["texto"]


def test_ricms_anexo_xv_repetido_na_pagina_aparece_uma_vez():
    vig = vigentes("ricms-sp-2000", "RICMS/SP (Decreto 45.490/2000), Anexo XV, art. 1º")
    assert len(vig) == 1


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
