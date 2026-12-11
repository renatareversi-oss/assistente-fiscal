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
    r"^(?:Artigo|Arigo|Art\.)\s*(\d+(?:\.\d{3})*)\s*([º°o]|\.(?=\s))?"
    # Sufixo de letra: "10-A" ou, como às vezes no site da SEFAZ-SP, "254 - A -".
    # Exige o segundo traço na forma com espaços para não confundir com
    # "Artigo 5º - A empresa..." (artigo definido "A").
    r"(?:-([A-Z]{1,2}\d*)(?=[\s.,;:)\-–—])|\s*-\s+([A-H])(?=\s+[-–—]))?"
)
RE_PARAGRAFO = re.compile(
    r"^§\s*(\d+)\s*[º°o]?(?:-([A-Z]{1,2})(?=[\s.,;:)\-–—])|\s*-\s+([A-H])(?=\s+[-–—]))?"
)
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


DDTT = " (DDTT)"


def citar_artigo(artigo: str, unidade: str = "art.") -> str:
    """Como citar o artigo: "art. 7º", "cláusula segunda" ou, nas Disposições
    Transitórias do RICMS, "art. 7º das Disposições Transitórias (DDTT)"."""
    if artigo.endswith(DDTT):
        return f"art. {artigo[: -len(DDTT)]} das Disposições Transitórias (DDTT)"
    if unidade == "cláusula" or not artigo[0].isdigit():
        return f"cláusula {artigo}"
    return f"art. {artigo}"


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
    # Em normas que alteram outras (ex.: LC 190/2022 altera a LC 87/1996), o texto
    # entre aspas é a nova redação de outra norma; aqui fica qual dispositivo ele altera.
    altera: str | None = None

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
        self.alt: dict | None = None   # posição dentro do texto citado entre aspas
        self.alvo: str | None = None   # norma que o artigo atual está alterando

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
    ORDEM = ["artigo", "paragrafo", "inciso", "alinea", "item"]

    def _aplicar(self, ctx: dict, nivel: str, valor: str) -> dict:
        """Atualiza a posição atual com um novo rótulo.

        Artigo, parágrafo e inciso têm ordem fixa. Já alínea e item mudam de
        ordem conforme a norma: nas leis federais é "inciso > alínea > item"
        (alínea "a", item 1); no RICMS/SP e na Lei SP 6.374 é "§ > item >
        alínea" (item 1, alínea "a"). Por isso a ordem de alínea e item é
        decidida pela ordem em que aparecem: quem já está aberto é o "pai";
        o rótulo novo que ainda não está aberto vira "filho". A ordem das chaves
        do dicionário guarda essa hierarquia (o dicionário do Python mantém a
        ordem de inserção).
        """
        if nivel == "artigo":
            return dict(artigo=valor, paragrafo=None, inciso=None, alinea=None, item=None)
        if nivel in ("paragrafo", "inciso"):
            ctx = dict(ctx)
            ctx[nivel] = valor
            for n in self.ORDEM[self.ORDEM.index(nivel) + 1:]:
                ctx[n] = None
            return dict(artigo=ctx["artigo"], paragrafo=ctx["paragrafo"], inciso=ctx["inciso"],
                        alinea=None, item=None)
        base = {k: ctx[k] for k in ("artigo", "paragrafo", "inciso")}
        sub = [(k, v) for k, v in ctx.items() if k in ("alinea", "item") and v is not None]
        abertos = [k for k, _ in sub]
        if nivel in abertos:
            # Irmão (ou volta a um nível acima): fecha o que estava abaixo dele.
            sub = sub[: abertos.index(nivel)]
        sub.append((nivel, valor))
        novo = dict(base)
        novo.update(sub)
        for k in ("alinea", "item"):
            novo.setdefault(k, None)
        return novo

    @staticmethod
    def _subniveis(ctx: dict) -> list[str]:
        """Alínea e item na ordem hierárquica em que estão abertos."""
        return [k for k, v in ctx.items() if k in ("alinea", "item") and v is not None]

    def texto(self, texto: str, anterior: bool, url: str, azul: str | None = None) -> None:
        """Processa uma linha de texto normativo.

        azul: "azul_ini" (1ª linha) ou "azul" (linhas seguintes) quando o
        parágrafo está em azul no site da SEFAZ-SP. Um parágrafo azul é tratado
        como redação anterior só se repete a posição de um trecho em vigor que
        já apareceu no mesmo artigo (o site mostra primeiro a redação atual e
        depois as antigas). Senão, é texto vigente.
        """
        if azul == "azul_ini":
            self._azul_antigo = self._repete_posicao(texto)
        if azul:
            anterior = anterior or self._azul_antigo
        limpo = texto.lstrip("“\"'‘ ")
        abre_citacao = limpo != texto and RE_ARTIGO.match(limpo) and self.ctx["artigo"]
        if abre_citacao or self.alt is not None:
            self._texto_citado(texto, limpo, bool(abre_citacao), anterior, url)
            return
        rotulo = self._rotulo(texto, self.ctx)
        if rotulo is None:
            self._continuacao(texto, anterior, url)
            return
        nivel, valor = rotulo
        if nivel != "artigo" and self.ctx["artigo"] is None:
            # Inciso/parágrafo antes de qualquer artigo: trata como continuação.
            self._continuacao(texto, anterior, url)
            return
        self.ctx = self._aplicar(self.ctx, nivel, valor)
        if nivel == "artigo":
            self.alvo = self._detectar_alvo(texto)
        situacao = "redacao_anterior" if anterior else self._situacao(texto)
        self._novo(texto, situacao, url)

    _azul_antigo = False

    def _em_ddtt(self, resto: str) -> bool:
        """O artigo pertence às Disposições Transitórias do RICMS?

        Elas recomeçam a numeração (há um "Artigo 7º" no corpo e outro
        "Artigo 7º (DDTT)" no fim). O site marca quase todos com "(DDTT)";
        os que vêm sem a marca são reconhecidos pelo título da seção.
        """
        if resto.lstrip().startswith("(DDTT)"):
            return True
        return self.anexo is None and "DISPOSIÇÕES TRANSITÓRIAS" in self.estrutura.get("titulo", "").upper()

    def _repete_posicao(self, texto: str) -> bool:
        """A linha abre um dispositivo cuja posição já tem um trecho em vigor neste artigo?"""
        rotulo = self._rotulo(texto, self.ctx)
        if rotulo is None or (rotulo[0] != "artigo" and self.ctx["artigo"] is None):
            return False
        ctx = self._aplicar(self.ctx, *rotulo)
        alvo = (self.anexo, ctx["artigo"], ctx["paragrafo"], ctx["inciso"], ctx["alinea"], ctx["item"])
        for t in reversed(self.trechos):
            if t.anexo != self.anexo or t.artigo != ctx["artigo"]:
                break
            if t.situacao != "redacao_anterior" and t.caminho() == alvo:
                return True
        return False

    @staticmethod
    def _detectar_alvo(texto: str) -> str | None:
        if "Disposições Constitucionais Transitórias" in texto:
            return "ADCT"
        if "Constituição Federal" in texto:
            return "Constituição Federal"
        if m := re.search(r"Lei Complementar n[º°o]\s*(\d+), de \d+ de \w+ de (\d{4})", texto):
            return f"LC {m.group(1)}/{m.group(2)}"
        return None

    def _texto_citado(self, texto, limpo, abre, anterior, url):
        if abre:
            self.alt = dict(artigo=None, paragrafo=None, inciso=None, alinea=None, item=None)
        rotulo = self._rotulo(limpo, self.alt)
        if rotulo:
            self.alt = self._aplicar(self.alt, *rotulo)
            situacao = "redacao_anterior" if anterior else self._situacao(limpo)
            self._novo(texto, situacao, url, altera=self._descrever_alt())
        else:
            self._continuacao(texto, anterior, url)
        if re.search(r"(\(NR\)|[”\"])\s*$", texto):
            self.alt = None

    def _descrever_alt(self) -> str:
        a = self.alt
        partes = [self.alvo or "norma alterada"]
        if a["artigo"]:
            partes.append(f"art. {a['artigo']}")
        if a["paragrafo"]:
            partes.append("parágrafo único" if a["paragrafo"] == "único" else f"§ {a['paragrafo']}")
        if a["inciso"]:
            partes.append(f"inciso {a['inciso']}")
        for nivel in self._subniveis(a):
            if nivel == "alinea":
                partes.append(f'alínea "{a["alinea"]}"')
            else:
                partes.append(f"item {a['item']}")
        return ", ".join(partes)

    def _rotulo(self, t: str, ctx: dict):
        if m := RE_ARTIGO.match(t):
            letra = m.group(3) or m.group(4)
            suf = f"-{letra}" if letra else ""
            if self._em_ddtt(t[m.end():]):
                suf += DDTT
            return "artigo", ordinal(m.group(1)) + suf
        if m := RE_CLAUSULA.match(t):
            nome = re.sub(r"\s+", " ", m.group(1)).lower()
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "artigo", nome + suf
        if RE_PARAGRAFO_UNICO.match(t):
            return "paragrafo", "único"
        if m := RE_PARAGRAFO.match(t):
            letra = m.group(2) or m.group(3)
            suf = f"-{letra}" if letra else ""
            return "paragrafo", ordinal(m.group(1)) + suf
        if m := RE_INCISO.match(t):
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "inciso", m.group(1) + suf
        if m := RE_ALINEA.match(t):
            if ctx["inciso"] is None and ctx["paragrafo"] is None and ctx["artigo"] is None:
                return None
            suf = f"-{m.group(2)}" if m.group(2) else ""
            return "alinea", m.group(1) + suf
        if (m := RE_ITEM.match(t)) and ctx["artigo"] is not None:
            if ctx["inciso"] or ctx["alinea"] or ctx["paragrafo"] or ctx["item"]:
                valor = m.group(1) + (f".{m.group(2)}" if m.group(2) else "") + (f"-{m.group(3)}" if m.group(3) else "")
                return "item", valor
        return None

    @staticmethod
    def _situacao(texto: str) -> str:
        corpo = re.sub(
            r"^(Art(?:igo|\.)\s*[\w.º°-]+(?:\s+-\s+[A-Z](?=\s+[-–—]))?|Cl[áa]usula\s+[\wçº°-]+|§\s*[\wº°-]+(?:\s+-\s+[A-Z](?=\s+[-–—]))?|Par[áa]grafo\s+[úu]nico|[IVXLC]+(?:-[A-Z]+)?|[a-z]\)|\d+)\s*[-–—.:)]?\s*",
            "", texto, flags=re.I)
        # Artigos de anexo trazem um título entre parênteses antes do traço.
        corpo = re.sub(r"^\([^)]*\)\s*[-–—]?\s*(?=\(?\s*revog)", "", corpo, flags=re.I)
        return "revogado" if RE_REVOGADO.match(corpo) else "vigente"

    def _novo(self, texto: str, situacao: str, url: str, altera: str | None = None) -> None:
        t = Trecho(
            norma_id=self.norma["id"], estrutura=dict(self.estrutura), anexo=self.anexo,
            artigo=self.ctx["artigo"], paragrafo=self.ctx["paragrafo"], inciso=self.ctx["inciso"],
            alinea=self.ctx["alinea"], item=self.ctx["item"], situacao=situacao, texto=texto,
            fonte_url=url, altera=altera,
        )
        t._sub = self._subniveis(self.ctx)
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
            c = self.ctx
            mesmo = t.caminho() == (self.anexo, c["artigo"], c["paragrafo"], c["inciso"],
                                    c["alinea"], c["item"])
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
            if t.artigo.endswith(DDTT):
                partes.append(f"ddtt-art-{t.artigo[: -len(DDTT)].replace('º', '')}")
            elif t.artigo[0].isdigit():
                partes.append(f"art-{t.artigo.replace('º', '')}")
            else:
                partes.append("clausula-" + t.artigo.replace(" ", "-"))
        if t.paragrafo:
            partes.append(f"par-{t.paragrafo.replace('º', '').replace('único', 'unico')}")
        if t.inciso:
            partes.append(f"inc-{t.inciso}")
        for nivel in getattr(t, "_sub", ["alinea", "item"]):
            if nivel == "alinea" and t.alinea:
                partes.append(f"ali-{t.alinea}")
            if nivel == "item" and t.item:
                partes.append(f"item-{t.item}")
        base = ":".join(partes)
        if t.altera:
            slug = re.sub(r"[^\w]+", "-", t.altera.lower().replace("º", "")).strip("-")
            base += ":altera-" + slug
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
            partes.append(citar_artigo(t.artigo, self.unidade_artigo))
        if t.paragrafo:
            partes.append("parágrafo único" if t.paragrafo == "único" else f"§ {t.paragrafo}")
        if t.inciso:
            partes.append(f"inciso {t.inciso}")
        for nivel in getattr(t, "_sub", ["alinea", "item"]):
            if nivel == "alinea" and t.alinea:
                partes.append(f'alínea "{t.alinea}"')
            if nivel == "item" and t.item:
                partes.append(f"item {t.item}")
        cit = ", ".join(partes)
        if t.altera:
            cit += f" (na parte que dá nova redação a: {t.altera})"
        if t.situacao == "redacao_anterior":
            cit += " (redação anterior)"
        return cit
