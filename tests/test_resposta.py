"""Testes da geração de resposta (rag/resposta.py), sem chamar a API de verdade."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import resposta as R  # noqa: E402

TRECHOS = [
    {"citacao": "LC 87/1996, art. 4º, § 2º, II", "texto": "II - o remetente ...", "estrutura": ""},
    {"citacao": "RICMS/SP, art. 2º", "texto": "Art. 2º ...", "estrutura": "Livro I"},
    {"citacao": "Lei SP 6.374/1989, art. 1º", "texto": "Art. 1º ...", "estrutura": ""},
]


class _Stream:
    def __init__(self, pedacos, parada):
        self.text_stream = iter(pedacos)
        self._parada = parada

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return SimpleNamespace(stop_reason=self._parada)


class ClienteFalso:
    def __init__(self, pedacos, parada="end_turn"):
        self.pedidos = []

        def stream(**kw):
            self.pedidos.append(kw)
            return _Stream(pedacos, parada)

        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))


def _rodar(pedacos, pergunta="Qual a alíquota interna de SP?", parada="end_turn"):
    cliente = ClienteFalso(pedacos, parada)
    r = R.responder(pergunta, cliente=cliente, trechos=TRECHOS)
    mostrado = "".join(r.texto)
    return r, mostrado, cliente


def test_marcador_partido_some_do_texto_e_liga_o_aviso():
    r, mostrado, _ = _rodar(["Depende [1] (LC 87/1996, art. 4º, § 2º, II).\n[[DEPEN", "DE_DO_DES", "TINO]]"])
    assert "[[" not in mostrado and "DESTINO" not in mostrado
    assert r.depende_do_destino
    assert r.citados() == [1]
    assert r.completo == "Depende [1] (LC 87/1996, art. 4º, § 2º, II)."


def test_colchete_de_citacao_partido_continua_aparecendo():
    r, mostrado, _ = _rodar(["Sim [", "2] e também [3", "] e [9]."])
    assert mostrado == "Sim [2] e também [3] e [9]."
    assert r.citados() == [2, 3]  # [9] não existe e é ignorado
    assert not r.depende_do_destino


def test_sem_base():
    r, mostrado, _ = _rodar(["Não encontrei base nas normas consultadas.\n", "[[SEM_BASE]]"])
    assert r.sem_base and "SEM_BASE" not in mostrado


def test_pergunta_de_difal_sempre_avisa_do_destino():
    r, _, _ = _rodar(["Resposta [1]."], pergunta="Quem paga o DIFAL na venda a não contribuinte?")
    assert r.depende_do_destino


def test_pedido_leva_trechos_citacoes_e_modelo():
    _, _, cliente = _rodar(["ok"])
    pedido = cliente.pedidos[0]
    assert pedido["model"] == R.MODELO_LLM
    conteudo = pedido["messages"][0]["content"]
    assert '<trecho n="1">' in conteudo and "<citacao>RICMS/SP, art. 2º</citacao>" in conteudo
    assert "<pergunta>Qual a alíquota interna de SP?</pergunta>" in conteudo
    assert "SOMENTE" in pedido["system"]


def test_recusa_avisa_o_usuario():
    r, mostrado, _ = _rodar(["Parcial"], parada="refusal")
    assert r.recusada and "recusou" in mostrado


def test_sem_trechos_nao_chama_o_claude():
    r = R.responder("pergunta qualquer", cliente=None, trechos=[])
    assert r.sem_base and "Não encontrei" in "".join(r.texto)


def test_sem_chave_da_erro_claro(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(R, "_chave_api", lambda: None)
    try:
        R.criar_cliente()
    except R.SemChaveAPI as e:
        assert "Secrets" in str(e)
    else:
        raise AssertionError("deveria ter dado SemChaveAPI")
