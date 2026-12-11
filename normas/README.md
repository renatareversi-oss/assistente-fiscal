# Base de normas do assistente fiscal

Esta pasta guarda os textos oficiais das normas de ICMS e DIFAL usadas pelo
assistente, já divididos em **trechos citáveis** (pedaços que podem ser citados
com precisão: artigo, parágrafo, inciso, alínea e item).

## Normas

| Norma | O que é (em termos simples) | Fonte oficial | Situação |
|---|---|---|---|
| RICMS/SP (Decreto 45.490/2000) | Regulamento do ICMS de São Paulo: o "manual" detalhado de como o imposto funciona no estado | SEFAZ-SP, texto integral | processada |
| Lei SP 6.374/1989 | Lei estadual que cria o ICMS em São Paulo; o RICMS detalha essa lei | SEFAZ-SP | processada |
| LC 87/1996 (Lei Kandir) | Lei nacional com as regras gerais do ICMS, que todos os estados seguem | Planalto (página salva pelo navegador) | processada |
| EC 87/2015 | Emenda à Constituição que criou o DIFAL (diferença entre a alíquota interna do estado de destino e a interestadual) nas vendas a consumidor final não contribuinte | Planalto (página salva pelo navegador) | processada |
| LC 190/2022 | Lei que colocou as regras do DIFAL dentro da Lei Kandir | Planalto (página salva pelo navegador) | processada |
| Convênio ICMS 236/2021 | Acordo entre os estados, no CONFAZ, com o passo a passo do DIFAL | CONFAZ (página salva pelo navegador) | processada |

As datas de consulta e os endereços exatos de cada página estão em
[`catalogo.json`](catalogo.json) e nos arquivos `originais/<id>/manifesto.json`.

## Como as pastas estão organizadas

```
normas/
├── catalogo.json              resumo de todas as normas (fonte, data, contagens)
├── originais/<id>/            cópia fiel da página oficial (HTML compactado, .gz)
│   └── manifesto.json         endereço, data da consulta e hash SHA-256 de cada página
└── processadas/<id>/
    ├── trechos.jsonl          um dispositivo por linha (o menor pedaço citável)
    ├── artigos.jsonl          um artigo inteiro por linha, só com o texto em vigor
    └── texto.md               a norma inteira para leitura humana
```

O formato **JSONL** (JSON Lines) é um arquivo de texto em que cada linha é um
registro independente. É fácil de ler em Python linha a linha, sem carregar
tudo na memória.

### Campos de `trechos.jsonl`

| Campo | Significado |
|---|---|
| `id` | identificador único e estável, ex.: `ricms-sp-2000:art-2:inc-XVII` |
| `citacao` | a citação pronta para mostrar ao usuário, ex.: `RICMS/SP (Decreto 45.490/2000), art. 2º, inciso XVII` |
| `texto` | o texto do dispositivo, como publicado (inclui a nota de redação entre parênteses) |
| `situacao` | `vigente` (em vigor), `revogado` (o dispositivo foi retirado da norma) ou `redacao_anterior` (texto antigo, já substituído; serve só para histórico) |
| `anexo`, `artigo`, `paragrafo`, `inciso`, `alinea`, `item` | a "posição" do trecho dentro da norma |
| `estrutura` | os cabeçalhos acima do trecho (livro, título, capítulo, seção...) |
| `notas` | notas explicativas do site oficial (não são texto da norma) |
| `fonte_url`, `data_consulta` | de onde veio e quando foi consultado |
| `altera` | só em normas que alteram outras (EC 87/2015, LC 190/2022): qual dispositivo o texto entre aspas passou a redigir, ex.: `LC 87/1996, art. 4º, § 2º` |

### Campos de `artigos.jsonl`

Um artigo inteiro (caput, parágrafos, incisos...) apenas com o texto em vigor.
É o tamanho de "pedaço" mais indicado para a busca do RAG (a técnica em que o
assistente primeiro procura os trechos relevantes e depois responde com base
neles). O campo `trechos` lista os `id` dos dispositivos que formam o artigo,
para que a resposta possa citar o inciso exato.

> **Importante para o RAG:** use só registros com `situacao` igual a `vigente`
> para responder. Os registros `redacao_anterior` existem para consultas
> históricas ("qual era a regra em 2020?").

> **Qual norma citar?** A EC 87/2015 e a LC 190/2022 são normas que *alteram*
> outras. Para dizer qual é a regra hoje, prefira citar a LC 87/1996 (texto
> compilado, ou seja, já com todas as alterações aplicadas). Use a LC 190/2022
> para explicar de onde veio a regra e desde quando ela vale.

## Como atualizar

```bash
pip install -r requirements.txt
python scripts/baixar_normas.py        # baixa de novo as páginas da SEFAZ-SP
python scripts/processar_normas.py     # gera de novo os trechos
```

O Planalto e o CONFAZ recusam acessos automáticos vindos de fora do Brasil.
Para essas normas, abra a página no navegador, salve com Ctrl+S
("Página da Web, somente HTML") e registre o arquivo:

```bash
python scripts/registrar_manual.py lc-87-1996 caminho/para/lcp87.htm 2026-12-01
python scripts/processar_normas.py lc-87-1996
```

## Como testar

```bash
pip install pytest
python -m pytest tests/
```

Os testes conferem citações checadas à mão no site oficial (por exemplo, RICMS
art. 52, § 2º, item 1, alínea "a"; art. 254-A; LC 87, art. 33, II, "d") e
garantem que nenhuma norma federal tenha duas redações "vigentes" com a mesma
citação.

## Limitações conhecidas

- A divisão em trechos é automática, a partir da formatação do site. Em alguns
  pontos o site mistura notas e texto; nesses casos o trecho pode vir com a
  posição errada. Sempre confira a citação no site oficial antes de usar em um
  caso real.
- Tabelas (como as de CFOP no Anexo V) viram linhas de texto com colunas
  separadas por `|`.
- O Anexo XVIII do RICMS (energia elétrica) aparece quase todo como redação
  antiga, porque foi revogado pelo Decreto 66.373/2021, com efeitos a partir de
  1º de abril de 2022.
- No RICMS, as "Disposições Transitórias" recomeçam a numeração dos artigos.
  Elas são citadas como "art. 7º das Disposições Transitórias (DDTT)", com id
  `ricms-sp-2000:ddtt-art-7`.
- Em alguns artigos o site mostra a redação antiga em azul e itálico, sem a
  marcação de "revogado". O leitor trata um parágrafo azul como redação
  anterior só quando ele repete um dispositivo que já apareceu no mesmo artigo.
- Quando o site publica o mesmo bloco duas vezes (o Anexo XV aparece inteiro
  duas vezes na página), fica só a primeira cópia.
