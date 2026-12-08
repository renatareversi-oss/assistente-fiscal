# Assistente de dúvidas fiscais (ICMS e DIFAL)

Assistente que responde perguntas sobre ICMS e DIFAL citando o trecho exato da
norma usada. Foco inicial: **São Paulo**.

- Linguagem: Python
- Interface: Streamlit
- Hospedagem: Streamlit Community Cloud

**Qualidade da busca (07/12/2026):** em 30 perguntas de avaliação, o trecho
certo aparece entre os 3 primeiros resultados em **15 de 30 (50%)**. Veja
[Qualidade da busca](#qualidade-da-busca).

## Estado atual

- [x] Base de normas: textos oficiais divididos em trechos citáveis. Veja [`normas/README.md`](normas/README.md).
- [x] Busca dos trechos (RAG): busca híbrida (por sentido + por palavras). Veja [Busca](#busca).
- [x] Resposta escrita pelo Claude, citando cada trecho. Veja [Resposta](#resposta).
- [x] Interface em Streamlit (`app.py`). Veja [Rodar e publicar o app](#rodar-e-publicar-o-app).

## Estrutura

```
normas/     textos oficiais (originais e processados)
app.py      a tela do assistente (Streamlit)
rag/        a busca (modelo de embeddings, banco vetorial, busca por palavras) e a resposta (resposta.py)
indice/     o banco vetorial (Chroma) já pronto, para o app não recalcular nada
avaliacao/  as 30 perguntas de avaliação, com trecho e resposta esperados
scripts/    programas que baixam e processam as normas, criam o índice e medem a busca
tests/      testes automáticos (pytest), rodados no GitHub a cada push
```

## Busca

Para cada pergunta, o assistente procura os trechos de norma **em vigor** mais
relevantes, de duas formas, e junta os resultados:

1. **Por sentido (embeddings):** cada trecho foi transformado numa lista de
   números que representa o seu sentido, usando o modelo gratuito
   `intfloat/multilingual-e5-small` na versão **quantizada** (números guardados
   com menos precisão, o que deixa o modelo 4x menor e com resultados quase
   iguais), bom em português, roda sem chave de API e sem placa de vídeo. Esses números ficam no banco vetorial Chroma, em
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
modelo (cerca de 120 MB) é baixado do Hugging Face e guardado em `.cache/`.

## Resposta

`rag/resposta.py` junta a busca com o Claude (o modelo de linguagem, LLM, que
escreve o texto):

1. A busca traz os 8 trechos mais relevantes para a pergunta.
2. Os trechos vão numerados para o Claude (`claude-opus-5-5`), com a ordem de
   responder **só** com base neles e de citar cada um no formato
   `[2] (LC 87/1996, art. 4º, § 2º, II)`, usando o campo `citacao`.
3. Se os trechos não bastam, a resposta diz que não achou base e não adivinha.
4. Quando a resposta depende da lei do estado de destino (a base só tem SP), o
   app mostra um aviso. O aviso aparece quando o Claude marca a resposta assim
   **ou** quando a pergunta fala de DIFAL ou de operação com outro estado.
5. Embaixo da resposta o app lista os trechos citados, com link para a fonte
   oficial e a data da consulta.

## Rodar e publicar o app

No seu computador:

```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # e cole a sua chave
streamlit run app.py
```

O arquivo `.streamlit/secrets.toml` não vai para o GitHub (está no `.gitignore`).

No Streamlit Community Cloud: **Create app** > escolha este repositório, a
branch `main` e o arquivo `app.py` > em **Advanced settings** escolha Python
3.12 e cole em **Secrets**:

```toml
ANTHROPIC_API_KEY = "sk-ant-..."
```

Memória: o app usa cerca de 560 MB no pico (medido com o app rodando e com
`python scripts/medir_memoria.py`), abaixo do limite de cerca de 1 GB do plano
gratuito.


## Qualidade da busca

O arquivo [`avaliacao/perguntas.jsonl`](avaliacao/perguntas.jsonl) tem 30
perguntas sobre ICMS em SP (alíquotas, fato gerador, base de cálculo, crédito,
substituição tributária, importação, obrigações do RICMS e DIFAL). Cada uma
traz os trechos que respondem a ela (o dispositivo da LC 87/1996 e os
equivalentes da Lei SP 6.374/1989 e do RICMS) e uma resposta esperada, para
avaliar a resposta do assistente mais tarde.

```bash
python scripts/avaliar_busca.py       # resumo e perguntas que erraram
python scripts/avaliar_busca.py -v    # os 3 primeiros resultados de cada pergunta
```

| Data | Modelo | Acerto@3 | Acerto@5 | Acerto@8 | MRR |
|---|---|---|---|---|---|
| 07/12/2026 | e5-small completo (fp32) | 15/30 (50%) | 15/30 (50%) | 18/30 (60%) | 0,40 |
| 07/12/2026 | e5-small quantizado (o do app, PR #21) | 15/30 (50%) | 15/30 (50%) | 16/30 (53%) | 0,42 |
| 08/12/2026 | e5-small quantizado, base corrigida (redações antigas, DDTT, Anexo XV) | 15/30 (50%) | 16/30 (53%) | 16/30 (53%) | 0,41 |

- **Acerto@3:** o trecho certo está entre os 3 primeiros resultados.
- **Acerto@8:** entre os 8 trechos que o app entrega ao modelo de linguagem para responder.
- **MRR:** média de 1/posição do primeiro trecho certo (1,0 = sempre em 1º lugar).

Estas 30 perguntas são um conjunto **separado**: não as use para escolher
pesos ou modelos (para isso existem as 18 de `scripts/testar_busca.py`),
senão o número deixa de medir de verdade. Atualize a tabela sempre que mudar
a busca, o modelo ou as normas.

