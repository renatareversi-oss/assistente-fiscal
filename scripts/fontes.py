"""Catálogo das normas usadas pelo assistente.

Cada entrada diz de onde a norma vem (fonte oficial), como ela deve ser
citada e qual leitor (parser) sabe transformá-la em trechos citáveis.
"""

SEFAZ_SP = "https://legislacao.fazenda.sp.gov.br"

NORMAS = [
    {
        "id": "ricms-sp-2000",
        "titulo": "Regulamento do ICMS do Estado de São Paulo (RICMS/2000)",
        "ato": "Decreto estadual 45.490, de 30 de novembro de 2000",
        "citacao_curta": "RICMS/SP (Decreto 45.490/2000)",
        "esfera": "estadual (SP)",
        "orgao_fonte": "Secretaria da Fazenda e Planejamento do Estado de São Paulo (SEFAZ-SP)",
        "parser": "sefaz_sp",
        "paginas": [f"{SEFAZ_SP}/Paginas/textoricms.aspx"],
        # O texto integral começa com um índice; o regulamento em si começa aqui.
        "marcador_inicio": "LIVRO I -",
    },
    {
        "id": "lei-sp-6374-1989",
        "titulo": "Lei estadual 6.374/1989 (lei do ICMS de São Paulo)",
        "ato": "Lei estadual 6.374, de 1º de março de 1989",
        "citacao_curta": "Lei SP 6.374/1989",
        "esfera": "estadual (SP)",
        "orgao_fonte": "Secretaria da Fazenda e Planejamento do Estado de São Paulo (SEFAZ-SP)",
        "parser": "sefaz_sp",
        # A lei é publicada em várias páginas; o índice abaixo lista todas, em ordem.
        "indice": f"{SEFAZ_SP}/Paginas/ind_6374.aspx",
        "padrao_paginas": r"^/Paginas/[Ll]ei\d{3}[A-Za-z0-9_-]*\.aspx$",
    },
    # As normas abaixo vêm do Planalto e do CONFAZ, que recusam acessos de
    # fora do Brasil. Os arquivos HTML são salvos manualmente pelo navegador
    # e colocados em normas/originais/<id>/.
    {
        "id": "lc-87-1996",
        "titulo": "Lei Complementar 87/1996 (Lei Kandir), texto compilado",
        "ato": "Lei Complementar federal 87, de 13 de setembro de 1996",
        "citacao_curta": "LC 87/1996",
        "esfera": "federal",
        "orgao_fonte": "Presidência da República (Planalto)",
        "parser": "planalto",
        "paginas": ["https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp87.htm"],
        "manual": True,
    },
    {
        "id": "ec-87-2015",
        "titulo": "Emenda Constitucional 87/2015",
        "ato": "Emenda Constitucional 87, de 16 de abril de 2015",
        "citacao_curta": "EC 87/2015",
        "esfera": "federal",
        "orgao_fonte": "Presidência da República (Planalto)",
        "parser": "planalto",
        "paginas": ["https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc87.htm"],
        "manual": True,
    },
    {
        "id": "lc-190-2022",
        "titulo": "Lei Complementar 190/2022",
        "ato": "Lei Complementar federal 190, de 4 de janeiro de 2022",
        "citacao_curta": "LC 190/2022",
        "esfera": "federal",
        "orgao_fonte": "Presidência da República (Planalto)",
        "parser": "planalto",
        "paginas": ["https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp190.htm"],
        "manual": True,
    },
    {
        "id": "convenio-icms-236-2021",
        "titulo": "Convênio ICMS 236/2021",
        "ato": "Convênio ICMS 236, de 27 de dezembro de 2021 (CONFAZ)",
        "citacao_curta": "Convênio ICMS 236/2021",
        "esfera": "nacional (CONFAZ)",
        "orgao_fonte": "Conselho Nacional de Política Fazendária (CONFAZ)",
        "parser": "planalto",
        "paginas": ["https://www.confaz.fazenda.gov.br/legislacao/convenios/2021/CV236_21"],
        "manual": True,
    },
]


def por_id(norma_id: str) -> dict:
    for n in NORMAS:
        if n["id"] == norma_id:
            return n
    raise KeyError(norma_id)
