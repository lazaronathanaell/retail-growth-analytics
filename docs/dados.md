# Dados: origem, contrato e anonimização

## Origem

O extrato original é um recorte de um case de varejo: **330 lojas**, 27 UFs,
5 regiões, com vendas, fluxo de pessoas, tickets e área de vendas nos períodos
**Act** (ano corrente) e **LY** (ano anterior).

O arquivo bruto **não é versionado** (`data/raw/` está no `.gitignore`). O que
está no repositório é o dataset publicado:

| Arquivo | Conteúdo |
|---|---|
| `data/retail_stores.csv` | 330 lojas, 10 colunas canônicas, anonimizado |
| `data/deidentify_report.json` | Evidência numérica de que a anonimização preservou a análise |

## Contrato de dados

Toda entrada é traduzida para estes nomes (`retail_growth.schema`):

| Coluna | Tipo | Unidade | Descrição |
|---|---|---|---|
| `store_id` | id | – | Código único da loja (pseudônimo no dataset publicado) |
| `state` | categoria | – | UF (sigla) |
| `region` | categoria | – | Região geográfica |
| `area_m2` | área | m² | Área de vendas; `<= 1` é tratada como ausente |
| `net_sales_current` | medida | R$ | Venda líquida no período atual |
| `net_sales_previous` | medida | R$ | Venda líquida no mesmo período do ano anterior |
| `footfall_current` | medida | pessoas | Pessoas que entraram na loja no período atual |
| `footfall_previous` | medida | pessoas | Idem, ano anterior |
| `transactions_current` | medida | cupons | Transações concluídas no período atual |
| `transactions_previous` | medida | cupons | Idem, ano anterior |

### Compatibilidade com o extrato original

A camada de schema aceita os cabeçalhos legados sem nenhum ajuste manual:

| Original | Canônico |
|---|---|
| `Cod_Loja` | `store_id` |
| `SV_CEA` | `area_m2` |
| `REGIAO` | `region` |
| `UF` | `state` |
| `Sale $ Act` / `Sale $ LY` | `net_sales_current` / `net_sales_previous` |
| `Fluxo Act` / `Fluxo LY` | `footfall_current` / `footfall_previous` |
| `Tickets Act` / `Tickets LY` | `transactions_current` / `transactions_previous` |

Para integrar uma nova fonte, basta adicionar o alias em
[`schema.ALIASES`](../src/retail_growth/schema.py).

## Anonimização

O objetivo era duplo: **não identificar o varejista** e **não permitir casar loja
a loja** com números reais — sem destruir as conclusões da análise.

### Como funciona

1. **Pseudônimos determinísticos.** Cada loja recebe `UF` + sequência (`SP014`).
   A ordem é definida por `sha256(seed + código original)`, então a numeração
   não revela a ordem original nem o tamanho da loja.
2. **Fator multiplicativo compartilhado.** Cada loja recebe um fator lognormal
   (σ = 2%) aplicado **igualmente aos dois períodos**. Consequência: o YoY de
   cada loja é preservado exatamente.
3. **Ruído por campo.** Vendas, fluxo, tickets e área recebem ruído independente
   (σ = 1%, 1%, 1% e 1,5%), quebrando a correspondência exata com o original.
4. **Arredondamento.** Contagens voltam a inteiros; moeda, a 2 casas.

### Evidência de utilidade

Medida entre original e publicado (mesma ordem de linhas):

| Métrica | Resultado | Leitura |
|---|---|---|
| Spearman de vendas | **0,9989** | ranking praticamente idêntico |
| Spearman de venda/m² | **0,9987** | produtividade preservada |
| Diferença máxima de YoY | **9,8e-10** | variação idêntica |
| Sobreposição do top-20 | **95%** | mesmas lojas no topo |
| Razão do total de vendas | **0,9997** | magnitude preservada |

Reproduza com:

```bash
retail-growth anonymize --input data/raw/retail_case_raw.xlsx
```

O comando reescreve `data/retail_stores.csv` e `data/deidentify_report.json`
(mesma `seed` → mesmo resultado).

## Limitações

- O dataset publicado **não** deve ser tratado como contabilidade: os valores são
  sintéticos por construção.
- A anonimização protege contra identificação direta; não é um mecanismo de
  privacidade diferencial formal (não há garantia de ε).
- A estrutura estatística preservada é a do recorte Act vs LY. Séries temporais,
  sazonalidade e mix de produto não fazem parte deste extrato.

## Qualidade

O pipeline roda 10 verificações automáticas (`retail-growth qa`): valores ausentes,
unicidade da chave, área inválida, medidas negativas, tickets > fluxo, cobertura de
UFs, denominadores zero, outliers robustos de venda/m² e de YoY, e fechamento da
decomposição.

Resultado atual: **0 erros, 2 alertas** (1 loja sem área válida e 4 outliers de YoY
mantidos na análise de propósito).
