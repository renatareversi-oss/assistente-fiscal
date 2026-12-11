"""Tela do assistente (Streamlit).

Para rodar no seu computador:
    pip install -r requirements.txt
    streamlit run app.py

No Streamlit Community Cloud, aponte o app para este arquivo (app.py) e
coloque a chave da API do Claude em Settings > Secrets:
    ANTHROPIC_API_KEY = "sk-ant-..."
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

import streamlit as st

st.set_page_config(page_title="Assistente de ICMS e DIFAL", page_icon="📑", layout="centered")

AVISO_DESTINO = (
    "**Atenção: esta resposta pode depender da lei do estado de destino.** "
    "A base do assistente tem só a legislação federal e a de São Paulo. Se o destino "
    "não for SP, confira a alíquota interna, os prazos e as regras desse estado."
)


def _data_br(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except ValueError:
        return iso


@st.cache_resource(show_spinner="Carregando a base de normas (só na primeira vez)...")
def preparar_busca():
    """Carrega modelo e índice uma única vez para todos os usuários do app."""
    from rag.busca import abrir_colecao, buscar, matriz_vetores

    abrir_colecao()
    matriz_vetores()
    buscar("aquecimento", k=1)  # carrega o modelo e a busca por palavras
    return True


@st.cache_data
def datas_da_base() -> dict[str, list[str]]:
    """{norma: [datas de consulta]} lidas dos trechos que estão no índice."""
    from rag.textos import carregar_trechos

    datas = defaultdict(set)
    for t in carregar_trechos():
        datas[t["norma"]].add(t["data_consulta"])
    return {norma: sorted(d) for norma, d in sorted(datas.items())}


def mostrar_datas():
    datas = datas_da_base()
    todas = sorted({d for ds in datas.values() for d in ds})
    if len(todas) == 1:
        st.caption(f"Normas consultadas nos sites oficiais em **{_data_br(todas[0])}**.")
    else:
        st.caption(
            f"Normas consultadas nos sites oficiais entre **{_data_br(todas[0])}** "
            f"e **{_data_br(todas[-1])}**."
        )
    with st.expander("Normas na base e data de consulta"):
        for norma, ds in datas.items():
            st.markdown(f"- {norma}: {', '.join(_data_br(d) for d in ds)}")
        st.markdown(
            "Mudanças publicadas depois dessas datas **não** estão na base. "
            "Leis de outros estados não estão na base."
        )


def mostrar_trechos(trechos: list[dict], citados: list[int]):
    usados = [n for n in range(1, len(trechos) + 1) if n in citados]
    outros = [n for n in range(1, len(trechos) + 1) if n not in citados]
    titulo = f"Trechos citados na resposta ({len(usados)})" if usados else "Trechos encontrados pela busca"
    with st.expander(titulo, expanded=bool(usados)):
        for n in usados or outros:
            _um_trecho(n, trechos[n - 1])
    if usados and outros:
        with st.expander(f"Outros trechos que a busca trouxe e a resposta não usou ({len(outros)})"):
            for n in outros:
                _um_trecho(n, trechos[n - 1])


def _um_trecho(n: int, t: dict):
    st.markdown(f"**[{n}] {t['citacao']}**")
    st.markdown(f"> {t['texto']}")
    fonte = f"[fonte oficial]({t['fonte_url']})" if t.get("fonte_url") else "fonte oficial"
    st.caption(f"{fonte} · consultada em {_data_br(t.get('data_consulta', ''))}")


def mostrar_resposta(r: dict):
    """Mostra uma resposta já pronta (do histórico da conversa)."""
    st.markdown(r["texto"])
    if r["destino"]:
        st.warning(AVISO_DESTINO, icon="⚠️")
    if r["trechos"]:
        mostrar_trechos(r["trechos"], r["citados"])


# ----------------------------------------------------------------- tela
st.title("Assistente de ICMS e DIFAL")
st.write(
    "Pergunte sobre ICMS e DIFAL. A resposta usa só os trechos das normas da base "
    "e cita cada um. Foco: **São Paulo**."
)
mostrar_datas()

with st.sidebar:
    st.header("Como usar")
    st.markdown(
        "1. Escreva a pergunta na caixa de baixo.\n"
        "2. Leia a resposta e os números entre colchetes, como **[2]**: cada número "
        "aponta para um trecho de norma, listado embaixo da resposta.\n"
        "3. Confira o trecho no site oficial antes de decidir."
    )
    st.info(
        "Este assistente ajuda a achar e entender a norma. Ele **não substitui** "
        "a análise de um profissional nem a consulta à SEFAZ.",
        icon="ℹ️",
    )
    if st.button("Limpar conversa"):
        st.session_state.historico = []

if "historico" not in st.session_state:
    st.session_state.historico = []

for item in st.session_state.historico:
    with st.chat_message("user"):
        st.markdown(item["pergunta"])
    with st.chat_message("assistant"):
        mostrar_resposta(item)

pergunta = st.chat_input("Ex.: Quem recolhe o DIFAL na venda para não contribuinte de outro estado?")
if pergunta:
    with st.chat_message("user"):
        st.markdown(pergunta)
    with st.chat_message("assistant"):
        from rag.resposta import SemChaveAPI, responder

        try:
            preparar_busca()
            with st.spinner("Procurando os trechos das normas..."):
                r = responder(pergunta)
            st.write_stream(r.texto)
        except SemChaveAPI as erro:
            st.error(str(erro))
            st.stop()
        except Exception as erro:  # rede, limite de uso da API, etc.
            st.error(f"Não consegui gerar a resposta agora. Detalhe técnico: {erro}")
            st.stop()

        item = {
            "pergunta": pergunta,
            "texto": r.completo,
            "trechos": r.trechos,
            "citados": r.citados(),
            "destino": r.depende_do_destino,
        }
        if item["destino"]:
            st.warning(AVISO_DESTINO, icon="⚠️")
        if r.trechos:
            mostrar_trechos(r.trechos, item["citados"])
        st.session_state.historico.append(item)
