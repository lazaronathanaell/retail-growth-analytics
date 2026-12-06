# Arquitetura

## Princípio central

> **Calcular uma vez, apresentar de várias formas.**

O pipeline produz um objeto `Analysis` imutável do ponto de vista do consumidor.
Excel, Markdown, HTML e PPTX leem dele. Nenhuma camada de apresentação recalcula
métrica — logo, é impossível o slide contrariar o relatório.

```
                    ┌──────────────┐
   XLSX / CSV  ────▶│  schema/io   │  aliases PT → canônico
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │   metrics    │  YoY, conversão, ticket, venda/m²,
                    └──────┬───────┘  decomposição em log
                           ▼
              ┌────────────┴────────────┐
              ▼                         ▼
       ┌──────────────┐          ┌──────────────┐
       │  aggregate   │          │ segmentation │  driver, flags, prioridade
       └──────┬───────┘          └──────┬───────┘
              └────────────┬────────────┘
                           ▼
                    ┌──────────────┐
                    │   quality    │  10 verificações
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │  potential   │  triangulação + GPI + sensibilidade
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │   Analysis   │  (dataclass)
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │  reporting   │  payload único
                    └──┬───┬───┬───┘
                       │   │   │
             ┌─────────┘   │   └──────────┐
             ▼             ▼              ▼
          Excel         Markdown       HTML + PPTX
```

## Camadas e regras de dependência

| Camada | Módulos | Pode importar |
|---|---|---|
| Domínio | `schema`, `config`, `labels` | nada do projeto |
| Medição | `metrics`, `aggregate`, `stats` | domínio |
| Decisão | `segmentation`, `potential`, `quality` | domínio + medição |
| Orquestração | `pipeline`, `build`, `deidentify` | todas acima |
| Apresentação | `reporting/*`, `templates/` | orquestração |
| Entrada | `cli`, `__main__` | tudo |

A seta nunca volta: `metrics` não conhece `reporting`; `potential` não conhece HTML.
Testar uma camada não exige montar as outras.

## Tipos principais

| Tipo | Onde | Papel |
|---|---|---|
| `AnalysisConfig` | `config.py` | Configuração imutável, com `fingerprint()` |
| `LoadedDataset` | `io.py` | Base + proveniência (arquivo, aba, mapa de colunas) |
| `QualityReport` | `quality.py` | Lista de `Check` + status agregado |
| `PotentialResult` | `potential.py` | Tabelas por UF/região, sensibilidade, benchmarks, testes |
| `Analysis` | `pipeline.py` | Fronteira entre calcular e apresentar |
| `BuildArtifacts` | `build.py` | Caminhos gerados |

## Por que dataclasses imutáveis na configuração

`AnalysisConfig` é `frozen=True`: nenhuma etapa pode mexer nos parâmetros no meio da
execução. O `fingerprint()` (SHA-256 curto) entra no relatório, então qualquer
número publicado é rastreável à configuração que o gerou.

## Tratamento de erro

| Situação | Exceção | Comportamento do CLI |
|---|---|---|
| Coluna obrigatória ausente | `SchemaError` | mensagem listando **todas** as ausentes, exit 2 |
| Arquivo/formato inválido | `DataSourceError` | mensagem com caminho e formatos aceitos, exit 2 |
| TOML inconsistente | `ConfigError` | mensagem com a chave e o valor esperado, exit 2 |
| Base com erro de qualidade | – | `qa` retorna exit 1; `analyze` avisa e continua |

Nunca há `except Exception: pass`. E o `qa` é o único comando que usa exit code
como sinal de negócio.

## Apresentação

### Payload único

`reporting/dataset.py:build_report_data` serializa tudo num dicionário JSON-safe
(NaN → `null`). O HTML o consome via `window.__RETAIL_GROWTH__`; o PPTX, via
`write_deck(build_report_data(...))`.

### Narrativa separada do número

`reporting/insights.py` gera as frases executivas em pt-BR a partir do `Analysis`.
Assim o README, o Markdown e os cartões do HTML contam a mesma história — e a
história muda automaticamente quando a base muda.

### Componentes interativos

| Componente | Arquivo | Papel |
|---|---|---|
| Carrossel de insights | `assets/insights.js` | Renderiza o mini-gráfico de cada `Insight.visual` (stat, bars, share, range, rank, tags, checks), controla as lâminas e o autoplay: 12 s de ciclo, 45 s de espera após interação, pausa com a aba em segundo plano e desligado sob `prefers-reduced-motion` |
| Painel do mapa | `assets/map-panel.js` | Abas de região, consolidado e tabela UF/valor ordenada por cor; liga hover → destaque no mapa |
| Mapa | `assets/maps.js` | Expõe um controlador (`setRegion`, `focus`, `color`) em vez de só desenhar — o painel conversa com o mapa por essa interface |

O `Insight` é o único ponto onde texto e visual são definidos: o Python decide a
frase e a especificação do gráfico; o JS só desenha. Markdown ignora o visual e usa
`insight.text`, então as duas mídias nunca divergem.

### Formatação centralizada

`reporting/format.py` é a única fonte de `R$ 1.234`, `+12,3%`, `R$ 8,7 bi` e do
tratamento de zero negativo. Consistência de formatação em três mídias é um
problema de arquitetura, não de CSS.

### Identidade visual

O relatório usa uma linguagem de **documento impresso**, não de dashboard:

| Token | Valor | Uso |
|---|---|---|
| `--paper` / `--surface` | `#f5f0e7` / `#fffdf8` | fundo e cartões (contraste sutil, sem brilho) |
| `--ink` / `--muted` | `#211c16` / `#6b6154` | texto e texto secundário |
| `--accent` | `#8a5a2b` (bronze) | **cromado**: links, foco, chamadas |
| `--positive` / `--negative` | `#1e6b63` / `#ad4630` | **dados**: escala divergente terracota↔petróleo |

Separar "cromado" de "dado" evita o clichê de usar o azul de interface como cor de
métrica. A escala divergente terracota↔areia↔petróleo é mais segura para daltonismo
que vermelho↔verde, e a mesma paleta é replicada em CSS, d3 (`charts.js`,
`maps.js`), Excel (formatação condicional) e PPTX (`Theme`).

### Templates

Jinja2 com `base.html.j2` + 4 páginas e um partial de carrossel. Os assets (d3, geojson,
CSS, JS) são copiados do pacote para `build/report/assets/`. O site **não usa CDN**: abre
offline, o que importa quando alguém clica no link do portfólio sem rede.

O geojson dos estados passa por `scripts/optimize_geodata.py` antes de entrar no pacote:
precisão de 4 casas, Douglas-Peucker e normalização de orientação dos anéis (exterior
horário, como o d3-geo espera). Resultado: **5,88 MB → 1,20 MB**, sem diferença visual.
Sem a normalização, o d3 interpreta estados como complemento do globo e a projeção quebra.

## Testes

| Arquivo | Foco |
|---|---|
| `test_schema.py` | Normalização de cabeçalho, aliases, erro de coluna |
| `test_io.py` | Leitura CSV/Excel, sanitização de JSON |
| `test_metrics.py` | Divisão segura, YoY, **identidade** da decomposição |
| `test_aggregate.py` | Somar antes de dividir (vs média de razões) |
| `test_segmentation.py` | Driver, limiares inclusivos, prioridade |
| `test_stats.py` | Percentil, bootstrap determinístico, encolhimento, entropia |
| `test_potential.py` | GPI coerente, ranks permutação, quadrantes, reprodutibilidade |
| `test_quality.py` | Cada verificação acusa o problema certo |
| `test_deidentify.py` | Preservação de YoY, utilidade, determinismo |
| `test_pipeline.py` | Integração: 4 mídias geradas e coerentes |

Estratégia: testar **invariantes** (a decomposição fecha; o GPI recomputa igual; o
rank é uma permutação) em vez de números mágicos. Fixture sintética de 9 lojas com
contas verificáveis à mão.

## Extensões previstas

1. **Nova fonte** → adicionar alias em `schema.ALIASES`.
2. **Nova métrica** → `metrics.py` + coluna no `STORE_COLUMNS` do payload.
3. **Nova lente de potencial** → novo score em `potential._add_scores` e peso no TOML.
4. **Nova mídia** → consumir `build_report_data`; nenhuma mudança no núcleo.
5. **Contexto externo** (população, renda) → novo módulo `market.py` alimentando
   uma quarta lente, com merge por UF em `potential.build_potential`.

## Trade-offs assumidos

| Escolha | Custo | Ganho |
|---|---|---|
| Sem banco de dados | Recalcular sempre | Zero infra; reprodutível em CI |
| Excel via openpyxl | Sem fórmulas nativas | Arquivo pequeno e determinístico |
| HTML estático + JSON | Sem backend | Abre offline, versionável, hospedável em Pages |
| `scipy` com import tardio | Uma dependência a mais | O import do pacote não paga o custo; o teste de Kruskal-Wallis só carrega quando roda |
| Grego/estatística no núcleo | Mais código | Decisões defensáveis em comitê |
