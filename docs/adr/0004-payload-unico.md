# ADR 0004 — Um payload, quatro mídias

**Status:** aceito · **Data:** 2026-12

## Contexto

O projeto original gerava Excel, HTML e PPTX em scripts separados, cada um
recalculando indicadores a partir do Excel intermediário. Na prática, as três
mídias podiam divergir — e divergiam quando um limiar mudava.

## Decisão

Serializar um único objeto `Analysis` em um payload JSON-safe
(`reporting.dataset.build_report_data`) e fazer **todas** as mídias consumirem
esse payload:

- HTML: `window.__RETAIL_GROWTH__` em `data.js`;
- PPTX: mesma função, passada para `write_deck`;
- Excel: gerado a partir de `Analysis` (mesmo objeto, sem round-trip por arquivo);
- Markdown: idem, com a narrativa de `insights.py`.

## Alternativas consideradas

- **Cada mídia lê o Excel.** Simples, mas cria dependência de formato e permite
  divergência por arredondamento.
- **Template único que gera tudo.** Acopla apresentação e formato; PPTX não é
  template.

## Consequências

- É impossível o slide contrariar o relatório por construção.
- O payload vira contrato testável (`tests/test_pipeline.py` valida chaves,
  contagens e ausência de `NaN`).
- O JSON tem ~480 KB: aceitável; poderia ser paginado se crescesse.
- Nova mídia = novo consumidor do payload, sem tocar no núcleo.
