"""Testes do aviso de índice desatualizado (rag/busca.py, conferir_indice)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import busca, textos  # noqa: E402


def test_indice_bate_com_os_trechos_atuais():
    busca.conferir_indice()  # não pode dar erro com a base do repositório


def test_trecho_alterado_e_detectado(monkeypatch):
    originais = textos.textos_do_indice()

    def alterados():
        t = dict(originais)
        primeiro = next(iter(t))
        t[primeiro] += " (texto mudou)"
        return t

    monkeypatch.setattr(textos, "textos_do_indice", alterados)
    with pytest.raises(busca.IndiceDesatualizado):
        busca.conferir_indice()


def test_ids_do_chroma_sao_os_mesmos_dos_trechos():
    ids = set(busca.abrir_colecao().get(include=[])["ids"])
    assert ids == set(textos.textos_do_indice())
