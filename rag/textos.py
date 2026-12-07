"""Monta o texto que será transformado em embedding para cada trecho.

Um inciso sozinho costuma não fazer sentido. Exemplo:
    "II - o remetente da mercadoria ou bem ou o prestador de serviço, na
    hipótese de o destinatário não ser contribuinte do imposto."
Sem saber que ele pertence ao § 2º do art. 4º da LC 87/1996 ("É ainda
contribuinte do imposto nas operações ... a consumidor final ... em relação à
diferença entre a alíquota interna ... e a interestadual"), a busca não
saberia que isso é sobre DIFAL.

Por isso o texto vetorizado é: nome da norma e cabeçalhos (livro, título,
capítulo, seção...) + citação + os "pais" do trecho (caput, parágrafo,
inciso...) + o próprio trecho. O texto mostrado ao usuário continua sendo só
o trecho original.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROCESSADAS = RAIZ / "normas" / "processadas"

ORDEM_ESTRUTURA = ("anexo", "livro", "titulo", "capitulo", "secao", "subsecao")
LIMITE_PAI = 400  # caracteres de cada "pai" incluídos no contexto
LIMITE_TRECHO = 1500  # o modelo só lê ~512 tokens (pedaços de palavra) mesmo

_SO_PONTOS = re.compile(r"[\s.…“”\"'()\-–]+")


def carregar_trechos(situacoes=("vigente",)) -> list[dict]:
    """Lê todos os trechos.jsonl, mantendo só as situações pedidas."""
    trechos = []
    for arquivo in sorted(PROCESSADAS.glob("*/trechos.jsonl")):
        with arquivo.open(encoding="utf-8") as f:
            for linha in f:
                t = json.loads(linha)
                if t["situacao"] in situacoes:
                    trechos.append(t)
    return trechos


def e_vazio(texto: str) -> bool:
    """Trechos que são só pontilhado (ex.: '§ 1º .........') não ajudam a busca.

    Aparecem nas normas que alteram outras: o pontilhado quer dizer "esta parte
    continua igual".
    """
    if "....." not in texto and "…" not in texto:
        return False
    sem_rotulo = re.sub(r"^[“\"]?(Art\.?|Artigo|§|[IVXLC]+\s*[-–]|[a-z]\))\s*[\wºo°]*\.?", "", texto.strip())
    return len(_SO_PONTOS.sub("", sem_rotulo)) < 15


def impressao_digital(textos: dict[str, str]) -> str:
    """Resumo (hash SHA-256) de todos os textos que vão para o índice.

    Funciona como uma "impressão digital": se qualquer trecho mudar, sumir ou
    aparecer, o resultado muda. O script criar_indice.py grava esse valor em
    indice/impressao_digital.txt; a busca compara com o valor atual para saber
    se o índice ficou desatualizado.
    """
    import hashlib

    h = hashlib.sha256()
    for id_ in sorted(textos):
        h.update(id_.encode("utf-8") + b"\x00" + textos[id_].encode("utf-8") + b"\x00")
    return h.hexdigest()


def textos_do_indice() -> dict[str, str]:
    """Os textos (com contexto) que entram no índice, na mesma regra do criar_indice.py."""
    trechos = [t for t in carregar_trechos() if not e_vazio(t["texto"])]
    return montar_textos(trechos)


def _cortar(texto: str, limite: int) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + " …"


def montar_textos(trechos: list[dict]) -> dict[str, str]:
    """Devolve {id do trecho: texto com contexto para vetorizar}."""
    por_id = {t["id"]: t for t in trechos}
    textos = {}
    for t in trechos:
        partes = [t["norma"]]
        partes += [t["estrutura"][k] for k in ORDEM_ESTRUTURA if t["estrutura"].get(k)]
        partes.append(t["citacao"])
        if t.get("altera"):
            partes.append(f"Nova redação de: {t['altera']}")

        pais = []
        id_pai = t["id"]
        while ":" in id_pai:
            id_pai = id_pai.rsplit(":", 1)[0]
            pai = por_id.get(id_pai)
            if pai and not e_vazio(pai["texto"]):
                pais.append(_cortar(pai["texto"], LIMITE_PAI))
        partes += reversed(pais)
        partes.append(_cortar(t["texto"], LIMITE_TRECHO))
        textos[t["id"]] = "\n".join(partes)
    return textos
