# Assistente de dúvidas fiscais (ICMS e DIFAL)

Assistente que responde perguntas sobre ICMS e DIFAL citando o trecho exato da
norma usada. Foco inicial: **São Paulo**.

- Linguagem: Python
- Interface: Streamlit
- Hospedagem: Streamlit Community Cloud

## Estado atual

- [x] Base de normas: textos oficiais divididos em trechos citáveis. Veja [`normas/README.md`](normas/README.md).
- [x] Busca dos trechos (RAG): busca híbrida (por sentido + por palavras). Veja [Busca](#busca).
- [ ] Interface em Streamlit

## Estrutura

```
normas/     textos oficiais (originais e processados)
rag/        a busca: modelo de embeddings, banco vetorial e busca por palavras
indice/     o banco vetorial (Chroma) já pronto, para o app não recalcular nada
scripts/    programas que baixam e processam as normas e criam o índice
```

## Busca

Para cada pergunta, o assistente procura os trechos de norma **em vigor** mais
relevantes, de duas formas, e junta os resultados:

1. **Por sentido (embeddings):** cada trecho foi transformado numa lista de
   números que representa o seu sentido, usando o modelo gratuito
   `intfloat/multilingual-e5-small` (bom em português, roda sem chave de API e
   sem placa de vídeo). Esses números ficam no banco vetorial Chroma, em
   `indice/chroma/`. Assim a busca acha "diferencial de alíquota" mesmo quando
   a norma diz "diferença entre a alíquota interna e a interestadual".
2. **Por palavras (BM25):** a busca clássica, que valoriza os termos técnicos
   iguais aos da pergunta ("GNRE", "não contribuinte"...).

```python
from rag.busca import buscar

for r in buscar("Quem recolhe o DIFAL na venda para não contribuinte?", k=5):
    print(r["citacao"], "-", r["texto"])
```

Cada resultado traz a `citacao` pronta, o `texto` do trecho, a `fonte_url` e a
`data_consulta`. Dá para filtrar por norma: `buscar(..., normas=["lc-87-1996"])`.

```bash
pip install -r requirements.txt
python scripts/testar_busca.py        # testa com 18 perguntas de DIFAL
python scripts/criar_indice.py        # recria o índice (cerca de 15 min em CPU)
```

Recrie o índice sempre que as normas forem atualizadas. Na primeira execução o
modelo (cerca de 470 MB) é baixado do Hugging Face e guardado em `.cache/`.
