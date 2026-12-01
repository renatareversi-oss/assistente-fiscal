# Assistente de dúvidas fiscais (ICMS e DIFAL)

Assistente que responde perguntas sobre ICMS e DIFAL citando o trecho exato da
norma usada. Foco inicial: **São Paulo**.

- Linguagem: Python
- Interface: Streamlit
- Hospedagem: Streamlit Community Cloud

## Estado atual

- [x] Base de normas: textos oficiais divididos em trechos citáveis. Veja [`normas/README.md`](normas/README.md).
- [ ] Busca dos trechos (RAG)
- [ ] Interface em Streamlit

## Estrutura

```
normas/     textos oficiais (originais e processados)
scripts/    programas que baixam e processam as normas
```
