"""Registra uma página salva manualmente pelo navegador (Planalto, CONFAZ).

Uso:
    python scripts/registrar_manual.py <id-da-norma> <arquivo.html> [data-da-consulta AAAA-MM-DD]

Exemplo:
    python scripts/registrar_manual.py lc-87-1996 ~/Downloads/lcp87.htm 2026-12-01

O arquivo é copiado (compactado) para normas/originais/<id>/ e o manifesto
registra o endereço oficial, a data da consulta e a "impressão digital" (SHA-256).
"""

import datetime as dt
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fontes import por_id  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def main(norma_id: str, arquivo: str, data: str | None = None) -> None:
    norma = por_id(norma_id)
    conteudo = Path(arquivo).read_bytes()
    destino = RAIZ / "normas" / "originais" / norma_id
    destino.mkdir(parents=True, exist_ok=True)
    nome = "001_" + Path(norma["paginas"][0]).name.split("?")[0] + ".html.gz"
    (destino / nome).write_bytes(gzip.compress(conteudo, mtime=0))
    manifesto = {
        "norma_id": norma_id,
        "obtido_por": "página salva manualmente pelo navegador (o site recusa acessos automáticos de fora do Brasil)",
        "arquivos": [{
            "arquivo": nome,
            "url": norma["paginas"][0],
            "data_consulta": data or dt.date.today().isoformat(),
            "sha256": hashlib.sha256(conteudo).hexdigest(),
            "bytes": len(conteudo),
        }],
    }
    (destino / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n")
    print(f"{norma_id}: registrado {nome} ({len(conteudo):,} bytes)")


if __name__ == "__main__":
    main(*sys.argv[1:])
