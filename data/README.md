# Dados

```
data/
├── retail_stores.csv        # dataset publicado (anonimizado) — versionado
├── deidentify_report.json   # prova de que a anonimização preservou a análise
└── raw/                     # extrato original — NÃO versionado (.gitignore)
```

## `retail_stores.csv`

330 lojas · 10 colunas canônicas · UTF-8 com BOM · separador `,` · decimal `.`

| Coluna | Unidade | Descrição |
|---|---|---|
| `store_id` | – | Pseudônimo no formato `UF000` |
| `state` | – | UF (sigla) |
| `region` | – | Região geográfica |
| `area_m2` | m² | Área de vendas (`<= 1` = não informada) |
| `net_sales_current` | R$ | Venda líquida no período atual |
| `net_sales_previous` | R$ | Venda líquida no ano anterior |
| `footfall_current` | pessoas | Entrada de pessoas no período atual |
| `footfall_previous` | pessoas | Entrada de pessoas no ano anterior |
| `transactions_current` | cupons | Transações concluídas no período atual |
| `transactions_previous` | cupons | Transações concluídas no ano anterior |

> Os valores são **sintéticos por construção** (anonimização com ruído calibrado).
> Servem para demonstrar método, não para contabilidade.

## Reprodução

```bash
retail-growth anonymize --input data/raw/retail_case_raw.xlsx
retail-growth analyze
```

Com o `raw/` presente, `make data` regenera o CSV. Sem ele, o CSV versionado já
basta para `make run`.

Detalhes de origem, contrato e anonimização: [`docs/dados.md`](../docs/dados.md).
