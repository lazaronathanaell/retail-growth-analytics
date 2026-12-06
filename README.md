# Retail Growth Analytics

**Diagnóstico de performance e triangulação de potencial de crescimento para uma rede varejista nacional.**

[![CI](https://github.com/lazaronathanaell/retail-growth-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/lazaronathanaell/retail-growth-analytics/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Code style](https://img.shields.io/badge/code%20style-ruff-000000)

> Case analítico completo: 330 lojas, 27 UFs, R$ 8,7 bi de vendas.
> Responde **onde estão as oportunidades**, **quem é improdutivo** e **onde investir primeiro** —
> e prova que a resposta aguenta questionamento (bootstrap, encolhimento bayesiano e
> análise de sensibilidade de pesos).

![Prévia do relatório — foco na região Nordeste com consolidado e ranking por UF](docs/img/relatorio-visao-geral.png)

---

## Em 30 segundos

A rede está **estável no agregado e heterogênea na ponta**: vende R$ 8,7 bi com variação de 0,0%,
mas metade das lojas cai. O resultado não é "crescer ou cortar custo" — é **realocar**.

| Achado | Número |
|---|---|
| Variação de vendas YoY | **0,0%** (−R$ 0,5 mi) |
| Fluxo × conversão × ticket | **−1,7%** × **+1,3%** × **+0,4%** — conversão segurou o resultado |
| Lojas em queda | **148** (44,8%), respondendo por 43,7% da venda |
| Produtividade (mediana / p75) | **R$ 12.174/m²** vs **R$ 18.748/m²** (+54%) |
| Lojas abaixo da mediana de venda/m² | **164** (49,7%) |
| Potencial de convergência | **R$ 1,5 bi a R$ 4,3 bi** (17% a 49% da venda) — teto teórico |
| UFs em prioridade alta | **10** (SE, TO, PB, MG, MA, PA, RS, ES, AM, BA) |
| Robustez do ranking | **1 de 10** UFs ficam no top 10 em ≥90% das reamostragens; o top 10 se mantém **47%** |

O achado que mais rende conversa: **as diferenças regionais não são estatisticamente
significativas** (Kruskal-Wallis p = 0,414 para YoY e p = 0,112 para produtividade).
Ou seja: a decisão precisa descer para UF e loja — e é exatamente o que o pipeline faz.

**➡️ Demonstração visual:** rode o pipeline e abra `build/report/index.html` (4 páginas,
mapas por UF, matriz de priorização e gráfico de estabilidade — funciona offline).

---

## O problema

Uma rede nacional de moda entrega 330 lojas em 27 UFs. O ano fechou **praticamente flat**,
mas com dispersão enorme entre lojas: algumas cresceram 30%, outras caíram 30%.

A pergunta de negócio tem três camadas:

1. **Onde** estão as oportunidades e os riscos? (variação YoY por loja, UF e região)
2. **A rede está produtiva?** (venda por m², comparada contra benchmark, não contra a média)
3. **O que fazer primeiro?** (priorização por impacto em R$ e alavanca de ação)
4. **Onde crescer?** (triangulação de momento, folga de produtividade e risco por praça)

O difícil não é calcular YoY. É **não se enganar** no caminho: somar antes de dividir, usar
mediana em distribuição assimétrica, não deixar UF de 1 loja dominar o ranking, e testar se
o resultado sobrevive a pesos diferentes.

---

## Resposta curta

| Pergunta | Resposta | Como foi obtida |
|---|---|---|
| Onde estão as oportunidades? | Top 10 lojas somam **+R$ 83,7 mi**; top 10 quedas, **−R$ 100,0 mi** | Ranking por Δ absoluto (não por %) |
| A rede é produtiva? | Mediana R$ 12.174/m²; p75 R$ 18.748/m². Metade das lojas está abaixo da mediana | Benchmark por mediana da UF e da rede |
| O que fazer primeiro? | As 5 lojas do topo concentram **R$ 69,7 mi** de perda | Score = gap R$ × (1 + 0,10 × ln(1+fluxo)) |
| Onde crescer? | **SE, TO, PB, MG, MA** lideram o GPI | Triangulação de 3 lentes + sensibilidade |

---

## Metodologia em uma página

### 1. Decomposição exata (não aproximada)

Como `vendas = fluxo × conversão × ticket médio`, então em log:

```
ln(vendas_Act / vendas_LY) = ln(fluxo) + ln(conversão) + ln(ticket médio)
```

As três contribuições **somam exatamente** a variação de vendas (resíduo < 1e-15 no dataset).
O *driver* da queda é a maior contribuição negativa — não a maior variação percentual, que
distorce lojas com bases diferentes.

### 2. Benchmark por mediana, não por média — e por porte

A distribuição de venda/m² é assimétrica à direita. A média é puxada por poucas lojas
excepcionais e faria metade da rede parecer "abaixo do esperado" por construção.
Usar **mediana** da UF (e p75 como alvo) mantém o benchmark interpretável.

Mas a UF mistura formatos: comparar uma loja de 900 m² com uma de 3.000 m² pune pelo
tamanho. Cada loja também é comparada ao **grupo comparável** (região × faixa de área,
com fallback para a faixa nacional). O efeito é grande: a mediana da faixa até 1.200 m²
é **+56%** acima da rede e a acima de 2.500 m² é **−36%**. Com esse benchmark,
**92 de 330 lojas (28%)** mudam de classe.

### 3. Estatística onde ela muda a decisão

- **Bootstrap (1.000 reamostragens de lojas)** para intervalo de confiança do YoY agregado.
- **Encolhimento bayesiano** `n/(n+k)`: UF com 1 loja não pode dominar o ranking.
- **Kruskal-Wallis** para testar se as diferenças regionais existem além do ruído.
- **Z-score robusto (mediana/MAD)** para outliers, sem removê-los da análise.

### 4. Triangulação do potencial (3 lentes independentes)

| Lente | O que mede | Métrica |
|---|---|---|
| **Momento** | A demanda está subindo ou caindo? | YoY agregado, encolhido por tamanho de amostra |
| **Folga** | Quanto de venda existe "no papel"? | Gap em R$ até a mediana (piso) e o p75 (alvo) |
| **Risco** | A praça é instável ou concentrada? | IQR do YoY, HHI de vendas, peso das lojas em queda |

Cada lente vira um **percentil (0–100)** e o `Growth Potential Index` combina as três
(pesos 0,40 / 0,40 / 0,20, configuráveis). A matriz **momento × folga** gera quatro ações:

| | Folga alta | Folga baixa |
|---|---|---|
| **Momento alto** | **Acelerar** (7 UFs) | **Sustentar** (7 UFs) |
| **Momento baixo** | **Recuperar** (7 UFs) | **Reestruturar** (6 UFs) |

> Quadrantes são **relativos ao conjunto de UFs** — uma praça grande pode aparecer em
> "Reestruturar" mesmo concentrando o maior potencial absoluto em R$. O relatório mostra
> as duas leituras (score relativo e R$ absoluto).

### 5. O índice é uma escolha — então ele é testado

Todo índice ponderado carrega julgamento. Em vez de esconder isso, o pipeline roda:

- 4 esquemas alternativos de pesos (iguais, foco momento, foco folga, **entropia**);
- **2.000 sorteios Dirichlet** sobre os pesos;
- **400 reamostragens de lojas** (bootstrap) combinadas com os pesos, para medir a
  incerteza que vem dos dados — não só da opinião.

Resultado honesto: só **1 das 10 primeiras** UFs fica no top 10 em ≥90% das
reamostragens, e a **sobreposição média do top 10 é 47%**. A leitura correta é
"o grupo é sinal, a ordem exata é ruído" — e o relatório diz isso explicitamente.

Complemento: cada UF é testada contra a rede com correção de **FDR**
(Benjamini-Hochberg). Nenhuma das 17 UFs com amostra suficiente se separa da rede
(menor p ajustado 0,204) — o ranking é priorização, não inferência.

![Matriz momento × folga de produtividade e estabilidade do ranking](docs/img/relatorio-potencial.png)

---

## Como rodar

### Instalação

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Ou, com `make`:

```bash
make install
```

### Pipeline completo

```bash
# 1) (opcional) regenera o dataset anonimizado a partir do extrato bruto em data/raw/
retail-growth anonymize --input data/raw/retail_case_raw.xlsx

# 2) roda a análise e gera todas as mídias
retail-growth analyze
```

Saídas em `build/`:

```
build/
├── retail_growth_analysis.xlsx    # 12 abas formatadas (negócio + auditoria)
├── retail_growth_slides.pptx      # 4 slides com tabelas/gráficos editáveis
├── relatorio.md                   # relatório executivo versionável
└── report/                        # site estático de 4 páginas (abre offline)
    ├── index.html                 # Q1 — oportunidades e riscos
    ├── produtividade.html         # Q2 — venda/m²
    ├── acoes.html                 # Q3 — priorização
    └── potencial.html             # Q4 — triangulação e sensibilidade
```

### O relatório HTML

Quatro páginas estáticas que também funcionam como aplicação leve:

- **Legenda viva** — a escala de cor virou uma tabela de 27 linhas (UF + valor)
  ordenada pelo próprio valor: a coluna de cores *é* a legenda.
- **Foco por região** — abas (ou clique numa UF) destacam a região no mapa e trocam
  o painel para o consolidado da região + seus estados. O estado vira link:
  `index.html#Nordeste` abre direto no foco.
- **Leitura rápida em carrossel** — cada ponto é uma lâmina com um mini-gráfico
  (barras, rosca, faixa de convergência, ranking) ao lado do texto. Avança sozinho
  a cada **12 s**; qualquer clique segura a lâmina por **45 s** antes de retomar.
  A barra fina mostra o tempo restante; `prefers-reduced-motion` desliga o autoplay.
- **Lupa do Nordeste** — as UFs pequenas ganham um painel ampliado para não
  depender de linhas-guia atravessando o mapa.

### Outros comandos

```bash
retail-growth qa                # só o relatório de qualidade de dados
retail-growth qa --input arquivo.xlsx --sheet Planilha1
retail-growth version
python -m pytest                # 126 testes
ruff check src tests && ruff format --check src tests
```

---

## Estrutura do projeto

```
.
├── config/analysis.toml            # todo parâmetro de negócio (nada hardcoded)
├── data/
│   ├── retail_stores.csv           # dataset publicado (anonimizado)
│   ├── deidentify_report.json      # evidência de utilidade da anonimização
│   └── raw/                        # extrato original (gitignored)
├── docs/                           # metodologia, dados, arquitetura, ADRs
├── notebooks/                      # EDA reproduzível
├── src/retail_growth/
│   ├── schema.py                   # contrato de dados + aliases PT
│   ├── io.py                       # leitura, validação, serialização
│   ├── metrics.py                  # métricas por loja + decomposição
│   ├── aggregate.py                # somar antes de dividir
│   ├── segmentation.py             # driver, benchmark, prioridade
│   ├── stats.py                    # bootstrap, encolhimento, entropia
│   ├── potential.py                # triangulação + GPI + sensibilidade
│   ├── quality.py                  # 10 verificações de data readiness
│   ├── deidentify.py               # anonimização com evidência de utilidade
│   ├── pipeline.py                 # orquestração (Analysis)
│   ├── build.py                    # Excel + MD + site + PPTX
│   ├── cli.py                      # retail-growth
│   ├── reporting/                  # Excel, Markdown, HTML, PPTX, insights
│   └── templates/                  # Jinja2 + assets (d3, mapas)
├── tests/                          # 126 testes (unitários + integração)
├── Makefile
└── pyproject.toml
```

**Fluxo de dados:** `XLSX/CSV → schema → métricas → segmentação → triangulação → payload único → 4 mídias`.

O site e o PPTX consomem **o mesmo JSON** (`build_report_data`). É impossível o slide
contrariar o relatório.

---

## Decisões de engenharia

| Decisão | Por quê |
|---|---|
| **Camada de schema com aliases** | O extrato vem com `Sale $ Act`, `SV_CEA`. O código fala `net_sales_current`, `area_m2`. A tradução acontece na borda — trocar a fonte é adicionar um alias. |
| **Configuração em TOML** | Limiar de ±20%, pesos do GPI e seed da simulação saem do código. O relatório grava o `fingerprint` da configuração. |
| **Nenhuma linha descartada** | Área inválida vira `NaN` na métrica, não `dropna()`. O `QualityReport` mostra 10 verificações com severidade. |
| **Somar antes de dividir** | Conversão de um recorte é `Σtickets / Σfluxo`, nunca média de conversões de lojas de tamanhos diferentes. |
| **Payload único** | HTML e PPTX nunca divergem; o Excel é gerado do mesmo objeto `Analysis`. |
| **Testes de invariantes** | Em vez de comparar números mágicos, testamos a **identidade** da decomposição, monotonicidade do score e reprodutibilidade com a mesma seed. |
| **CLI com 3 comandos** | `anonymize`, `qa`, `analyze` — o ciclo inteiro é reproduzível por script. |
| **Identidade editorial, não "dashboard"** | Papel quente, tinta e serifa nos títulos; cromado em bronze e dados em terracota↔petróleo (escala divergente segura para daltonismo). Sem CDN: o site abre offline e imprime como relatório. |

## Decisões de ciência de dados

| Decisão | Por quê |
|---|---|
| Decomposição em **log** | Aditiva e exata: contribuições somam 100% da variação, sem resíduo de aproximação. |
| **Mediana** como benchmark | Distribuição assimétrica; média de venda/m² é inflada por outliers. |
| **Grupo comparável por porte** | Região × faixa de área (fallback nacional/regional). A UF mistura lojas de 900 m² e 3.000 m²; 28% das lojas mudam de classe com o benchmark correto. |
| **Bootstrap de lojas** | A unidade de incerteza é a loja, não a métrica. Determinístico por seed. |
| **Encolhimento** `n/(n+k)` | Evita que UF com 1–2 lojas lidere ranking por acaso. |
| **Percentil (não z-score)** para o índice | Robusto a escala e a distribuições assimétricas. |
| **Sensibilidade obrigatória** | Um ranking que muda com o peso não deve guiar investimento — e o relatório diz isso explicitamente. |
| **FDR nos testes por UF** | 27 comparações sem correção geram falso positivo; Benjamini-Hochberg controla a proporção de descobertas falsas. |
| **Dados anonimizados com prova** | Spearman 0,999; YoY preservado a 1e-9; top-20 com 95% de sobreposição. |

---

## Qualidade e limitações

**O que está coberto:** 10 verificações de qualidade, 126 testes automatizados, lint e formatação
no CI, determinismo por seed, pipeline idempotente.

**Limitações explícitas:**

- As três lentes são **internas** (base transacional). Não há população, renda, concorrência
  ou canibalização — a quarta lente natural seria contexto de mercado.
- O potencial de convergência é **teto teórico**, não previsão: assume que a loja abaixo do
  p75 pode chegar lá sem mudar formato, mix ou praça.
- Sazonalidade não é modelada: a base é um recorte Act vs LY, não uma série temporal.
- O `Kruskal-Wallis` compara regiões agregadas; a decisão fina é por UF.

---

## Próximos passos

O que já entrou e o que está na fila (com justificativa e referência) está em
[`docs/roadmap.md`](docs/roadmap.md). Resumo:

- **Feito nesta rodada:** benchmark por porte (28% das lojas mudam de classe), geojson
  **5x menor** (5,88 MB → 1,20 MB) com normalização de orientação dos anéis, **FDR por
  UF** e **incerteza do rank por reamostragem**.
- **Alta prioridade:** fronteira de eficiência em vez de p75 (quantil/SFA).
- **Média:** geografia real (canibalização e área de influência), like-for-like e
  sazonalidade, abertura do ticket em UPT × preço.

---

## Publicando no GitHub (checklist)

- [x] Badges e `[project.urls]` apontando para `lazaronathanaell`.
- [x] Repositório publicado em
      <https://github.com/lazaronathanaell/retail-growth-analytics>.
- [x] `data/raw/` no `.gitignore` (o extrato original **não** é versionado).
- [x] `make test && make lint` executados antes do primeiro push.
- [ ] Ativar **Settings → Pages → Source: GitHub Actions** para o workflow `pages.yml`
      publicar a demo em <https://lazaronathanaell.github.io/retail-growth-analytics/>.

---

## Licença

MIT — ver [LICENSE](LICENSE). O dataset em `data/` é uma versão **anonimizada e perturbada**
para fins de demonstração; não corresponde a números reais de nenhum varejista.
