"""Leitor das páginas do Planalto (leis federais) e do CONFAZ (convênios do ICMS).

Nesses sites, a redação antiga de um dispositivo aparece riscada (tags <strike>,
<s> ou <del>) logo antes ou depois da redação atual. Cabeçalhos (CAPÍTULO,
SEÇÃO...) aparecem centralizados.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, Tag

from ler_sefaz_sp import limpar, linhas_do_elemento
from trechos import RE_ARTIGO, RE_CLAUSULA, RE_TITULO

TAGS_RISCADO = ("strike", "s", "del")
IGNORAR = re.compile(
    r"^(Presid[êe]ncia da Rep[úu]blica|Casa Civil|Secretaria-Geral|Subchefia para Assuntos Jur[íi]dicos"
    r"|Mensagem de veto|Vig[êe]ncia|Texto compilado|Regulamento|Convers[ãa]o da Medida|Este texto n[ãa]o substitui"
    r"|\(Vide\b|Vide\b|Produção de efeitos|Publicado no DOU|Publicado no D\.O\.U)",
    re.I,
)
FIM = re.compile(r"^(Bras[íi]lia\s*,|Bras[íi]lia\s*-\s*DF|Presidente do CONFAZ)", re.I)


RE_LINHA_RISCADA = re.compile(r"text-decoration[^;]*line-through", re.I)


def riscado(tag) -> bool:
    """O Planalto risca a redação antiga de dois jeitos: com as tags <strike>,
    <s> ou <del>, ou só com estilo CSS (style="text-decoration:line-through")."""
    return isinstance(tag, Tag) and (
        tag.name in TAGS_RISCADO or bool(RE_LINHA_RISCADA.search(tag.get("style") or ""))
    )


def fracao_riscada(el: Tag) -> float:
    total = len(limpar(el.get_text(" ")))
    if not total:
        return 0.0
    if riscado(el) or el.find_parent(riscado):
        return 1.0
    riscados = sum(len(limpar(t.get_text(" "))) for t in el.find_all(riscado)
                   if not t.find_parent(riscado))
    return riscados / total


def centralizado(el: Tag) -> bool:
    alvo = [el, *el.find_all(True, recursive=False)]
    for x in alvo:
        if (x.get("align") or "").lower() == "center":
            return True
        if re.search(r"text-align\s*:\s*center", x.get("style") or "", re.I):
            return True
    return False


def blocos(html: str):
    soup = BeautifulSoup(html, "lxml")
    for lixo in soup.find_all(["script", "style", "head", "title"]):
        lixo.decompose()
    corpo = soup.body or soup
    iniciou = False   # começa no primeiro artigo/cláusula ou na ementa/preâmbulo
    terminou = False
    for el in corpo.find_all("p"):
        if terminou:
            break
        anterior = fracao_riscada(el) >= 0.8
        for linha in linhas_do_elemento(el):
            if IGNORAR.match(linha):
                continue
            if FIM.match(linha) and iniciou and not anterior:
                terminou = True
                break
            eh_dispositivo = RE_ARTIGO.match(linha) or RE_CLAUSULA.match(linha)
            if not iniciou:
                if eh_dispositivo or RE_TITULO.match(linha):
                    iniciou = True
                else:
                    continue
            if anterior:
                yield "anterior", linha
            elif RE_TITULO.match(linha) and (centralizado(el) or linha.upper() == linha) and len(linha) < 200:
                yield "titulo", linha
            elif centralizado(el) and linha.upper() == linha and not eh_dispositivo and len(linha) < 200:
                yield "titulo", linha
            else:
                yield "texto", linha
