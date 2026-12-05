/* Painel lateral do mapa: abas de região, consolidado e ranking UF/valor. */

const REGION_ORDER = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"];

function _panelStat(label, value) {
  return `<div class="map-stat"><span class="map-stat__label">${escapeHtml(label)}</span><span class="map-stat__value">${escapeHtml(value)}</span></div>`;
}

function initMapPanel({
  rootId,
  controller,
  states,
  regions,
  totals,
  valueKey,
  formatValue,
  hint = "",
}) {
  const root = document.getElementById(rootId);
  if (!root || !controller) return null;

  const tabsHost = root.querySelector(".map-tabs");
  const summaryHost = root.querySelector(".map-summary");
  const listHost = root.querySelector(".map-list");
  const hintHost = root.querySelector(".map-panel__hint");
  if (hintHost && hint) hintHost.textContent = hint;

  const knownRegions = new Set((regions || []).map((row) => row.region));
  const regionNames = [
    ...REGION_ORDER.filter((name) => knownRegions.has(name)),
    ...[...knownRegions].filter((name) => !REGION_ORDER.includes(name)).sort(),
  ];

  let active = "";

  const buildTabs = () => {
    if (!tabsHost) return;
    tabsHost.innerHTML = "";
    [["", "Brasil"], ...regionNames.map((name) => [name, name])].forEach(([key, label]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "tab";
      button.textContent = label;
      button.dataset.region = key;
      button.setAttribute("aria-pressed", key === active ? "true" : "false");
      button.addEventListener("click", () => select(key));
      tabsHost.appendChild(button);
    });
  };

  const renderSummary = () => {
    const regionRow = active ? (regions || []).find((row) => row.region === active) : null;
    const source = regionRow || totals || {};
    summaryHost.innerHTML = [
      _panelStat("Lojas", formatInt(source.stores)),
      _panelStat("Vendas", formatCompactBRL(source.net_sales_current)),
      _panelStat("YoY", formatSignedPct(source.net_sales_yoy)),
      _panelStat("Venda/m²", formatCurrencyBRL(source.sales_per_m2_current)),
    ].join("");
  };

  const renderList = () => {
    const rows = (active ? states.filter((row) => row.region === active) : states)
      .slice()
      .sort((a, b) => (b[valueKey] ?? -Infinity) - (a[valueKey] ?? -Infinity));

    listHost.innerHTML = rows
      .map((row, index) => {
        const color = controller.color(row[valueKey]) || "#e0d5c1";
        return `
          <button type="button" class="map-row" data-uf="${escapeHtml(row.state)}" title="Destacar ${escapeHtml(row.state)} no mapa">
            <span class="map-row__rank">${String(index + 1).padStart(2, "0")}</span>
            <span class="map-row__chip" style="background:${color}"></span>
            <span class="map-row__uf">${escapeHtml(row.state)}</span>
            <span class="map-row__value">${escapeHtml(formatValue(row[valueKey]))}</span>
          </button>`;
      })
      .join("");

    listHost.querySelectorAll(".map-row").forEach((element) => {
      const uf = element.dataset.uf;
      element.addEventListener("mouseenter", () => controller.focus(uf));
      element.addEventListener("focus", () => controller.focus(uf));
      element.addEventListener("mouseleave", () => controller.focus(null));
      element.addEventListener("blur", () => controller.focus(null));
      element.addEventListener("click", () => {
        const row = states.find((item) => item.state === uf);
        if (row) select(row.region);
      });
    });
  };

  function select(region) {
    active = region || "";
    controller.setRegion(active || null);
    buildTabs();
    renderSummary();
    renderList();
    try {
      const base = `${location.pathname}${location.search}`;
      history.replaceState(null, "", active ? `${base}#${encodeURIComponent(active)}` : base);
    } catch (error) {
      /* file:// em alguns navegadores bloqueia replaceState — o filtro continua funcionando */
    }
  }

  buildTabs();
  renderSummary();
  renderList();

  // Link compartilhável: /index.html#Nordeste abre a página já focada na região.
  const initial = decodeURIComponent((location.hash || "").replace(/^#/, ""));
  if (initial && regionNames.includes(initial)) {
    select(initial);
  }

  return { select, getActive: () => active };
}
