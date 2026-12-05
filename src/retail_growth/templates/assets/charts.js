/* Gráficos do relatório (d3 v7). */

const QUADRANT_COLORS = {
  accelerate: "#1e6b63",
  recover: "#b8862f",
  sustain: "#4f6373",
  restructure: "#ad4630",
};

/** Tints pálidos com a mesma luminosidade — evita "amarelo/pink" do alpha. */
const QUADRANT_TINTS = {
  accelerate: "#e9efed",
  recover: "#f4eddd",
  sustain: "#eaedef",
  restructure: "#f5e8e3",
};

const QUADRANT_LABELS = {
  accelerate: "Acelerar",
  recover: "Recuperar",
  sustain: "Sustentar",
  restructure: "Reestruturar",
};

const POSITIVE_COLOR = "#1e6b63";
const NEGATIVE_COLOR = "#ad4630";
const AXIS_COLOR = "#6b6154";
const GRID_COLOR = "#e6dccb";
const DOMAIN_COLOR = "#c9b99f";

function _chartSize(svg, fallbackWidth, fallbackHeight) {
  const node = svg.node();
  return {
    width: node?.clientWidth || fallbackWidth,
    height: node?.clientHeight || fallbackHeight,
  };
}

function _styleAxis(group) {
  group.selectAll("text").attr("fill", AXIS_COLOR).style("font-size", "11px");
  group.selectAll(".tick line").attr("stroke", GRID_COLOR);
  group.selectAll(".domain").attr("stroke", DOMAIN_COLOR);
}

function renderHorizontalBarChart({ svgId, rows, valueKey, labelKey, formatValue }) {
  const svg = d3.select(`#${svgId}`);
  svg.selectAll("*").remove();

  const { width, height } = _chartSize(svg, 800, 300);
  svg.attr("viewBox", `0 0 ${width} ${height}`);

  const margin = { top: 12, right: 20, bottom: 28, left: 190 };
  const w = width - margin.left - margin.right;
  const h = height - margin.top - margin.bottom;

  const data = (rows || []).filter(
    (row) => Number.isFinite(row?.[valueKey]) && row?.[labelKey] != null,
  );
  if (!data.length) return;

  const y = d3
    .scaleBand()
    .domain(data.map((d) => String(d[labelKey])))
    .range([0, h])
    .padding(0.22);
  const x = d3
    .scaleLinear()
    .domain([d3.min(data, (d) => d[valueKey]) ?? 0, 0])
    .nice()
    .range([0, w]);

  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  _styleAxis(g.append("g").call(d3.axisLeft(y).tickSize(0)));
  _styleAxis(
    g
      .append("g")
      .attr("transform", `translate(0,${h})`)
      .call(
        d3
          .axisBottom(x)
          .ticks(4)
          .tickFormat((d) => (formatValue ? formatValue(d) : String(d))),
      ),
  );

  g.selectAll("rect")
    .data(data)
    .join("rect")
    .attr("x", (d) => x(Math.min(0, d[valueKey])))
    .attr("y", (d) => y(String(d[labelKey])))
    .attr("width", (d) => Math.abs(x(d[valueKey]) - x(0)))
    .attr("height", y.bandwidth())
    .attr("rx", 5)
    .attr("fill", (d) => (d[valueKey] >= 0 ? POSITIVE_COLOR : NEGATIVE_COLOR));
}

function renderBubbleScatter({
  svgId,
  rows,
  xKey,
  yKey,
  sizeKey,
  colorKey,
  xLabel,
  yLabel,
  tooltipHtml,
}) {
  const svg = d3.select(`#${svgId}`);
  svg.selectAll("*").remove();

  const tooltip = ensureTooltip();
  const { width, height } = _chartSize(svg, 900, 380);
  svg.attr("viewBox", `0 0 ${width} ${height}`);

  const margin = { top: 16, right: 22, bottom: 46, left: 62 };
  const w = width - margin.left - margin.right;
  const h = height - margin.top - margin.bottom;

  const data = (rows || []).filter(
    (row) => Number.isFinite(row?.[xKey]) && Number.isFinite(row?.[yKey]),
  );
  if (!data.length) return;

  const xExtent = d3.extent(data, (d) => Math.max(1, d[xKey]));
  const x = d3.scaleLog().domain(xExtent).range([0, w]);
  const y = d3.scaleLinear().domain(d3.extent(data, (d) => d[yKey])).range([h, 0]).nice();
  const xTicks = [1e5, 2e5, 5e5, 1e6, 2e6, 5e6, 1e7, 2e7].filter(
    (tick) => tick >= xExtent[0] * 0.9 && tick <= xExtent[1] * 1.1,
  );

  const sizes = data.map((d) => d?.[sizeKey]).filter(Number.isFinite);
  const maxSize = sizes.length ? d3.max(sizes) : 1;
  const radius = d3.scaleSqrt().domain([0, maxSize || 1]).range([3, 26]);

  const groups = [...new Set(data.map((d) => String(d?.[colorKey] ?? "")))].filter(Boolean);
  const palette = ["#1e6b63", "#b8862f", "#7d5470", "#ad4630", "#4f6373", "#6b7a3a"];
  const color = d3.scaleOrdinal().domain(groups).range(palette);

  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  _styleAxis(
    g
      .append("g")
      .attr("transform", `translate(0,${h})`)
      .call(
        d3
          .axisBottom(x)
          .tickValues(xTicks)
          .tickFormat((d) =>
            d >= 1_000_000
              ? `${formatNumber(d / 1_000_000, { digits: 1 })}M`
              : `${formatNumber(d / 1_000, { digits: 0 })} mil`,
          ),
      ),
  );
  _styleAxis(g.append("g").call(d3.axisLeft(y).ticks(6).tickFormat((d) => formatCompactBRL(d))));

  if (xLabel) {
    g.append("text")
      .attr("x", w / 2)
      .attr("y", h + 38)
      .attr("text-anchor", "middle")
      .attr("fill", AXIS_COLOR)
      .attr("font-size", 12)
      .text(xLabel);
  }
  if (yLabel) {
    g.append("text")
      .attr("x", -h / 2)
      .attr("y", -46)
      .attr("transform", "rotate(-90)")
      .attr("text-anchor", "middle")
      .attr("fill", AXIS_COLOR)
      .attr("font-size", 12)
      .text(yLabel);
  }

  g.append("line")
    .attr("x1", 0)
    .attr("x2", w)
    .attr("y1", y(0))
    .attr("y2", y(0))
    .attr("stroke", "rgba(33,28,22,.28)")
    .attr("stroke-dasharray", "5 4");

  g.append("g")
    .selectAll("circle")
    .data(data)
    .join("circle")
    .attr("cx", (d) => x(d[xKey]))
    .attr("cy", (d) => y(d[yKey]))
    .attr("r", (d) => radius(Math.max(0, d?.[sizeKey] ?? 0)))
    .attr("fill", (d) => color(String(d?.[colorKey] ?? "")))
    .attr("fill-opacity", 0.72)
    .attr("stroke", "#f5f0e7")
    .on("mousemove", (event, d) => {
      tooltip.show(
        tooltipHtml ? tooltipHtml(d) : String(d?.["store_id"] ?? ""),
        event.clientX,
        event.clientY,
      );
    })
    .on("mouseleave", () => tooltip.hide());

  const legendHost = svg.node()?.closest(".card")?.querySelector?.(`[data-legend-for="${svgId}"]`);
  if (legendHost) {
    legendHost.innerHTML = `<div class="row">${groups
      .map(
        (name) =>
          `<span class="pill"><span class="dot" style="background:${color(name)}"></span>${escapeHtml(
            name,
          )}</span>`,
      )
      .join("")}</div>`;
  }
}

/**
 * Quadrante momento x folga de produtividade.
 * Ambos os eixos são percentis (0-100), então o limite 50 é a mediana do recorte.
 */
function renderQuadrantScatter({
  svgId,
  rows,
  xKey = "momentum_score",
  yKey = "headroom_score",
  sizeKey = "headroom_brl_high",
  labelKey = "state",
  quadrantKey = "quadrant",
  tooltipHtml,
}) {
  const svg = d3.select(`#${svgId}`);
  svg.selectAll("*").remove();

  const tooltip = ensureTooltip();
  const { width, height } = _chartSize(svg, 900, 420);
  svg.attr("viewBox", `0 0 ${width} ${height}`);

  const margin = { top: 18, right: 24, bottom: 48, left: 58 };
  const w = width - margin.left - margin.right;
  const h = height - margin.top - margin.bottom;

  const data = (rows || []).filter(
    (row) => Number.isFinite(row?.[xKey]) && Number.isFinite(row?.[yKey]),
  );
  if (!data.length) return;

  // Domínio com folga: bolhas no topo/limite não são cortadas pela borda do SVG.
  const x = d3.scaleLinear().domain([-8, 108]).range([0, w]);
  const y = d3.scaleLinear().domain([-8, 108]).range([h, 0]);
  const sizes = data.map((d) => d?.[sizeKey]).filter(Number.isFinite);
  const maxSize = sizes.length ? d3.max(sizes) : 1;
  const radius = d3.scaleSqrt().domain([0, maxSize || 1]).range([5, 24]);

  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  // [x0, y0, x1, y1] de cada quadrante, já nas coordenadas da escala.
  const quadrants = ["accelerate", "recover", "sustain", "restructure"];
  const bounds = {
    accelerate: [x(50), y(100), x(100), y(50)],
    recover: [x(0), y(100), x(50), y(50)],
    sustain: [x(50), y(50), x(100), y(0)],
    restructure: [x(0), y(50), x(50), y(0)],
  };

  g.append("g")
    .selectAll("rect")
    .data(quadrants)
    .join("rect")
    .attr("x", (key) => bounds[key][0])
    .attr("y", (key) => bounds[key][1])
    .attr("width", (key) => bounds[key][2] - bounds[key][0])
    .attr("height", (key) => bounds[key][3] - bounds[key][1])
    .attr("fill", (key) => QUADRANT_TINTS[key])
    .attr("fill-opacity", 1);

  g.append("g")
    .selectAll("text")
    .data(quadrants)
    .join("text")
    .attr("x", (key) => bounds[key][0] + 8)
    .attr("y", (key) => (key === "accelerate" || key === "recover" ? bounds[key][1] + 16 : bounds[key][3] - 8))
    .attr("text-anchor", "start")
    .attr("fill", (key) => QUADRANT_COLORS[key])
    .attr("fill-opacity", 0.75)
    .attr("font-size", 11)
    .attr("font-weight", 700)
    .text((key) => QUADRANT_LABELS[key]);

  g.append("line")
    .attr("x1", x(50))
    .attr("x2", x(50))
    .attr("y1", y(100))
    .attr("y2", y(0))
    .attr("stroke", GRID_COLOR);
  g.append("line")
    .attr("x1", x(0))
    .attr("x2", x(100))
    .attr("y1", y(50))
    .attr("y2", y(50))
    .attr("stroke", GRID_COLOR);

  const tickValues = [0, 20, 40, 60, 80, 100];
  _styleAxis(
    g
      .append("g")
      .attr("transform", `translate(0,${h})`)
      .call(d3.axisBottom(x).tickValues(tickValues)),
  );
  _styleAxis(g.append("g").call(d3.axisLeft(y).tickValues(tickValues)));

  g.append("text")
    .attr("x", w / 2)
    .attr("y", h + 40)
    .attr("text-anchor", "middle")
    .attr("fill", AXIS_COLOR)
    .attr("font-size", 12)
    .text("Momento — percentil do YoY ajustado (0 = pior, 100 = melhor)");
  g.append("text")
    .attr("x", -h / 2)
    .attr("y", -42)
    .attr("transform", "rotate(-90)")
    .attr("text-anchor", "middle")
    .attr("fill", AXIS_COLOR)
    .attr("font-size", 12)
    .text("Folga de produtividade — percentil do gap ao p75");

  const nodes = g.append("g").selectAll("g.node").data(data).join("g").attr("class", "node");

  nodes
    .append("circle")
    .attr("cx", (d) => x(d[xKey]))
    .attr("cy", (d) => y(d[yKey]))
    .attr("r", (d) => radius(Math.max(0, d?.[sizeKey] ?? 0)))
    .attr("fill", (d) => QUADRANT_COLORS[d?.[quadrantKey]] || "#4f6373")
    .attr("fill-opacity", 0.7)
    .attr("stroke", "#f5f0e7")
    .on("mousemove", (event, d) => {
      tooltip.show(
        tooltipHtml ? tooltipHtml(d) : String(d?.[labelKey] ?? ""),
        event.clientX,
        event.clientY,
      );
    })
    .on("mouseleave", () => tooltip.hide());

  nodes
    .append("text")
    .attr("x", (d) => x(d[xKey]))
    .attr("y", (d) => y(d[yKey]) - radius(Math.max(0, d?.[sizeKey] ?? 0)) - 4)
    .attr("text-anchor", "middle")
    .attr("fill", "#3d352b")
    .attr("stroke", "#f5f0e7")
    .attr("stroke-width", 3)
    .attr("paint-order", "stroke")
    .attr("font-size", 9)
    .attr("font-weight", 700)
    .text((d) => d[labelKey]);

  const legendHost = svg.node()?.closest(".card")?.querySelector?.(`[data-legend-for="${svgId}"]`);
  if (legendHost) {
    legendHost.innerHTML = `<div class="row">${Object.keys(QUADRANT_LABELS)
      .map(
        (key) =>
          `<span class="pill"><span class="dot" style="background:${QUADRANT_COLORS[key]}"></span>${
            QUADRANT_LABELS[key]
          }</span>`,
      )
      .join("")}</div>`;
  }
}

/** Faixa de rank (p10-p90) por UF vinda da simulação de pesos. */
function renderRankRange({ svgId, rows, maxRank, highlightKey = "rank_baseline", tooltipHtml }) {
  const svg = d3.select(`#${svgId}`);
  svg.selectAll("*").remove();

  const tooltip = ensureTooltip();
  const { width, height } = _chartSize(svg, 760, 420);
  svg.attr("viewBox", `0 0 ${width} ${height}`);

  const data = (rows || [])
    .filter((row) => Number.isFinite(row?.rank_mc_median))
    .sort((a, b) => (a[highlightKey] ?? 0) - (b[highlightKey] ?? 0));
  if (!data.length) return;

  const margin = { top: 12, right: 54, bottom: 30, left: 42 };
  const w = width - margin.left - margin.right;
  const h = height - margin.top - margin.bottom;
  const limit = maxRank || d3.max(data, (d) => d.rank_mc_p90) || 27;

  const x = d3.scaleLinear().domain([1, limit]).range([0, w]);
  const y = d3
    .scaleBand()
    .domain(data.map((d) => d.state))
    .range([0, h])
    .padding(0.35);

  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  _styleAxis(g.append("g").call(d3.axisLeft(y).tickSize(0)));
  _styleAxis(
    g
      .append("g")
      .attr("transform", `translate(0,${h})`)
      .call(d3.axisBottom(x).ticks(6).tickFormat((d) => `#${d}`)),
  );

  g.append("g")
    .selectAll("line")
    .data(data)
    .join("line")
    .attr("x1", (d) => x(d.rank_mc_p10))
    .attr("x2", (d) => x(d.rank_mc_p90))
    .attr("y1", (d) => y(d.state) + y.bandwidth() / 2)
    .attr("y2", (d) => y(d.state) + y.bandwidth() / 2)
    .attr("stroke", "rgba(33,28,22,.16)")
    .attr("stroke-width", 4)
    .attr("stroke-linecap", "round");

  g.append("g")
    .selectAll("circle")
    .data(data)
    .join("circle")
    .attr("cx", (d) => x(d.rank_mc_median))
    .attr("cy", (d) => y(d.state) + y.bandwidth() / 2)
    .attr("r", 4)
    .attr("fill", (d) => ((d[highlightKey] ?? 99) <= 10 ? "#8a5a2b" : "#b3a692"))
    .on("mousemove", (event, d) => {
      tooltip.show(
        tooltipHtml
          ? tooltipHtml(d)
          : `${d.state}: rank ${formatInt(d.rank_mc_p10)}–${formatInt(d.rank_mc_p90)}`,
        event.clientX,
        event.clientY,
      );
    })
    .on("mouseleave", () => tooltip.hide());

  g.append("g")
    .selectAll("text.range")
    .data(data)
    .join("text")
    .attr("class", "range")
    .attr("x", (d) => x(d.rank_mc_p90) + 6)
    .attr("y", (d) => y(d.state) + y.bandwidth() / 2 + 3)
    .attr("fill", "#6b6154")
    .attr("font-size", 9)
    .text((d) => `${formatInt(d.rank_mc_p10)}-${formatInt(d.rank_mc_p90)}`);
}
