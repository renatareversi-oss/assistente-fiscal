"""Transforma uma sequência de "blocos" de texto de uma norma em trechos citáveis.

Um bloco é um parágrafo do HTML já limpo, com um tipo:
    - "titulo"   : cabeçalho de estrutura (LIVRO, TÍTULO, CAPÍTULO, SEÇÃO, ANEXO...)
    - "texto"    : texto normativo em vigor (como publicado no site)
    - "anterior" : redação antiga, que o site mostra riscada/esmaecida
    - "nota"     : nota explicativa do site (não é texto da norma)

Cada trecho (dispositivo) é a menor unidade citável: o caput de um artigo,
um parágrafo (§), um inciso (I, II...), uma alínea (a, b...) ou um item (1, 2...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- Reconhecedores de rótulos -------------------------------------------------

ROMANO = r"[IVXLC]+"
RE_ARTIGO = re.compile(
    r"^(?:Artigo|Arigo|Art\.)\s*(\d+(?:\.\d{3})*)\s*([º°o]|\.(?=\s))?(?:-([A-Z]{1,2}\d*)(?=[\s.,;:)\-–—]))?"
)
RE_PARAGRAFO = re.compile(r"^§\s*(\d+)\s*[º°o]?(?:-([A-Z]{1,2})(?=[\s.,;:)\-–—]))?")
RE_PARAGRAFO_UNICO = re.compile(r"^Par[áa]grafo\s+[úu]nico\b", re.I)
RE_INCISO = re.compile(rf"^({ROMANO})(?:-([A-Z]{{1,2}}))?\s*[-–—]\s*(?=\S)")
RE_ALINEA = re.compile(r"^([a-z])(?:-(\d+))?\)\s*")
RE_ITEM = re.compile(r"^(\d+)(?:\.(\d+))?(?:-([A-Z]))?\s*[-–—.)]\s+(?=\S)")
_UNID = r"(?:primeira|segunda|terceira|quarta|quinta|sexta|s[ée]tima|oitava|nona)"
_DEZ = r"(?:d[ée]cima|vig[ée]sima|trig[ée]sima|quadrag[ée]sima|quinquag[ée]sima)"
RE_CLAUSULA = re.compile(
    rf"^Cl[áa]usula\s+((?:{_DEZ}\s+{_UNID})|{_DEZ}|{_UNID})(?:-([A-Z]))?(?=[\s.,;:\-–—])", re.I
)
RE_REVOGADO = re.compile(r"^\(?\s*(revogad[oa]|vetad[oa]|suprimid[oa])", re.I)

NIVEIS_TITULO = ["parte", "livro", "titulo", "capitulo", "secao", "subsecao"]
RE_TITULO = re.compile(
    r"^(ANEXO|PARTE|LIVRO|T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|SUBSE[ÇC][ÃA]O)\b", re.I
)


def ordinal(n: str) -> str:
    """Escreve o número do artigo/parágrafo como na lei: 1º a 9º, depois 10, 11..."""
    num = int(n.replace(".", ""))
    return f"{num}º" if num < 10 else n


def nivel_titulo(texto: str) -> str | None:
    m = RE_TITULO.match(texto)
    if not m:
        return None
    k = m.group(1).upper()
    k = (k.replace("Í", "I").replace("Ç", "C").replace("Ã", "A"))
    return {
        "ANEXO": "anexo", "PARTE": "parte", "LIVRO": "livro", "TITULO": "titulo",
        "CAPITULO": "capitulo", "SECAO": "secao", "SUBSECAO": "subsecao",
    }[k]


@dataclass
class Trecho:
    norma_id: str
    estrutura: dict
    anexo: str | None
    artigo: str | None
    paragrafo: str | None
    inciso: str | None
    alinea: str | None
    item: str | None
    situacao: str  # vigente | revogado | redacao_anterior
    texto: str
    fonte_url: str
    notas: list[str] = field(default_factory=list)
    id: str = ""
    citacao: str = ""

    def caminho(self) -> tuple:
        return (self.anexo, self.artigo, self.paragrafo, self.inciso, self.alinea, self.item)


class Montador:
    """Lê blocos em ordem e monta a lista de trechos com o caminho completo."""

    def __init__(self, norma: dict, unidade_artigo: str = "art."):
        self.norma = norma
        self.unidade_artigo = unidade_artigo
        self.trechos: list[Trecho] = []
        self.estrutura: dict = {}
        self.anexo: str | None = None
        self.ctx = dict(artigo=None, paragrafo=None, inciso=None, alinea=None, item=None)
        self.ultimo_bloco_titulo = False
        self.ultimo_nivel = None
        self.notas_pendentes: list[str] = []
        self.ids: dict[str, int] = {}

    # -- estrutura (livro, título, capítulo...) --
    def titulo(self, texto: str) -> None:
        nivel = nivel_titulo(texto)
        if nivel is None:
            # Linha que completa o cabeçalho anterior (ex.: "SEÇÃO XV" + "DAS OPERAÇÕES...")
            if self.ultimo_nivel:
                if self.ultimo_nivel == "anexo":
                    self.anexo_titulo = f"{self.anexo_titulo} {texto}".strip()
                else:
                    self.estrutura[self.ultimo_nivel] = f"{self.estrutura[self.ultimo_nivel]} {texto}".strip()
            else:
                self.estrutura["rubrica"] = texto
            self.ultimo_bloco_titulo = True
            return
        if nivel == "anexo":
            m = re.match(r"^ANEXO\s+([IVXLC]+|[ÚU]NICO|MODELOS?)\b", texto, re.I)
            self.anexo = m.group(1).upper() if m else texto
            self.anexo_titulo = texto
            self.estrutura = {}
            self.ctx = dict(artigo=None, paragrafo=None, inciso=None, alinea=None, item=None)
        else:
            i = NIVEIS_TITULO.index(nivel)
            for n in NIVEIS_TITULO[i:] + ["rubrica"]:
                self.estrutura.pop(n, None)
            self.estrutura[nivel] = texto
        self.ultimo_nivel = nivel
        self.ultimo_bloco_titulo = True

    # -- notas do site --
    def nota(self, texto: str, url: str = "") -> None:
        # O site às vezes marca como "nota" um artigo de verdade (ex.: RICMS art. 47).
        # Se a "nota" começa com um artigo de número maior que o atual, é texto normativo.
        m = RE_ARTIGO.match(texto)
        if m and self.ctx["artigo"] and not texto.startswith("NOTA"):
            atual = int(re.match(r"\d+", self.ctx["artigo"]).group()) if self.ctx["artigo"][0].isdigit() else 0
            if int(m.group(1).replace(".", "")) > atual:
                self.texto(texto, anterior=False, url=url)
                return
        if self.trechos and not self.ultimo_bloco_titulo:
            self.trechos[-1].notas.append(texto)
        else:
            self.notas_pendentes.append(texto)

    # -- texto normativo --
    def texto(self, texto: str, anterior: bool, url: str) -> None:
        rotulo = self._rotulo(texto)
        if rotulo is None:
            self._continuacao(texto, anterior, url)
            return
        nivel, valor = rotulo
        ctx = dict(self.ctx)
        ordem = ["artigo", "paragrafo", "inciso", "alinea", "item"]
        if nivel == "artigo":
            ctx = dict(artigo=valor, paragrafo=None, inciso=None, alinea=None, item=None)
        elif ctx["artigo"] is None and nivel != "artigo":
            # Inciso/parágrafo antes de qualquer artigo: trata como continuação.
            self._continuacao(texto, anterior, url)
            return
        else:
            ctx[nivel] = valor
            for n in ordem[ordem.index(nivel) + 1:]:
                ctx[n] = None
            if nivel == "paragrafo":
                ctx["inciso"] = ctx["alinea"] = ctx["item"] = None
        self.ctx = ctx
        situacao = "redacao_anterior" if anterior else self._situacao(texto)
        self._novo(texto, situacao, url)

    def _rotulo(self, t: str):
        if m := RE_ARTIGO.match(t):
            suf = f"-{m.group(3)}" if m.group(3) else ""
            return "artigo", ordinal(m.group(1)) + suf
        if m := RE_CLAUSULA.match(t):
            nome = re.sub(r"\s+", " ", m.group(1)).lower()
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "artigo", nome + suf
        if RE_PARAGRAFO_UNICO.match(t):
            return "paragrafo", "único"
        if m := RE_PARAGRAFO.match(t):
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "paragrafo", ordinal(m.group(1)) + suf
        if m := RE_INCISO.match(t):
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "inciso", m.group(1) + suf
        if m := RE_ALINEA.match(t):
            if self.ctx["inciso"] is None and self.ctx["paragrafo"] is None and self.ctx["artigo"] is None:
                return None
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "alinea", m.group(1) + suf
        if (m := RE_ITEM.match(t)) and self.ctx["artigo"] is not None:
            if self.ctx["inciso"] or self.ctx["alinea"] or self.ctx["paragrafo"] or self.ctx["item"]:
                valor = m.group(1) + (f".{m.group(2)}" if m.group(2) else "") + (f"-{m.group(3)}" if m.group(3) else "")
                return "item", valor
        return None

    @staticmethod
    def _situacao(texto: str) -> str:
        corpo = re.sub(
            r"^(Art(?:igo|\.)\s*[\w.º°-]+|Cl[áa]usula\s+[\wçº°-]+|§\s*[\wº°-]+|Par[áa]grafo\s+[úu]nico|[IVXLC]+(?:-[A-Z]+)?|[a-z]\)|\d+)\s*[-–—.:)]?\s*",
            "", texto, flags=re.I)
        # Artigos de anexo trazem um título entre parênteses antes do traço.
        corpo = re.sub(r"^\([^)]*\)\s*[-–—]?\s*(?=\(?\s*revog)", "", corpo, flags=re.I)
        return "revogado" if RE_REVOGADO.match(corpo) else "vigente"

    def _novo(self, texto: str, situacao: str, url: str) -> None:
        t = Trecho(
            norma_id=self.norma["id"], estrutura=dict(self.estrutura), anexo=self.anexo,
            artigo=self.ctx["artigo"], paragrafo=self.ctx["paragrafo"], inciso=self.ctx["inciso"],
            alinea=self.ctx["alinea"], item=self.ctx["item"], situacao=situacao, texto=texto,
            fonte_url=url,
        )
        if self.anexo:
            t.estrutura = {"anexo": getattr(self, "anexo_titulo", self.anexo), **t.estrutura}
        if self.notas_pendentes:
            t.notas.extend(self.notas_pendentes)
            self.notas_pendentes = []
        t.id = self._gerar_id(t)
        t.citacao = self._citacao(t)
        self.trechos.append(t)
        self.ultimo_bloco_titulo = False

    def _continuacao(self, texto: str, anterior: bool, url: str) -> None:
        if self.ctx["artigo"] is None:
            # Texto fora de artigo: preâmbulo da norma ou corpo de um anexo sem artigos
            # (tabelas, modelos). Junta ao bloco anterior se ainda estamos no mesmo lugar.
            situacao = "redacao_anterior" if anterior else "vigente"
            ult = self.trechos[-1] if self.trechos else None
            if (ult and not self.ultimo_bloco_titulo and ult.artigo is None
                    and ult.anexo == self.anexo and ult.situacao == situacao):
                ult.texto += "\n" + texto
                return
            self._novo(texto, situacao, url)
            return
        situacao = "redacao_anterior" if anterior else None
        for t in reversed(self.trechos):
            mesmo = t.caminho() == (self.anexo, *self.ctx.values())
            if not mesmo:
                break
            if (situacao == "redacao_anterior") == (t.situacao == "redacao_anterior"):
                t.texto += "\n" + texto
                self.ultimo_bloco_titulo = False
                return
        self._novo(texto, situacao or "vigente", url)

    def _gerar_id(self, t: Trecho) -> str:
        partes = [t.norma_id]
        if t.anexo:
            partes.append(f"anexo-{t.anexo}")
        if t.artigo is None:
            partes.append("texto-anexo" if t.anexo else "preambulo")
        else:
            if t.artigo[0].isdigit():
                partes.append(f"art-{t.artigo.replace('º', '')}")
            else:
                partes.append("clausula-" + t.artigo.replace(" ", "-"))
        if t.paragrafo:
            partes.append(f"par-{t.paragrafo.replace('º', '').replace('único', 'unico')}")
        if t.inciso:
            partes.append(f"inc-{t.inciso}")
        if t.alinea:
            partes.append(f"ali-{t.alinea}")
        if t.item:
            partes.append(f"item-{t.item}")
        base = ":".join(partes)
        if t.situacao == "redacao_anterior":
            base += ":anterior"
        n = self.ids.get(base, 0) + 1
        self.ids[base] = n
        return base if n == 1 else f"{base}:{n}"

    def _citacao(self, t: Trecho) -> str:
        partes = [self.norma["citacao_curta"]]
        if t.anexo:
            partes.append(f"Anexo {t.anexo}")
        if t.artigo:
            if self.unidade_artigo == "cláusula" or not t.artigo[0].isdigit():
                partes.append(f"cláusula {t.artigo}")
            else:
                partes.append(f"art. {t.artigo}")
        if t.paragrafo:
            partes.append("parágrafo único" if t.paragrafo == "único" else f"§ {t.paragrafo}")
        if t.inciso:
            partes.append(f"inciso {t.inciso}")
        if t.alinea:
            partes.append(f'alínea "{t.alinea}"')
        if t.item:
            partes.append(f"item {t.item}")
        cit = ", ".join(partes)
        if t.situacao == "redacao_anterior":
            cit += " (redação anterior)"
        return cit
