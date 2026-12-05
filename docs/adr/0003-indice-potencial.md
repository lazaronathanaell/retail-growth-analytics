# ADR 0003 — Índice relativo com sensibilidade obrigatória

**Status:** aceito · **Data:** 2026-12

## Contexto

Era preciso ranquear UFs por potencial de crescimento. Qualquer índice ponderado
embute julgamento — e um ranking que muda quando o peso muda não deveria orientar
investimento.

## Decisão

1. **Três lentes independentes** (momento, folga, risco), cada uma em percentil
   0–100, combinadas num GPI com pesos explícitos (0,40 / 0,40 / 0,20).
2. **Normalização relativa** (percentil entre UFs), acompanhada sempre do valor
   **absoluto em R$** na mesma tabela.
3. **Sensibilidade como parte do método**: 4 esquemas alternativos + pesos por
   entropia + 2.000 sorteios Dirichlet, com rank p10–p90 e `top_window_share`.
4. Os pesos ficam em `config/analysis.toml`, não no código.

## Alternativas consideradas

- **Um score absoluto (R$ de gap).** Favoriza SP/RJ/MG por tamanho e chamaria de
  "oportunidade" o que é só escala.
- **Só YoY.** Ignora produtividade e risco; premia base pequena.
- **Pesos fixos sem teste.** Aparência de objetividade sem robustez.
- **Machine learning.** Não há variável-alvo (não há "crescimento futuro"
  observado); treinar algo aqui seria overfitting com verniz.

## Consequências

- O relatório às vezes diz "4 de 10 UFs são estáveis" — desconfortável e correto.
- Percentil esconde magnitude; a mitigação é a coluna em R$ ao lado.
- Qualquer pessoa pode discordar dos pesos e re-rodar: é um parâmetro, não um
  segredo.
