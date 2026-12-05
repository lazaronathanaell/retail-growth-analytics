# ADR 0002 — Anonimização com prova de utilidade

**Status:** aceito · **Data:** 2026-12

## Contexto

O extrato contém vendas reais por loja de um varejista identificável. Publicar isso
num repositório público cria dois riscos: (a) expor números de faturamento de
terceiros; (b) violar a confidencialidade de um processo seletivo.

Ao mesmo tempo, um portfólio de ciência de dados perde valor se o dataset for
aleatório: a análise tem que continuar fazendo sentido.

## Decisão

Publicar um dataset **anonimizado com estrutura preservada**:

1. IDs viram `UF000`, atribuídos por hash (ordem original não vaza).
2. Fator lognormal por loja (σ = 2%) aplicado **igualmente aos dois períodos**,
   preservando o YoY exato de cada loja.
3. Ruído independente por campo (σ = 1%; área 1,5%) para quebrar o casamento com
   os valores originais.
4. Publicar, junto, um `utility report` provando que a análise não mudou
   (Spearman ≥ 0,998; YoY a 1e-9; top-20 com 95% de sobreposição).

O arquivo bruto fica em `data/raw/` (gitignored).

## Alternativas consideradas

- **Publicar o original.** Mais simples e reprodutível; risco de confidencialidade
  inaceitável.
- **Gerar dados 100% sintéticos.** Seguro, mas as conclusões deixariam de refletir
  o case — e o portfólio perderia o argumento.
- **k-anonimato / privacidade diferencial.** Overkill para 330 linhas agregáveis; e
  destruiria a estrutura que dá valor à análise.

## Consequências

- O repositório é publicável sem revisão jurídica.
- O dataset **não é contábil**: os valores foram perturbados. Isso está dito no
  README, no relatório e nos metadados.
- A reprodução exige a `seed` (42) — documentada.
- A anonimização é um script (`retail-growth anonymize`), não um passe manual.
