"""Baixa as páginas oficiais das normas e guarda uma cópia fiel (HTML compactado).

Uso:
    python scripts/baixar_normas.py              # baixa todas as normas automáticas
    python scripts/baixar_normas.py ricms-sp-2000

Para cada norma é criada a pasta normas/originais/<id>/ com:
    - NNN_<nome>.html.gz : a página exatamente como veio do site oficial
    - manifesto.json     : endereço (URL), data da consulta e "impressão digital"
                           (hash SHA-256) de cada arquivo, para provar a origem.

Normas marcadas como "manual" (Planalto e CONFAZ) não são baixadas aqui, porque
esses sites recusam acessos de fora do Brasil. Salve a página pelo navegador e
registre com: python scripts/registrar_manual.py <id> <arquivo.html>
"""

import datetime as dt
import gzip
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fontes import NORMAS, SEFAZ_SP  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
ORIGINAIS = RAIZ / "normas" / "originais"
AGENTE = "assistente-fiscal/0.1 (coleta de legislacao para estudo)"


def baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # rede instável: tenta de novo com espera crescente
            if tentativa == 3:
                raise
            print(f"  falhou ({e}); tentando de novo...")
            time.sleep(2 ** tentativa)


def paginas_do_indice(norma: dict) -> list[str]:
    html = baixar(norma["indice"]).decode("utf-8", "replace")
    padrao = re.compile(norma["padrao_paginas"])
    vistas, urls = set(), []
    for href in re.findall(r'href="([^"#?]+)"', html):
        caminho = urllib.parse.urlparse(href).path if href.startswith("http") else href
        if padrao.match(caminho) and caminho.lower() not in vistas:
            vistas.add(caminho.lower())
            urls.append(SEFAZ_SP + caminho)
    return urls


def nome_arquivo(i: int, url: str) -> str:
    base = urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[-1])
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", base)[:80]
    return f"{i:03d}_{base}.html.gz"


def baixar_norma(norma: dict) -> None:
    destino = ORIGINAIS / norma["id"]
    destino.mkdir(parents=True, exist_ok=True)
    urls = norma.get("paginas") or paginas_do_indice(norma)
    hoje = dt.date.today().isoformat()
    arquivos = []
    print(f"{norma['id']}: {len(urls)} página(s)")
    for i, url in enumerate(urls, 1):
        conteudo = baixar(url)
        nome = nome_arquivo(i, url)
        (destino / nome).write_bytes(gzip.compress(conteudo, mtime=0))
        arquivos.append({
            "arquivo": nome,
            "url": url,
            "data_consulta": hoje,
            "sha256": hashlib.sha256(conteudo).hexdigest(),
            "bytes": len(conteudo),
        })
        print(f"  [{i}/{len(urls)}] {url} ({len(conteudo):,} bytes)")
        time.sleep(0.5)  # gentileza com o servidor público
    manifesto = {"norma_id": norma["id"], "obtido_por": "download automático", "arquivos": arquivos}
    (destino / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n")


def main(ids: list[str]) -> None:
    for norma in NORMAS:
        if ids and norma["id"] not in ids:
            continue
        if norma.get("manual"):
            print(f"{norma['id']}: download manual (veja o README em normas/)")
            continue
        baixar_norma(norma)


if __name__ == "__main__":
    main(sys.argv[1:])
