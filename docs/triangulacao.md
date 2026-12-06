# Triangulação do potencial de crescimento

> A pergunta "onde investir?" não tem resposta confiável com uma métrica só.
> Este documento explica como as três lentes foram construídas, por que elas são
> independentes e como interpretar o resultado — inclusive quando ele discorda de si mesmo.

---

## 1. O problema de medir "potencial"

Três erros comuns ao ranquear praças para investimento:

| Erro | Consequência |
|---|---|
| Usar só o YoY | Premia quem já cresceu — e quem cresceu por base pequena |
| Usar só o gap de venda/m² | Ignora se a demanda local está subindo ou caindo |
| Somar tudo num score sem testar pesos | O ranking parece objetivo, mas é frágil |

A triangulação ataca os três: **três lentes independentes**, cada uma normalizada,
com a robustez do resultado medida explicitamente.

---

## 2. As três lentes

### 2.1 Momento — "a demanda está a favor?"

Métrica: **variação YoY agregada da UF, encolhida por tamanho de amostra**.

```
yoy_uf      = Σvendas_Act / Σvendas_LY - 1
yoy_encolh  = (n/(n+k)) × yoy_uf + (1 - n/(n+k)) × yoy_rede      k = 10
```

Por que encolher: uma UF com 1 loja pode ter YoY de +11% por acaso. Sem encolhimento,
ela lideraria o ranking de oportunidade. O peso `n/(n+k)` faz a estimativa local
convergir para a rede quando a amostra é pequena.

A UF também recebe um **intervalo de confiança por bootstrap** (1.000 reamostragens
de lojas). UFs cujos intervalos se sobrepõem não devem ser tratadas como
"estatisticamente diferentes".

### 2.2 Folga — "quanto existe no papel?"

Dois cenários de convergência, calculados loja a loja e somados:

```
folga_piso_uf  = Σ_lojas  max(0, p50_nacional - venda/m²_loja) × área_loja
folga_alvo_uf  = Σ_lojas  max(0, p75_nacional - venda/m²_loja) × área_loja
```

- `p50` = mediana nacional de venda/m² (loja típica).
- `p75` = alvo (loja bem executada).

**Estes números são teto teórico, não previsão.** Eles assumem que a loja abaixo do
p75 pode chegar lá sem mudar formato, mix ou praça. Servem para dimensionar ordem
de grandeza e comparar praças — não para prometer resultado no orçamento.

Para comparar praças de tamanhos diferentes, o score usa o gap **relativo**:

```
folga_pct_uf = folga_alvo_uf / vendas_uf
```

### 2.3 Risco — "a praça é frágil?"

Três componentes, todos "quanto maior, pior":

| Componente | O que captura |
|---|---|
| `IQR` do YoY das lojas | Dispersão: uma praça com lojas indo de −30% a +30% é instável |
| `HHI` de vendas | Concentração: dependência de poucas lojas |
| Peso das lojas em queda | Quanto da venda atual está em lojas que caíram |

```
HHI = Σ (vendas_loja / vendas_uf)²
```

HHI próximo de 1 = uma loja domina a UF; próximo de 0 = vendas pulverizadas.

---

## 3. Normalização e índice

Cada lente é convertida em **percentil (0–100)** entre as 27 UFs:

- 100 = melhor posição da lente;
- 0 = pior.

Percentil, e não z-score, porque: (a) é robusto a outliers, (b) dispensa supor
normalidade, (c) é interpretável por qualquer pessoa de negócio.

O **Growth Potential Index** combina:

```
GPI = 0,40 × momento + 0,40 × folga + 0,20 × (100 - risco)
```

### Por que esses pesos?

| Peso | Justificativa |
|---|---|
| Momento 0,40 | Evidência observada, não hipótese. Se a demanda está caindo, crescer é mais difícil. |
| Folga 0,40 | É a parte acionável de curto prazo: existe venda capturável sem abrir loja. |
| Risco 0,20 | Ajuste de confiança, não driver principal. Praça instável merece cautela, não veto. |

Como todo peso é julgamento, ele é **testado** (seção 5) e fica em `config/analysis.toml`.

---

## 4. Da lente à decisão: a matriz

Cruzando momento × folga (corte na mediana, percentil 50):

| | **Folga alta** | **Folga baixa** |
|---|---|---|
| **Momento alto** | **Acelerar** — mercado puxa e há espaço. Investir e replicar. | **Sustentar** — proteger resultado; ganho vem de mix e ticket, não de área. |
| **Momento baixo** | **Recuperar** — prioridade de curto prazo: crescer antes de expandir. | **Reestruturar** — revisar ponto, formato e portfólio. |

> **Leitura importante:** os quadrantes são **relativos ao conjunto de UFs**. Uma
> praça grande pode cair em "Reestruturar" mesmo concentrando o maior potencial
> absoluto em R$ — porque grande parte da venda já está perto do benchmark.
> O relatório mostra **score relativo** e **R$ absoluto** lado a lado justamente
> para evitar essa leitura errada.

### Terceira lente: convergência

Para cada UF, conta-se quantas lentes apontam na direção favorável (3, 2, 1 ou 0):

| Concordância | Rótulo | Interpretação |
|---|---|---|
| 3 de 3 | Consistente (favorável) | Tese sólida |
| 2 de 3 | Convergente | Tese provável; checar a lente que destoa |
| 1 de 3 | Divergente | Não decidir sem dado adicional |
| 0 de 3 | Consistente (desfavorável) | Não priorizar |

No dataset atual: **6 consistentes favoráveis, 7 convergentes, 11 divergentes, 3
consistentes desfavoráveis**. O número alto de divergentes é o próprio argumento
para ter triangulado: mais de um terço das praças não tem resposta clara.

---

## 5. Sensibilidade — a parte que dá credibilidade

Um índice ponderado é uma opinião com aparência de número. Para separar
**sinal** de **escolha de peso**, rodamos três exercícios.

### 5.1 Esquemas alternativos

| Esquema | Momento | Folga | Segurança |
|---|---|---|---|
| Baseline | 0,40 | 0,40 | 0,20 |
| Pesos iguais | 0,33 | 0,33 | 0,33 |
| Foco momento | 0,60 | 0,20 | 0,20 |
| Foco folga | 0,20 | 0,60 | 0,20 |
| Entropia (data-driven) | calculado | calculado | calculado |

Os pesos por **entropia** vêm dos próprios dados: quanto mais dispersa a lente entre
as UFs, mais informação ela carrega e maior o peso. É um contraponto objetivo ao
julgamento.

### 5.2 Monte Carlo sobre os pesos

2.000 sorteios de uma Dirichlet(1, 1, 1) sobre os três pesos, com renormalização.
Para cada UF, medimos:

- **rank mediano** entre as simulações;
- **faixa p10–p90** (barra do gráfico `potencial.html`);
- **`top_window_share`**: em que fração das simulações a UF fica no top 10.

### 5.3 Reamostragem de lojas

Peso é uma fonte de incerteza; **os dados são outra**. Em cada uma das 400
reamostragens, as lojas são sorteadas com reposição dentro da UF e todo o índice é
recalculado (YoY, encolhimento, folga, risco, percentis, GPI) com um peso sorteado
de Dirichlet. O rank resultante responde: *"outra amostra de lojas teria produzido o
mesmo shortlist?"*

Duas leituras saem daí:

- **`top_share_boot`** por UF — em que fração das reamostragens ela fica no top 10;
- **`top_set_overlap`** — sobreposição média (Jaccard) entre o top 10 base e o top 10
  de cada reamostra. É a medida de "o shortlist se mantém?", que importa mais do que
  a ordem exata.

### 5.4 Como ler o resultado

No dataset atual, só **1 das 10 primeiras UFs** fica no top 10 em ≥90% das
reamostragens, e a **sobreposição média do top 10 é 47%**. Isso é desconfortavelmente
honesto — e é o ponto: o grupo de UFs é sinal, a ordem exata dentro dele é ruído.
A conclusão operacional é usar o GPI como **tela de priorização**, não como veredito.

**Regra prática de decisão:**

1. `top_window_share >= 0,90` → tese robusta, pode ir para o plano.
2. `0,70 – 0,90` → tese provável, validar com dado adicional.
3. `< 0,70` → não decidir só com este índice.

---

## 6. Crítica do método

| Crítica possível | Resposta |
|---|---|
| "As lentes não são independentes" | Parcialmente verdade: folga e risco usam a mesma base de vendas. A correlação entre momento e folga é baixa por construção (uma é fluxo de variação, a outra é nível de produtividade). |
| "Percentil esconde magnitude" | Por isso todo ranking vem acompanhado do **R$ absoluto**. Percentil ordena; R$ dimensiona. |
| "Pesos são arbitrários" | São julgamento explícito, documentado e testado. A alternativa — esconder o peso — é pior. |
| "Potencial é otimista" | É teto, não previsão, e está rotulado assim em todas as mídias. O cenário piso (p50) é a leitura conservadora. |
| "Falta contexto externo" | Verdade. População, renda e concorrência seriam a quarta lente. Está na lista de próximos passos. |

---

## 7. Onde isso aparece no código

| Conceito | Arquivo |
|---|---|
| Benchmarks e folga | `potential.productivity_benchmarks`, `_headroom_table` |
| Risco | `potential._risk_table` |
| Normalização e GPI | `potential._add_scores` |
| Quadrantes e triangulação | `potential._quadrant`, `_triangulation` |
| Sensibilidade | `potential._sensitivity` |
| Encolhimento | `stats.shrink_toward` |
| Percentil | `stats.percentile_rank` |
