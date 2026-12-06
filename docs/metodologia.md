# Metodologia

Este documento explica **por que** cada conta é feita do jeito que é. As fórmulas
vivem em [`src/retail_growth/`](../src/retail_growth) e os parâmetros em
[`config/analysis.toml`](../config/analysis.toml).

---

## 1. Base analítica

### 1.1 Leitura e validação

- Entrada: Excel ou CSV, cabeçalho legado ou canônico (`schema.ALIASES`).
- Colunas numéricas convertidas com `pd.to_numeric(errors="coerce")`: texto
  inválido vira `NaN` em vez de derrubar o pipeline.
- `region` é normalizada com `Title Case` e `state`/`store_id` com `upper`/`strip`.
- **Nenhuma linha é descartada.** Problemas aparecem no `QualityReport`.

### 1.2 Área inválida

`area_m2 <= 1` (o extrato usa `-1` como sentinela) é tratada como **ausência de
dado**, não como zero:

```
area_m2_válida = area_m2  se area_m2 > min_area_m2
                 NaN      caso contrário
```

A loja continua nas vendas, no fluxo e nos tickets; só fica fora do cálculo de
venda/m². Zerar a área produziria `inf` e contaminaria qualquer média.

### 1.3 Divisão segura

Toda razão passa por `safe_divide`, que transforma denominador `0` em `NaN`:

```
safe_divide(a, b) = a / NaN   se b == 0
                  = a / b     caso contrário
```

Sem isso, uma loja com `fluxo = 0` geraria `inf` e envenenaria medianas e somas.

---

## 2. Métricas por loja

### 2.1 Variação ano contra ano

```
Δvendas      = vendas_Act - vendas_LY
Δvendas_%    = vendas_Act / vendas_LY - 1
```

O mesmo padrão para fluxo e tickets.

### 2.2 Indicadores derivados

```
conversão    = tickets / fluxo
ticket_médio = vendas / tickets
venda/m²     = vendas / área_válida
```

Cada um é calculado para `Act` e `LY`, e a variação é `Act / LY - 1`.

### 2.3 Decomposição exata

A identidade contábil da loja é:

```
vendas = fluxo × conversão × ticket_médio
```

Tomando logaritmo:

```
ln(vendas_Act / vendas_LY) = ln(fluxo_Act/fluxo_LY)
                           + ln(conversão_Act/conversão_LY)
                           + ln(ticket_Act/ticket_LY)
```

Três propriedades úteis:

1. **É uma soma** — então as contribuições são comparáveis e somam 100% da variação.
2. **É exata** — o resíduo é erro de ponto flutuante (~1e-16), verificado no `QA`.
3. **Não depende da base** — uma loja pequena e uma grande são comparáveis em log.

O **driver** de uma loja em queda é a alavanca com a maior contribuição negativa.
Lojas em crescimento recebem o driver `Crescimento`.

> Por que não usar "maior variação percentual"? Porque em lojas com base pequena
> uma variação de 5% pode gerar um `R$` irrelevante e, ainda assim, virar o
> driver. A contribuição em log já pondera o efeito relativo real.

---

## 3. Agregação por recorte

**Regra: somar antes de dividir.**

Para um recorte *g* (UF, região, rede):

```
conversão(g) = Σ tickets(g) / Σ fluxo(g)
ticket(g)    = Σ vendas(g) / Σ tickets(g)
venda/m²(g)  = Σ vendas(g) / Σ área(g)
```

Nunca a média das razões das lojas: isso daria o mesmo peso a uma loja de
R$ 5 milhões e a uma de R$ 200 milhões. Há teste automatizado para essa distinção
(`tests/test_aggregate.py`).

Área do recorte é `NaN` se nenhuma loja do grupo tiver área válida — e não `0`.

---

## 4. Segmentação de produtividade

### 4.1 Benchmarks

- Benchmark da UF: **mediana** de `venda/m²` das lojas daquela UF.
- Benchmark da região: mediana da região.
- Benchmark da rede: mediana nacional (usado no nível UF).
- Alvo de convergência: **p75** nacional.

Mediana, e não média, porque a distribuição de venda/m² tem cauda à direita. A
média é inflada por poucas lojas excepcionais e faria metade da rede parecer
"abaixo do esperado" por definição.

### 4.2 Classificação

```
desvio = venda/m²_loja / mediana_UF - 1
```

| Condição | Classe |
|---|---|
| `desvio >= +20%` | Superperforming |
| `desvio <= -20%` | Subperforming |
| caso contrário | Neutro |
| sem venda/m² | Sem dado |

O limiar é **inclusivo** nos dois extremos e vem de
`config.productivity.threshold_pct`.

### 4.3 Grupo comparável (porte)

Comparar toda a rede contra a mesma mediana mistura formatos: uma loja de 900 m² e uma
de 3.000 m² têm produtividade estruturalmente diferente. Por isso cada loja também é
comparada ao **grupo comparável**:

```
grupo = região × faixa de área (até 1.200 / 1.200–1.800 / 1.800–2.500 / acima de 2.500 m²)
benchmark_peer = mediana da venda/m² do grupo
```

Fallback explícito, nesta ordem: grupo regional (n ≥ 8) → faixa nacional (n ≥ 8) →
mediana da região. O campo `peer_scope` registra qual recorte foi usado em cada loja,
então o benchmark é auditável.

**Por que importa:** no dataset atual o efeito de porte é monotônico — a mediana da
faixa até 1.200 m² é **+56%** acima da rede, e a acima de 2.500 m² é **−36%**. Com o
benchmark por porte, **92 de 330 lojas (28%)** mudam de classe: quase um terço do
diagnóstico de produtividade era explicado por tamanho, não por execução.

---

## 5. Priorização de ações

### 5.1 Score

```
gap    = max(-Δvendas, 0)                       # só perdas, em R$
escala = 1 + traffic_weight × ln(1 + fluxo_Act)
score  = gap × escala
```

A lógica: a mesma perda em R$ é mais fácil de reverter numa loja de alto fluxo
(há mais gente passando para converter). `traffic_weight = 0,10` é uma escolha
explícita e configurável — não um número mágico escondido.

O score **ordena** a fila. Não é previsão de retorno: isso exigiria teste em campo.

### 5.2 Playbook por driver

| Driver | Primeira ação |
|---|---|
| Fluxo | Ativar demanda local (mídia regional, CRM, parcerias, vitrine) e checar sortimento/ruptura **antes** de comprar tráfego |
| Conversão | Escala de atendimento, treinamento, visual merchandising, disponibilidade de tamanhos, fila/checkout |
| Ticket médio | Mix, upsell/cross-sell, bundles, categorias âncora, revisão de preço/promoção |
| Crescimento | Proteger conversão e replicar a prática em lojas similares |

---

## 6. Estatística

### 6.1 Bootstrap do YoY

A incerteza relevante é **entre lojas**, não entre métricas. Por isso reamostramos
lojas com reposição (1.000 vezes) e recalculamos `Σvendas_Act / Σvendas_LY - 1`:

```
IC 95% = [percentil 2,5% ; percentil 97,5%] da distribuição bootstrap
```

Determinístico para uma dada `seed` (42) — o relatório é reproduzível.

### 6.2 Encolhimento bayesiano empírico

UF com 1 ou 2 lojas tem média instável e poderia liderar o ranking por acaso.
Aplicamos:

```
peso        = n / (n + k)
valor_ajust  = peso × yoy_local + (1 - peso) × yoy_rede
```

com `k = 10`: são necessárias ~10 lojas para confiar metade no dado local. É uma
aproximação normal-normal documentada, não um modelo hierárquico completo.

### 6.3 Kruskal-Wallis

Teste não paramétrico de uma via entre as 5 regiões, aplicado a:

- variação YoY das lojas;
- venda/m² das lojas.

A pergunta: *as diferenças entre regiões são maiores que o ruído dentro delas?*

Resultado atual: `p = 0,414` (YoY) e `p = 0,112` (produtividade). Ou seja: **não**
há evidência de diferença regional agregada. Isso não invalida a análise — muda a
conclusão: a decisão deve ser tomada por UF e por loja, não por região.

### 6.4 Teste por UF com FDR

Descer para as 27 UFs multiplica as comparações e, com isso, a chance de falso
positivo. O teste de cada UF contra a rede usa a mesma lógica de bootstrap do YoY:
o p-valor é `2 × min(P(θ* ≤ rede), P(θ* ≥ rede))`, ou seja, "o valor da rede está
dentro da distribuição reamostrada da UF?".

Em seguida, os 27 p-valores passam por **Benjamini-Hochberg** (FDR) e são comparados
com `fdr_alpha = 5%`. UFs com menos de `min_test_stores` (5) lojas **não são testadas**:
com 1–2 lojas o bootstrap é degenerado e produziria p = 0 artificialmente.

Resultado atual: das 17 UFs testadas, **nenhuma** se separa da rede (menor p ajustado
0,204). Conclusão: o GPI é **priorização**, não inferência — e o relatório diz isso.

### 6.5 Incerteza do rank (reamostragem + pesos)

A sensibilidade de pesos mede a dúvida sobre o *método*; falta medir a dúvida sobre
os *dados*. Em cada uma de `n_bootstrap` reamostragens (400), as lojas são sorteadas
com reposição dentro da UF e todo o índice é recalculado com um peso sorteado de
Dirichlet. Saem duas medidas:

- `top_share_boot`: fração das reamostragens em que a UF fica no top 10;
- `top_set_overlap`: sobreposição média (Jaccard) entre o top 10 base e o de cada
  reamostra — "o shortlist se mantém?".

Resultado atual: 1 de 10 UFs é estável (≥90%) e a sobreposição média é 47%. Ou seja:
o **grupo** é sinal, a **ordem** é ruído.

### 6.6 Outliers

Z-score robusto `(x - mediana) / (1,4826 × MAD)`, com `|z| > 3,5` marcando alerta.
Outliers **permanecem** na análise (são lojas reais); o `QA` apenas avisa. Para
venda/m² o cálculo é feito em escala log, por causa da assimetria.

---

## 7. Triangulação do potencial

Detalhada em [triangulacao.md](triangulacao.md). Resumo:

| Lente | Métrica base |
|---|---|
| Momento | YoY agregado encolhido |
| Folga | gap em R$ até p50/p75 ÷ vendas |
| Risco | IQR do YoY, HHI de vendas, peso das lojas em queda |

Cada lente vira percentil 0–100; o GPI é a média ponderada (0,40 / 0,40 / 0,20).
A análise de sensibilidade é **parte do método**, não um extra.

---

## 8. Reprodutibilidade

- `seed` única para bootstrap, Dirichlet e anonimização;
- versões de dependências em `pyproject.toml`;
- `config.fingerprint()` (SHA-256 curto) gravado em todo relatório;
- testes de invariantes: decomposição fecha, ranks são permutação, GPI recomputa
  igual, mesma entrada produz mesma saída.

---

## 9. Limitações

1. **Três lentes internas.** Falta contexto de mercado (população, renda,
   concorrência, canibalização).
2. **Potencial é teto.** Assume convergência sem mudança de formato, mix ou praça.
3. **Sem série temporal.** Act vs LY, sem sazonalidade ou tendência.
4. **Sem elasticidade.** Não mede impacto de preço, mídia ou sortimento.
5. **Dados anonimizados.** Os números não são contábeis; a estrutura é que importa.

---

## Referências rápidas

- Efron & Tibshirani, *An Introduction to the Bootstrap* (1993) — IC percentil.
- James & Stein (1961) — encolhimento de estimativas.
- Kruskal & Wallis (1952) — teste de uma via por ranks.
- OECD/Handbook on Composite Indicators — normalização por rank e análise de
  sensibilidade de pesos.
