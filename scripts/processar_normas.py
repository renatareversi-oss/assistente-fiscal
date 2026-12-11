"""Converte as páginas guardadas em normas/originais/ em trechos citáveis.

Uso:
    python scripts/processar_normas.py            # todas as normas com originais
    python scripts/processar_normas.py ricms-sp-2000

Saída em normas/processadas/<id>/:
    - trechos.jsonl : um dispositivo por linha (caput, §, inciso, alínea, item),
                      com a citação pronta, a situação (vigente, revogado,
                      redação anterior), a fonte e a data de consulta.
    - artigos.jsonl : um artigo por linha, só com o texto vigente; é o
                      tamanho ideal de "pedaço" para a busca do RAG.
    - texto.md      : a norma inteira, legível por pessoas.
E normas/catalogo.json com o resumo de todas as normas.
"""

import gzip
import json
import sys
from collections import Counter, OrderedDict
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ler_planalto  # noqa: E402
import ler_sefaz_sp  # noqa: E402
from fontes import NORMAS  # noqa: E402
from trechos import Montador, citar_artigo  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
ORIGINAIS = RAIZ / "normas" / "originais"
PROCESSADAS = RAIZ / "normas" / "processadas"


def ler_html(caminho: Path) -> str:
    dados = caminho.read_bytes()
    if caminho.suffix == ".gz":
        dados = gzip.decompress(dados)
    for cod in ("utf-8", "cp1252"):
        try:
            return dados.decode(cod)
        except UnicodeDecodeError:
            continue
    return dados.decode("utf-8", "replace")


def processar(norma: dict) -> dict | None:
    pasta = ORIGINAIS / norma["id"]
    manifesto_path = pasta / "manifesto.json"
    if not manifesto_path.exists():
        print(f"{norma['id']}: sem originais ainda, pulando")
        return None
    manifesto = json.loads(manifesto_path.read_text())
    montador = Montador(norma, unidade_artigo="cláusula" if norma["id"].startswith("convenio") else "art.")
    data_por_url = {}
    for arq in manifesto["arquivos"]:
        html = ler_html(pasta / arq["arquivo"])
        data_por_url[arq["url"]] = arq["data_consulta"]
        if norma["parser"] == "sefaz_sp":
            gerador = ler_sefaz_sp.blocos(html, norma.get("marcador_inicio"))
        else:
            gerador = ler_planalto.blocos(html)
        for tipo, texto in gerador:
            if tipo == "titulo":
                montador.titulo(texto)
            elif tipo == "nota":
                montador.nota(texto, url=arq["url"])
            elif tipo in ("azul_ini", "azul"):
                montador.texto(texto, anterior=False, url=arq["url"], azul=tipo)
            else:
                montador.texto(texto, anterior=(tipo == "anterior"), url=arq["url"])

    remover_repetidos(montador)

    saida = PROCESSADAS / norma["id"]
    saida.mkdir(parents=True, exist_ok=True)
    meta = {k: norma[k] for k in ("titulo", "ato", "citacao_curta", "esfera", "orgao_fonte")}

    with open(saida / "trechos.jsonl", "w", encoding="utf-8") as f:
        for t in montador.trechos:
            d = asdict(t)
            d["data_consulta"] = data_por_url[t.fonte_url]
            d["norma"] = meta["citacao_curta"]
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    # Agrupa por artigo (só texto vigente) para a busca.
    artigos: "OrderedDict[tuple, dict]" = OrderedDict()
    for t in montador.trechos:
        if t.artigo is None or t.situacao == "redacao_anterior":
            continue
        chave = (t.anexo, t.artigo)
        if chave not in artigos:
            cit = montador.norma["citacao_curta"]
            if t.anexo:
                cit += f", Anexo {t.anexo}"
            cit += ", " + citar_artigo(t.artigo, montador.unidade_artigo)
            artigos[chave] = {
                "id": t.id.split(":par-")[0].split(":inc-")[0].split(":ali-")[0].split(":item-")[0],
                "norma_id": t.norma_id, "norma": meta["citacao_curta"], "citacao": cit,
                "estrutura": t.estrutura, "anexo": t.anexo, "artigo": t.artigo,
                "situacao": t.situacao, "texto": [], "trechos": [], "fonte_url": t.fonte_url,
                "data_consulta": data_por_url[t.fonte_url],
            }
        a = artigos[chave]
        a["texto"].append(t.texto)
        a["trechos"].append(t.id)
        if t.situacao == "vigente":
            a["situacao"] = "vigente"
    with open(saida / "artigos.jsonl", "w", encoding="utf-8") as f:
        for a in artigos.values():
            a["texto"] = "\n".join(a["texto"])
            f.write(json.dumps(a, ensure_ascii=False) + "\n")

    escrever_markdown(saida / "texto.md", norma, meta, montador.trechos, manifesto)

    cont = Counter(t.situacao for t in montador.trechos)
    resumo = {
        "id": norma["id"], **meta,
        "fontes": [{"url": a["url"], "data_consulta": a["data_consulta"], "sha256": a["sha256"]}
                   for a in manifesto["arquivos"]],
        "obtido_por": manifesto.get("obtido_por"),
        "total_trechos": len(montador.trechos),
        "total_artigos": len(artigos),
        "trechos_por_situacao": dict(cont),
    }
    print(f"{norma['id']}: {len(montador.trechos)} trechos, {len(artigos)} artigos, {dict(cont)}")
    return resumo


def remover_repetidos(montador) -> None:
    """Remove trechos repetidos idênticos (mesma posição, situação e texto).

    O site da SEFAZ-SP às vezes publica o mesmo bloco duas vezes na página (o
    Anexo XV do RICMS aparece inteiro duas vezes). Fica só a primeira cópia.
    """
    vistos, unicos = set(), []
    for t in montador.trechos:
        chave = (t.caminho(), t.situacao, t.texto)
        if chave in vistos:
            continue
        vistos.add(chave)
        unicos.append(t)
    montador.trechos = unicos


def escrever_markdown(caminho, norma, meta, trechos, manifesto):
    linhas = [f"# {meta['titulo']}", "", f"**Ato:** {meta['ato']}  ",
              f"**Fonte oficial:** {meta['orgao_fonte']}  "]
    for a in manifesto["arquivos"][:1]:
        linhas.append(f"**Endereço:** {a['url']}  ")
        linhas.append(f"**Data da consulta:** {a['data_consulta']}")
    if len(manifesto["arquivos"]) > 1:
        linhas.append(f"(texto distribuído em {len(manifesto['arquivos'])} páginas; ver manifesto.json)")
    linhas += ["", "> Gerado automaticamente por `scripts/processar_normas.py`. "
               "Trechos riscados são redações antigas, mantidas só para histórico.", ""]
    estrutura_atual = {}
    for t in trechos:
        if t.estrutura != estrutura_atual:
            for nivel, titulo in t.estrutura.items():
                if estrutura_atual.get(nivel) != titulo:
                    prof = {"anexo": 2, "parte": 2, "livro": 2, "titulo": 3, "capitulo": 4,
                            "secao": 5, "subsecao": 6, "rubrica": 6}.get(nivel, 6)
                    linhas += ["", "#" * prof + " " + titulo, ""]
            estrutura_atual = t.estrutura
        texto = t.texto.replace("\n", "  \n")
        if t.situacao == "redacao_anterior":
            linhas.append(f"> ~~{texto}~~ *(redação anterior)*")
        else:
            linhas.append(texto)
        for n in t.notas:
            linhas.append(f"> *{n}*")
        linhas.append("")
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main(ids):
    catalogo_path = RAIZ / "normas" / "catalogo.json"
    catalogo = {}
    if catalogo_path.exists():
        catalogo = {n["id"]: n for n in json.loads(catalogo_path.read_text())["normas"]}
    for norma in NORMAS:
        if ids and norma["id"] not in ids:
            continue
        r = processar(norma)
        if r:
            catalogo[norma["id"]] = r
    ordem = [n["id"] for n in NORMAS]
    lista = sorted(catalogo.values(), key=lambda n: ordem.index(n["id"]) if n["id"] in ordem else 99)
    catalogo_path.write_text(json.dumps({"normas": lista}, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
