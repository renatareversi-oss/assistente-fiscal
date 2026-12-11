"""Gera a resposta final: a busca entrega os trechos e o Claude escreve o texto.

Isto é o "G" do RAG (Retrieval-Augmented Generation, em português "geração
aumentada por recuperação"): primeiro recuperamos (buscamos) os trechos de
norma mais relevantes com rag/busca.py; depois entregamos ESSES trechos ao
modelo de linguagem (LLM, o programa que escreve texto, aqui o Claude) com a
ordem de responder só com base neles e citar cada um.

Uso em Python:
    from rag.resposta import responder
    r = responder("Quem recolhe o DIFAL na venda para não contribuinte?")
    for pedaco in r.texto:          # o texto chega aos poucos (streaming)
        print(pedaco, end="")
    print(r.citados())              # trechos que a resposta citou

A chave da API vem de st.secrets["ANTHROPIC_API_KEY"] no Streamlit ou da
variável de ambiente ANTHROPIC_API_KEY fora dele.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator

# Modelo do Claude usado para escrever as respostas.
MODELO_LLM = "claude-opus-5-5"
# Quanto o modelo "pensa" antes de responder (low, medium, high...). "medium"
# é o padrão deste modelo e equilibra qualidade, tempo e custo.
ESFORCO = "medium"
MAX_TOKENS = 8000  # limite de tamanho da resposta (1 token ≈ 3/4 de palavra)
TRECHOS_POR_PERGUNTA = 8

# Marcador que o modelo escreve na última linha quando a resposta depende da
# lei do estado de destino. O app esconde a linha e mostra um aviso.
MARCADOR_DESTINO = "[[DEPENDE_DO_DESTINO]]"
MARCADOR_SEM_BASE = "[[SEM_BASE]]"
_MARCADORES = (MARCADOR_DESTINO, MARCADOR_SEM_BASE)

INSTRUCOES = f"""Você é um assistente que tira dúvidas sobre ICMS e DIFAL (diferencial de alíquota) para quem trabalha com tributos no Brasil. Responda em português do Brasil, em linguagem clara, explicando termos técnicos entre parênteses quando aparecerem pela primeira vez.

Regras obrigatórias:
1. Use SOMENTE os trechos de norma fornecidos dentro de <trechos>. Não use conhecimento próprio sobre leis, alíquotas, prazos ou decisões judiciais, mesmo que você saiba a resposta.
2. Toda afirmação sobre a lei precisa de citação logo depois dela, no formato [n] (o número do trecho) seguido da citação exata do campo "citacao" entre parênteses. Exemplo: "O remetente recolhe o imposto [3] (LC 87/1996, art. 4º, § 2º, II)." Cite cada trecho que usar; não cite trechos que não usou.
3. Se os trechos não bastarem para responder, diga com clareza que não encontrou base nas normas consultadas, explique o que faltou e não tente adivinhar. Se não houver base nenhuma, escreve na última linha, sozinho, o marcador {MARCADOR_SEM_BASE}.
4. A base tem só estas normas: EC 87/2015, LC 87/1996, LC 190/2022, Convênio ICMS 236/2021 e, das leis estaduais, apenas as de São Paulo (Lei 6.374/1989 e RICMS/SP). Quando a resposta depender da lei de outro estado (por exemplo, a alíquota interna do estado de destino, prazos, benefícios ou obrigações definidos pelo estado de destino quando ele não é São Paulo), diga isso no texto e escreva na última linha, sozinho, o marcador {MARCADOR_DESTINO}.
5. Se houver redação alterada por outra norma, use o texto em vigor que estiver nos trechos e diga qual norma o alterou quando isso aparecer.
6. Comece pela resposta direta em uma ou duas frases e depois explique passo a passo. Não invente números de artigos que não estão nos trechos."""


def _chave_api() -> str | None:
    """Lê a chave da API: primeiro dos secrets do Streamlit, depois do ambiente."""
    import os

    try:
        import streamlit as st

        if "ANTHROPIC_API_KEY" in st.secrets:
            return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:  # fora do Streamlit, ou sem arquivo de secrets
        pass
    return os.environ.get("ANTHROPIC_API_KEY")


class SemChaveAPI(RuntimeError):
    """A chave da API do Claude não foi configurada."""


def criar_cliente():
    import anthropic

    chave = _chave_api()
    if not chave:
        raise SemChaveAPI(
            "Falta a chave da API do Claude. No Streamlit Community Cloud, abra o app > "
            "Settings > Secrets e cole: ANTHROPIC_API_KEY = \"sk-ant-...\""
        )
    return anthropic.Anthropic(api_key=chave)


def montar_trechos(trechos: list[dict]) -> str:
    """Escreve os trechos numerados, no formato que o modelo recebe."""
    partes = []
    for n, t in enumerate(trechos, start=1):
        extra = f'\n<estrutura>{t["estrutura"]}</estrutura>' if t.get("estrutura") else ""
        partes.append(
            f'<trecho n="{n}">\n<citacao>{t["citacao"]}</citacao>{extra}\n'
            f'<texto>{t["texto"]}</texto>\n</trecho>'
        )
    return "<trechos>\n" + "\n".join(partes) + "\n</trechos>"


def montar_mensagens(pergunta: str, trechos: list[dict]) -> list[dict]:
    return [{
        "role": "user",
        "content": f"{montar_trechos(trechos)}\n\n<pergunta>{pergunta}</pergunta>",
    }]


_FALA_DE_OUTRO_ESTADO = re.compile(
    r"\bdifal\b|diferencial de al[ií]quota|interestadua|outro estado|outra uf|"
    r"estado de destino|uf de destino|não contribuinte|nao contribuinte",
    re.IGNORECASE,
)


def pergunta_envolve_destino(pergunta: str) -> bool:
    """Regra simples, sem IA: a pergunta fala de operação com outro estado?

    Serve de reforço ao marcador do modelo: se a pergunta é sobre DIFAL ou
    operação interestadual, o app mostra o aviso mesmo que o modelo esqueça.
    """
    return bool(_FALA_DE_OUTRO_ESTADO.search(pergunta))


@dataclass
class Resposta:
    pergunta: str
    trechos: list[dict]
    texto: Iterator[str] = field(repr=False)  # pedaços do texto, conforme chegam
    completo: str = ""
    depende_do_destino: bool = False
    sem_base: bool = False
    recusada: bool = False

    def citados(self) -> list[int]:
        """Números dos trechos citados na resposta ([1], [2]...)."""
        return citados_no_texto(self.completo, len(self.trechos))


def citados_no_texto(texto: str, total: int) -> list[int]:
    numeros = {int(n) for n in re.findall(r"\[(\d+)\]", texto)}
    return sorted(n for n in numeros if 1 <= n <= total)


def _separar(texto: str) -> tuple[str, str]:
    """Divide o texto em (pode mostrar, precisa esperar).

    Tira os marcadores completos e segura o final do texto quando ele pode
    ser o começo de um marcador que ainda não chegou inteiro.
    """
    for m in _MARCADORES:
        texto = texto.replace(m, "")
    maior = max(len(m) for m in _MARCADORES)
    for i in range(max(0, len(texto) - maior + 1), len(texto)):
        if any(m.startswith(texto[i:]) for m in _MARCADORES):
            return texto[:i], texto[i:]
    return texto, ""


def _filtrar_marcadores(pedacos: Iterator[str], resposta: Resposta) -> Iterator[str]:
    """Repassa o texto ao app, escondendo os marcadores das últimas linhas.

    Como o texto chega em pedaços, um marcador pode vir partido ("[[DEPEN" +
    "DE_DO_DESTINO]]"). Por isso o final de cada pedaço que pode ser começo de
    marcador fica guardado até o pedaço seguinte chegar.
    """
    guardado = ""
    for pedaco in pedacos:
        resposta.completo += pedaco
        mostrar, guardado = _separar(guardado + pedaco)
        if mostrar:
            yield mostrar
    if guardado:
        yield guardado

    resposta.depende_do_destino = (
        MARCADOR_DESTINO in resposta.completo or pergunta_envolve_destino(resposta.pergunta)
    )
    resposta.sem_base = MARCADOR_SEM_BASE in resposta.completo
    for m in _MARCADORES:
        resposta.completo = resposta.completo.replace(m, "")
    resposta.completo = resposta.completo.rstrip()


def _texto_do_claude(cliente, pergunta: str, trechos: list[dict], resposta: Resposta) -> Iterator[str]:
    # client.beta porque o "fallbacks" (plano B) ainda é beta: se um filtro de
    # segurança do Opus 5.5 recusar a pergunta por engano, a própria API refaz
    # o pedido no modelo reserva recomendado pela Anthropic.
    with cliente.beta.messages.stream(
        model=MODELO_LLM,
        max_tokens=MAX_TOKENS,
        system=INSTRUCOES,
        messages=montar_mensagens(pergunta, trechos),
        output_config={"effort": ESFORCO},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    ) as stream:
        yield from stream.text_stream
        final = stream.get_final_message()
    if final.stop_reason == "refusal":
        resposta.recusada = True
        yield ("\n\nO modelo recusou esta pergunta e não terminou a resposta. "
               "Tente reformular a pergunta.")
    elif final.stop_reason == "max_tokens":
        yield "\n\n(A resposta foi cortada por ficar longa demais.)"


def responder(pergunta: str, k: int = TRECHOS_POR_PERGUNTA, cliente=None, trechos=None) -> Resposta:
    """Busca os trechos e prepara a resposta do Claude (que chega aos poucos).

    Se a busca não trouxer nenhum trecho, o Claude nem é chamado.
    """
    if trechos is None:
        from rag.busca import buscar

        trechos = buscar(pergunta, k=k)
    resposta = Resposta(pergunta=pergunta, trechos=trechos, texto=iter(()))
    if not trechos:
        resposta.sem_base = True
        resposta.completo = "Não encontrei trechos das normas consultadas sobre essa pergunta."
        resposta.depende_do_destino = pergunta_envolve_destino(pergunta)
        resposta.texto = iter([resposta.completo])
        return resposta
    cliente = cliente or criar_cliente()
    resposta.texto = _filtrar_marcadores(_texto_do_claude(cliente, pergunta, trechos, resposta), resposta)
    return resposta
