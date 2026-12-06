# Roadmap de melhorias (com base em pesquisa)

Registro do que a literatura e as referências de mercado sugerem para esta análise,
o que já foi implementado e o que fica como próximo passo. A ordem é **impacto sobre
a decisão ÷ custo de implementação**, não novidade técnica.

---

## O que foi implementado nesta rodada

### 1. Benchmark por porte (grupo comparável)

**Problema:** comparar todas as lojas contra a mediana da UF mistura formatos. Uma loja
de 900 m² e uma de 3.000 m² têm produtividade estruturalmente diferente — a comparação
pune ou absolve pelo tamanho, não pela execução.

**Solução:** grupo comparável = `região × faixa de área` (até 1.200 m², 1.200–1.800,
1.800–2.500, acima de 2.500), com fallback para a faixa nacional (n < 8) e, por fim,
para a região. Cada loja recebe `benchmark_peer`, `sales_per_m2_vs_peer`,
`productivity_flag_vs_peer` e `peer_scope` (qual recorte foi usado).

**Resultado no dataset:** efeito de porte monotônico e forte —

| Faixa | Lojas | Mediana R$/m² | vs rede |
|---|---:|---:|---:|
| Até 1.200 m² | 52 | 19.000 | **+56,1%** |
| 1.200–1.800 m² | 106 | 12.674 | +4,1% |
| 1.800–2.500 m² | 133 | 10.788 | −11,4% |
| Acima de 2.500 m² | 38 | 7.814 | **−35,8%** |

**Consequência:** **92 de 330 lojas (28%)** mudam de classe quando o benchmark vira o
grupo comparável. Ou seja: quase um terço do diagnóstico de produtividade estava sendo
distorcido pelo tamanho da loja.

Referências: benchmarking de produtividade no varejo considera formato e porte como
dimensões estruturais ([Benchmarking Retail Productivity](https://search.library.wisc.edu/article/cdi_proquest_journals_1285326341));
venda por m² só é comparável dentro de faixas semelhantes
([Shopify — vendas por m²](https://www.shopify.com/br/blog/vendas-por-metro-quadrado)).

### 2. GeoJSON 5x menor + normalização de winding

**Problema:** o asset do mapa tinha 5,9 MB (137 mil pontos com ~20 casas decimais) e
anéis com orientação inconsistente — o que faz o d3 interpretar alguns estados como
"complemento do globo" (área esférica absurda) e distorce a projeção.

**Solução:** `scripts/optimize_geodata.py` — precisão de 4 casas (~11 m), Douglas-Peucker
com tolerância de 0,0005° (~55 m), remoção de propriedades não usadas e normalização da
orientação (exterior horário, buraco anti-horário, como o d3-geo espera).

**Resultado:** 5,88 MB → **1,20 MB** (−80%), 137.421 → 61.743 pontos, área esférica
somada 0,2103 sr (Brasil ≈ 0,21). Mapa visualmente idêntico.

Referências: [GeoJSON optimization](https://github.com/curiositech/windags-skills/blob/main/skills/geospatial-data-pipeline/references/geojson-optimization.md).

---

## Backlog priorizado

### Alta prioridade

#### A. Testes por UF com correção de múltiplas comparações

Hoje o Kruskal-Wallis roda em 5 regiões (2 testes). Se descemos para 27 UFs — "esta UF
difere da rede?" — o risco de falso positivo explode. A correção de Benjamini-Hochberg
(FDR) resolve isso e é o padrão em análise de múltiplas hipóteses.

- **O que muda:** coluna `p_ajustado` e flag `difere_da_rede` na tabela de UFs.
- **Esforço:** baixo (statsmodels ou implementação direta; já temos bootstrap por UF).
- **Referência:** [Broad Institute — Multiple testing and FDR](https://www.broadinstitute.org/files/shared/mia/MIASeminarApril212016Rivas_MultipleTestingandFDR.pdf).

#### B. Incerteza do índice, não só dos pesos

A sensibilidade atual varia **pesos**. Falta variar **dados** (reamostragem de lojas)
para responder "o rank de SE muda se outra amostra de lojas tivesse sido observada?".
O manual de indicadores compostos trata isso como etapa obrigatória de robustez.

- **O que muda:** faixa p10–p90 do rank combinando bootstrap de lojas + Monte Carlo de pesos.
- **Esforço:** médio (recalcular o GPI por reamostra; 27 UFs × 500–1.000 réplicas).
- **Referência:** [JRC — COIN, Step 8: Quality control & robustness](https://knowledge4policy.ec.europa.eu/sites/default/files/COIN_2023_Step%208.%20Quality%20control%20%26%20Robustness.pdf).

#### C. Fronteira de eficiência em vez de p75

O "alvo de convergência" hoje é o p75 da venda/m². Métodos de fronteira estimam o
máximo atingível **condicionado ao porte** (quantil regression / SFA) e separam
ineficiência de ruído.

- **O que muda:** potencial calculado contra a fronteira (ex.: quantil 0,9 de
  `ln(venda) ~ ln(área)`), com intervalo.
- **Esforço:** médio-alto; muda o número do potencial e a narrativa da página 4.
- **Referências:** [DEA + regressão em supermercados](https://www.sciencedirect.com/science/article/abs/pii/S0969698925003820);
  [SFA aplicada a varejo](https://orsociety.tandfonline.com/doi/full/10.1080/23302674.2021.1964635).

### Média prioridade

#### D. Geografia real: canibalização e área de influência

O dataset só tem UF. Com lat/long (ou CEP), dá para estimar sobreposição de catchment,
canibalização entre lojas próximas e potencial de novas praças (modelo gravitacional).

- **O que muda:** uma quarta lente de potencial (mercado × concorrência interna) e um mapa de calor por loja.
- **Esforço:** alto (depende de novos dados).
- **Referências:** [retailgravity](https://pypi.org/project/retailgravity/0.1.2/);
  [competição espacial entre lojas](https://www.sciencedirect.com/science/article/abs/pii/S0143622815000983).

#### E. Like-for-like e sazonalidade

Act vs LY pressupõe mesma composição de lojas e mesmo período. Um recorte
*like-for-like* (lojas abertas nos dois períodos) e o alinhamento de calendário
(Páscoa, dias úteis) evitam atribuir a variação ao mix de lojas.

- **O que muda:** KPI `vendas LFL` e nota de comparabilidade no relatório.
- **Esforço:** baixo se houver data de abertura/fechamento; médio se não.

#### F. Decomposição com mais alavancas

Hoje: fluxo × conversão × ticket. Com unidades por ticket (UPT) e preço médio, o
ticket se abre em duas alavancas acionáveis — mix/quantidade vs preço.

- **O que muda:** árvore de drivers de 4 níveis e playbook mais específico.
- **Esforço:** baixo (se houver UPT/peças por cupom).

### Baixa prioridade (mas baratas)

#### G. Orçamento de performance no CI

Hoje o asset do mapa é 1,2 MB. Vale um teste que falhe se o relatório passar de um
limite (ex.: 2 MB de payload) — evita regressão silenciosa.

#### H. Acessibilidade dos gráficos

Os SVGs têm `role="img"` e rótulo, mas falta uma descrição textual dos dados
(`<desc>` com o resumo) e navegação por teclado nas tabelas longas.

#### I. Open Graph / preview social

`<meta property="og:image">` com o print da página 1 — o link do portfólio fica
apresentável no LinkedIn/GitHub.

---

## Como avaliar uma melhoria antes de implementar

1. **Muda uma decisão?** Se o ranking ou a ação não muda, é cosmético.
2. **É auditável?** Parâmetro em `config/analysis.toml` e teste de invariante.
3. **Tem fallback?** Grupo pequeno, dado faltante e NaN precisam de resposta explícita.
4. **Cabe na narrativa?** Se não dá para explicar em uma frase no relatório, não entra.
