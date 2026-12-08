"""Testes do montador de trechos (scripts/trechos.py).

Cada teste dá ao montador algumas linhas de texto de lei, como se viessem do
site oficial, e confere a citação, o id e a situação (vigente, revogado ou
redação anterior) de cada trecho gerado.

Rodar: python -m pytest tests/test_trechos.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from trechos import Montador  # noqa: E402

NORMA = {"id": "teste", "citacao_curta": "Norma"}


def montar(linhas, anterior=(), unidade="art."):
    """Monta os trechos. `anterior` lista as posições das linhas riscadas."""
    m = Montador(NORMA, unidade_artigo=unidade)
    for i, linha in enumerate(linhas):
        m.texto(linha, anterior=i in anterior, url="https://exemplo")
    return m.trechos


# --- Artigo -----------------------------------------------------------------

def test_artigo_usa_ordinal_ate_o_nono_e_numero_depois():
    t = montar(["Art. 9º Texto do nono.", "Art. 10. Texto do décimo."])
    assert [x.citacao for x in t] == ["Norma, art. 9º", "Norma, art. 10"]
    assert [x.id for x in t] == ["teste:art-9", "teste:art-10"]


def test_artigo_com_letra():
    t = montar(["Artigo 10-A - É ainda contribuinte do imposto..."])
    assert t[0].citacao == "Norma, art. 10-A"
    assert t[0].id == "teste:art-10-A"


def test_artigo_definido_a_nao_vira_letra_do_artigo():
    t = montar(["Artigo 5º - A empresa deverá emitir nota fiscal."])
    assert t[0].citacao == "Norma, art. 5º"


def test_clausula_de_convenio_por_extenso():
    t = montar(["Cláusula décima primeira Este convênio entra em vigor..."], unidade="cláusula")
    assert t[0].citacao == "Norma, cláusula décima primeira"
    assert t[0].id == "teste:clausula-décima-primeira"


# --- Parágrafo ----------------------------------------------------------------

def test_paragrafo_unico():
    t = montar(["Art. 3º O imposto não incide sobre:", "Parágrafo único. Equipara-se..."])
    assert t[1].citacao == "Norma, art. 3º, parágrafo único"
    assert t[1].id == "teste:art-3:par-unico"


def test_novo_paragrafo_fecha_os_incisos_do_anterior():
    t = montar([
        "Art. 4º Contribuinte é:",
        "§ 1º É também contribuinte:",
        "I - quem importa;",
        "§ 2º É ainda contribuinte o remetente.",
    ])
    assert t[2].citacao == "Norma, art. 4º, § 1º, inciso I"
    assert t[3].citacao == "Norma, art. 4º, § 2º"


# --- Inciso -------------------------------------------------------------------

def test_incisos_do_caput_e_continuacao_de_linha():
    t = montar([
        "Art. 12. Considera-se ocorrido o fato gerador:",
        "I - da saída de mercadoria;",
        "continuação do texto do inciso I",
        "II - do fornecimento de alimentação.",
    ])
    assert [x.citacao for x in t] == [
        "Norma, art. 12", "Norma, art. 12, inciso I", "Norma, art. 12, inciso II",
    ]
    assert t[1].texto.endswith("continuação do texto do inciso I")


# --- Revogado e redação anterior --------------------------------------------------

def test_inciso_revogado():
    t = montar(["Art. 2º O imposto incide sobre:", "I - operações;", "II - (Revogado)."])
    assert [x.situacao for x in t] == ["vigente", "vigente", "revogado"]


def test_artigo_com_letra_revogado():
    t = montar(["Artigo 109 - A - Revogado pela Lei 10.619/00, de 19-07-2000."])
    assert t[0].citacao == "Norma, art. 109-A"
    assert t[0].situacao == "revogado"


def test_redacao_anterior_fica_separada_da_vigente():
    t = montar(
        ["Art. 33. Na aplicação do art. 20:", "d) a partir de 2011;", "d) a partir de 2033;"],
        anterior={1},
    )
    antiga, atual = t[1], t[2]
    assert antiga.situacao == "redacao_anterior"
    assert antiga.citacao == 'Norma, art. 33, alínea "d" (redação anterior)'
    assert antiga.id == "teste:art-33:ali-d:anterior"
    assert atual.situacao == "vigente"
    assert atual.id == "teste:art-33:ali-d"


def test_azul_que_repete_posicao_vira_redacao_anterior():
    """Parágrafo azul (SEFAZ-SP) que repete um dispositivo já visto é redação antiga;
    parágrafo azul que abre um dispositivo novo continua vigente."""
    m = Montador(NORMA)
    m.texto("Artigo 254 - Texto atual.", anterior=False, url="x")
    m.texto("§ 1º - Parágrafo atual.", anterior=False, url="x")
    m.texto("Artigo 254 - Texto antigo.", anterior=False, url="x", azul="azul_ini")
    m.texto("§ 2º - Parágrafo novo, também em azul.", anterior=False, url="x", azul="azul_ini")
    assert [t.situacao for t in m.trechos] == ["vigente", "vigente", "redacao_anterior", "vigente"]


def test_disposicoes_transitorias_tem_numeracao_propria():
    t = montar(["Artigo 7º - O imposto não incide sobre:", "Artigo 7º (DDTT) - O estabelecimento..."])
    assert [x.citacao for x in t] == ["Norma, art. 7º", "Norma, art. 7º das Disposições Transitórias (DDTT)"]
    assert [x.id for x in t] == ["teste:art-7", "teste:ddtt-art-7"]
