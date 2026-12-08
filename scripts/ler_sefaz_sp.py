"""Leitor das páginas de legislação da SEFAZ-SP (legislacao.fazenda.sp.gov.br).

O site marca cada parágrafo do HTML com uma "classe" (etiqueta de estilo):
    - centro                                   -> cabeçalho (LIVRO, TÍTULO, CAPÍTULO...)
    - revogado, sefazElement-TextoRevogado     -> redação antiga, já substituída
    - nota, sefazElement-NotaRemissiva, NOTA   -> nota do site, não é texto da norma
    - demais                                   -> texto em vigor
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, NavigableString, Tag

from trechos import RE_TITULO

CLASSES_ANTERIOR = {"revogado", "sefazelement-textorevogado"}
CLASSES_NOTA = {"nota", "sefazelement-notaremissiva"}
LIXO = re.compile(r"[​‌‍﻿]")


def limpar(texto: str) -> str:
    texto = LIXO.sub("", texto).replace("\xa0", " ")
    return re.sub(r"[ \t\r\n]+", " ", texto).strip()


def linhas_do_elemento(el: Tag) -> list[str]:
    """Texto do elemento, quebrando nas tags <br> (que separam dispositivos)."""
    partes, atual = [], []
    for d in el.descendants:
        if isinstance(d, Tag) and d.name == "br":
            partes.append("".join(atual))
            atual = []
        elif type(d) is NavigableString and d.parent.name not in ("script", "style"):
            atual.append(str(d))
    partes.append("".join(atual))
    return [x for x in (limpar(p) for p in partes) if x]


RE_AZUL = re.compile(r"color\s*:\s*#0000cc", re.I)


def fracao_azul(p: Tag) -> float:
    """Quanto do parágrafo está em azul (cor #0000cc).

    Em alguns artigos o site da SEFAZ-SP mostra a redação antiga em azul e
    itálico, sem a classe "revogado" (ex.: RICMS arts. 250, 254 e 465). Mas o
    azul também aparece em texto vigente, por isso ele sozinho não decide:
    veja Montador.texto (parâmetro azul).
    """
    total = len(p.get_text("", strip=True))
    if not total:
        return 0.0
    azul = sum(len(t.get_text("", strip=True)) for t in p.find_all(style=RE_AZUL)
               if not t.find_parent(style=RE_AZUL))
    return azul / total


def tipo_do_paragrafo(p: Tag) -> str:
    classes = {c.lower() for c in p.get("class", [])}
    if classes & CLASSES_ANTERIOR:
        return "anterior"
    if classes & CLASSES_NOTA:
        return "nota"
    if "centro" in classes:
        return "titulo"
    return "texto"


def eh_linha_de_indice(tr: Tag) -> bool:
    """Linhas de tabelas de índice (links para outras páginas de artigos)."""
    for a in tr.find_all("a"):
        if re.match(r"^\s*Artigos?\b", a.get_text()) or "tabulacao" in " ".join(
            c for td in tr.find_all("td") for c in td.get("class", [])
        ):
            return True
    return any("tabulacao" in c for td in tr.find_all("td") for c in td.get("class", []))


def blocos(html: str, marcador_inicio: str | None = None):
    """Gera (tipo, texto) na ordem em que aparecem no corpo da norma."""
    soup = BeautifulSoup(html, "lxml")
    corpo = soup.find("div", class_="ms-rtestate-field")
    if corpo is None:
        raise ValueError("corpo da norma não encontrado na página")
    for lixo in corpo.find_all(["script", "style", "title", "iframe"]):
        lixo.decompose()
    iniciou = marcador_inicio is None
    for el in corpo.find_all(["p", "tr"]):
        if el.name == "tr":
            if el.find("p") or eh_linha_de_indice(el):
                continue
            celulas = [limpar(td.get_text(" ")) for td in el.find_all(["td", "th"], recursive=False)]
            celulas = [c for c in celulas if c]
            if not celulas or not iniciou:
                continue
            if len(celulas) <= 3 and re.match(r"^Artigos?\s+[\w-]+(\s+a\s+[\w-]+)?$", celulas[0]):
                continue  # linha de índice ("Artigo 47 | PROJETO AMADEUS")
            classes = {c.lower() for td in el.find_all("td") for c in td.get("class", [])}
            tipo = "anterior" if classes & CLASSES_ANTERIOR else "texto"
            yield tipo, " | ".join(celulas)
            continue
        if el.find_parent("tr") is not None and eh_linha_de_indice(el.find_parent("tr")):
            continue
        tipo = tipo_do_paragrafo(el)
        azul = tipo == "texto" and fracao_azul(el) >= 0.8
        primeira = True
        for linha in linhas_do_elemento(el):
            if not iniciou:
                if tipo == "titulo" and linha.startswith(marcador_inicio):
                    iniciou = True
                else:
                    continue
            t = tipo
            if t == "texto" and re.match(r"^NOTA\b", linha):
                t = "nota"
            if t == "texto" and RE_TITULO.match(linha) and linha.upper() == linha and len(linha) < 300:
                t = "titulo"
            if t == "titulo" and re.match(r"^(Art(igo|\.)|§|Par[áa]grafo)", linha):
                t = "texto"
            if t == "texto" and azul:
                # "azul_ini" na primeira linha do parágrafo, "azul" nas seguintes.
                t = "azul_ini" if primeira else "azul"
            primeira = False
            yield t, linha
