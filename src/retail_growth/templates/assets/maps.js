/* global d3 */

function ensureTooltip() {
  let el = document.getElementById("tooltip");
  if (!el) {
    el = document.createElement("div");
    el.id = "tooltip";
    el.className = "tooltip";
    document.body.appendChild(el);
  }

  const hide = () => {
    el.style.transform = "translate(-9999px, -9999px)";
  };
  const show = (html, x, y) => {
    el.innerHTML = html;
    el.style.transform = `translate(${Math.round(x + 12)}px, ${Math.round(y + 12)}px)`;
  };
  return { el, show, hide };
}

function normalizeUf(value) {
  const raw = String(value ?? "")
    .trim()
    .toUpperCase()
    .replace(/^BR[-._]/, "");
  const m = raw.match(/[A-Z]{2}/);
  return m ? m[0] : "";
}

/**
 * Escala divergente da identidade visual: terracota (pior) -> areia (neutro)
 * -> petróleo (melhor). Mais segura para daltonismo que vermelho/verde.
 */
function editorialDiverging() {
  const negative = d3.interpolateRgb("#ad4630", "#e9dfcd");
  const positive = d3.interpolateRgb("#e9dfcd", "#1e6b63");
  return (t) => (t < 0.5 ? negative(t / 0.5) : positive((t - 0.5) / 0.5));
}

function createDivergingScale(values, { scheme = editorialDiverging() } = {}) {
  const finite = (values || []).filter((v) => typeof v === "number" && Number.isFinite(v));
  const maxAbs = finite.length ? d3.max(finite.map((v) => Math.abs(v))) : 0;
  if (!maxAbs) return { color: () => "#e0d5c1", maxAbs: 0 };
  return {
    maxAbs,
    color: d3.scaleDiverging([-maxAbs, 0, maxAbs], scheme),
  };
}

/**
 * Loupe do Nordeste: mapa ampliado das UFs pequenas, só com as siglas.
 * Os valores vivem no painel lateral (tabela ordenada por cor), então aqui
 * basta identificar o estado — sem linhas-guia atravessando o mapa.
 */
function drawZoomInset({
  svg,
  features,
  insetUfs,
  color,
  valueByUf,
  formatValue,
  width,
  height,
  title,
  tooltip,
}) {
  const wanted = new Set(insetUfs.map(normalizeUf));
  const subset = features.filter((f) => wanted.has(normalizeUf(f?.properties?.SIGLA)));
  if (!subset.length) return null;

  const panelW = 196;
  const panelH = Math.min(Math.max(188, height * 0.46), 252);
  const panelX = width - panelW - 4;
  const panelY = (height - panelH) / 2;

  const g = svg.append("g").attr("class", "zoom-inset");

  g.append("rect")
    .attr("x", panelX)
    .attr("y", panelY)
    .attr("width", panelW)
    .attr("height", panelH)
    .attr("rx", 8)
    .attr("fill", "#fffdf8")
    .attr("stroke", "#c9b99f")
    .attr("stroke-width", 1);

  g.append("text")
    .attr("x", panelX + 12)
    .attr("y", panelY + 18)
    .attr("font-size", 8.5)
    .attr("font-weight", 700)
    .attr("letter-spacing", "0.14em")
    .attr("fill", "#8a5a2b")
    .text(String(title || "Detalhe").toUpperCase());

  const mapTop = panelY + 26;
  const mapHeight = panelH - 36;
  const insetGeo = { type: "FeatureCollection", features: subset };
  const projection = d3.geoMercator().fitExtent(
    [
      [panelX + 10, mapTop],
      [panelX + panelW - 10, mapTop + mapHeight],
    ],
    insetGeo,
  );
  const insetPath = d3.geoPath(projection);

  g.append("g")
    .selectAll("path")
    .data(subset)
    .join("path")
    .attr("d", insetPath)
    .attr("fill", (d) => {
      const uf = normalizeUf(d?.properties?.SIGLA);
      const v = valueByUf?.get?.(uf);
      return typeof v === "number" && Number.isFinite(v) ? color(v) : "#e0d5c1";
    })
    .attr("stroke", "#f5f0e7")
    .attr("stroke-width", 1)
    .on("mousemove", (event, d) => {
      const uf = normalizeUf(d?.properties?.SIGLA);
      const nome = d?.properties?.Estado ?? "";
      const v = valueByUf?.get?.(uf);
      const valueText =
        typeof v === "number" && Number.isFinite(v)
          ? formatValue
            ? formatValue(v)
            : String(v)
          : "-";
      tooltip?.show?.(
        `<div style="font-weight:700">${nome ? `${nome} (${uf})` : uf}</div><div>${valueText}</div>`,
        event.clientX,
        event.clientY,
      );
    })
    .on("mouseleave", () => tooltip?.hide?.());

  g.append("g")
    .selectAll("text")
    .data(subset)
    .join("text")
    .attr("x", (d) => insetPath.centroid(d)[0])
    .attr("y", (d) => insetPath.centroid(d)[1] + 3)
    .attr("text-anchor", "middle")
    .attr("font-size", 9)
    .attr("font-weight", 700)
    .attr("fill", "#211c16")
    .attr("stroke", "#fffdf8")
    .attr("stroke-width", 2.6)
    .attr("paint-order", "stroke")
    .style("pointer-events", "none")
    .text((d) => normalizeUf(d?.properties?.SIGLA));

  return g;
}

function renderUfChoropleth({
  svgId,
  title,
  subtitle,
  valueByUf, // Map<UF, number>
  labelByUf, // Map<UF, string> (optional)
  labelLinesByUf, // Map<UF, string[]> (optional) for on-map labels
  showLabels, // boolean
  showLeaderLines, // boolean
  calloutStackUfs, // string[] (optional): UFs to place outside in a vertical stack
  insideSmallUfs, // string[] (optional): UFs to keep inside but smaller font/padding
  labelOffsets, // { UF: [dx, dy] } (optional): ajuste fino de rótulo preso ao centroide
  zoomInset, // { ufs, title } (optional): painel de zoom + legenda UF/valor
  regionByUf, // Map<UF, região> (optional): habilita destaque por região
  onSelectRegion, // fn(region) (optional): clique numa UF
  formatLegend, // fn(number)->string
  formatValue, // fn(number)->string
  infoByUf, // Map<UF, {lines:string[]}> optional
}) {
  const geo = window.BR_STATES_GEOJSON;
  if (!geo) throw new Error("BR_STATES_GEOJSON não carregado.");

  const svg = d3.select(`#${svgId}`);
  svg.selectAll("*").remove();

  const wrap = svg.node()?.closest(".card") ?? document.body;
  const tooltip = ensureTooltip();

  const width = svg.node()?.clientWidth || 800;
  const height = svg.node()?.clientHeight || 420;
  svg.attr("viewBox", `0 0 ${width} ${height}`);

  const g = svg.append("g").attr("transform", "translate(0,0)");

  const projection = d3.geoMercator();
  const path = d3.geoPath(projection);
  const stackList = (calloutStackUfs || []).map((s) => normalizeUf(s)).filter(Boolean);
  const stackUfs = new Set(stackList);
  const stackOrder = new Map(stackList.map((uf, i) => [uf, i]));
  const insetUfs = (zoomInset?.ufs || []).map((s) => normalizeUf(s)).filter(Boolean);
  const insetSet = new Set(insetUfs);
  const reservedRight = insetSet.size ? 268 : stackUfs.size ? 210 : 0;
  projection.fitSize([width - reservedRight, height], geo);

  const values = [];
  for (const [uf, v] of valueByUf?.entries?.() || []) {
    if (typeof v === "number" && Number.isFinite(v)) values.push(v);
  }
  const { color, maxAbs } = createDivergingScale(values);

  const features = geo.features || [];
  const insetFeatures = features.filter((f) => insetSet.has(normalizeUf(f?.properties?.SIGLA)));

  let labelGroup = null;
  let leaderGroup = null;
  let insetGroup = null;
  let siglaGroup = null;
  let zoomTarget = null;
  let activeRegion = null;

  const statePaths = g
    .selectAll("path.state")
    .data(features)
    .join("path")
    .attr("class", "state")
    .attr("d", path)
    .attr("fill", (d) => {
      const uf = normalizeUf(d?.properties?.SIGLA);
      const v = valueByUf?.get?.(uf);
      if (typeof v !== "number" || !Number.isFinite(v)) return "#e0d5c1";
      return color(v);
    })
    .attr("stroke", "#c6b69c")
    .attr("stroke-width", 0.9)
    .style("cursor", onSelectRegion ? "pointer" : "default")
    .on("click", (_, d) => {
      const uf = normalizeUf(d?.properties?.SIGLA);
      const region = regionByUf?.get?.(uf);
      if (region && onSelectRegion) onSelectRegion(region);
    })
    .on("mousemove", (event, d) => {
      const uf = normalizeUf(d?.properties?.SIGLA);
      const nome = d?.properties?.Estado ?? "";
      const v = valueByUf?.get?.(uf);
      const lbl = labelByUf?.get?.(uf);
      const info = infoByUf?.get?.(uf);

      const lines = [];
      lines.push(`<div style="font-weight:700">${nome ? `${nome} (${uf})` : uf}</div>`);
      if (lbl) lines.push(`<div class="muted">${lbl}</div>`);
      if (typeof v === "number" && Number.isFinite(v)) lines.push(`<div><span class="muted">Valor:</span> ${formatValue ? formatValue(v) : String(v)}</div>`);
      if (info?.lines?.length) lines.push(`<div class="hr"></div><div class="muted">${info.lines.join("<br/>")}</div>`);

      tooltip.show(lines.join(""), event.clientX, event.clientY);
    })
    .on("mouseleave", () => tooltip.hide());

  // Labels (UF + value) inside the map, similar to `mapa_brasil` idea.
  const shouldShowLabels = showLabels !== false;
  if (shouldShowLabels) {
    const shouldShowLeaderLines = showLeaderLines !== false;
    const smallInside = new Set((insideSmallUfs || []).map((s) => normalizeUf(s)).filter(Boolean));
    labelGroup = g.append("g").attr("class", "labels");
    leaderGroup = shouldShowLeaderLines ? g.append("g").attr("class", "leader-lines") : null;

    // Arrow marker
    if (shouldShowLeaderLines) {
      const defs = svg.append("defs");
      defs
        .append("marker")
        .attr("id", `${svgId}__arrow`)
        .attr("viewBox", "0 0 10 10")
        .attr("refX", 9)
        .attr("refY", 5)
        .attr("markerWidth", 6)
        .attr("markerHeight", 6)
        .attr("orient", "auto-start-reverse")
        .append("path")
        .attr("d", "M 0 0 L 10 5 L 0 10 z")
        .attr("fill", "rgba(33,28,22,.35)");
    }

    const labelData = features
      .map((d) => {
        const uf = normalizeUf(d?.properties?.SIGLA);
        const lines = labelLinesByUf?.get?.(uf) || null;
        const [cx, cy] = path.centroid(d);
        const [dx, dy] = labelOffsets?.[uf] ?? [0, 0];
        const small = smallInside.has(uf);
        return {
          d,
          uf,
          lines,
          cx: cx + dx,
          cy: cy + dy,
          pinned: stackUfs.has(uf),
          small,
          locked: small,
        };
      })
      .filter((x) => x.uf && x.lines && x.lines.length && !insetSet.has(x.uf));

    const labelSel = labelGroup.selectAll("g.label").data(labelData, (x) => x.uf);

    const enter = labelSel.enter().append("g").attr("class", "label");
    enter.append("rect").attr("class", "label-bg").attr("rx", 6).attr("ry", 6);
    enter.append("text").attr("class", "label-txt");

    const merged = enter.merge(labelSel);

    merged.attr("transform", (x) => {
      const ok = Number.isFinite(x.cx) && Number.isFinite(x.cy);
      return ok ? `translate(${x.cx},${x.cy})` : "translate(-9999,-9999)";
    });

    merged.select("text.label-txt").each(function setText(x) {
      const t = d3.select(this);
      t.selectAll("*").remove();
      const lines = x.lines || [];
      lines.forEach((line, i) => {
        const ufFont = x.small ? 9 : 10;
        const valFont = x.small ? 8 : 9;
        t.append("tspan")
          .attr("x", 0)
          .attr("dy", i === 0 ? 0 : 11)
          .attr("text-anchor", "middle")
          .attr("class", i === 0 ? "label__uf" : "label__value")
          .attr("font-size", i === 0 ? ufFont : valFont)
          .attr("font-weight", i === 0 ? 800 : 700)
          .text(line);
      });
    });

    merged.select("text.label-txt").attr("fill", "#211c16").style("pointer-events", "none");

    merged.select("rect.label-bg").each(function sizeBg() {
      const rect = d3.select(this);
      const parent = this.parentNode;
      if (!parent) return;
      const textNode = parent.querySelector("text");
      if (!textNode) return;
      const bbox = textNode.getBBox();
      const padX = parent.__data__?.small ? 6 : 7;
      const padY = parent.__data__?.small ? 5 : 6;
      rect
        .attr("x", bbox.x - padX)
        .attr("y", bbox.y - padY)
        .attr("width", bbox.width + padX * 2)
        .attr("height", bbox.height + padY * 2)
        .attr("fill", "rgba(255,253,248,.86)")
        .attr("stroke", "rgba(33,28,22,.14)");
    });

    // Avoid overlap using a force layout, and draw leader lines from state centroid -> label.
    const nodes = [];
    merged.each(function buildNode(x) {
      const el = this;
      const textNode = el.querySelector("text");
      const bg = el.querySelector("rect");
      if (!textNode || !bg) return;
      const bbox = bg.getBBox();
      const ok = Number.isFinite(x.cx) && Number.isFinite(x.cy);
      if (!ok) return;
      nodes.push({
        uf: x.uf,
        cx: x.cx,
        cy: x.cy,
        x: x.cx,
        y: x.cy,
        w: Math.max(6, bbox.width),
        h: Math.max(6, bbox.height),
        r: Math.max(6, Math.hypot(Math.max(6, bbox.width), Math.max(6, bbox.height)) / 2),
        pinned: !!x.pinned,
        locked: !!x.locked,
      });
    });

    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const pad = 14;
    const nodeByUf = new Map(nodes.map((n) => [n.uf, n]));

    if (nodes.length) {
      // Stack callouts (outside map) on the right, one below the other.
      const pinned = nodes.filter((n) => n.pinned);
      if (pinned.length) {
        pinned.sort((a, b) => (stackOrder.get(a.uf) ?? 999) - (stackOrder.get(b.uf) ?? 999));
        const stackX = width - reservedRight / 2;
        const y0 = 78;
        const maxH = d3.max(pinned, (d) => d.h) || 22;
        const dy = Math.max(34, Math.ceil(maxH + 14));
        pinned.forEach((n, i) => {
          n.tx = stackX;
          n.ty = y0 + i * dy;
          n.fx = stackX;
          n.fy = y0 + i * dy;
        });
      }

      // Keep selected UFs inside their state (fixed at centroid).
      nodes.forEach((n) => {
        if (!n.locked || n.pinned) return;
        n.fx = n.cx;
        n.fy = n.cy;
      });

      const boundsForce = () => {
        for (const n of nodes) {
          if (n.pinned || n.locked) continue;
          const minX = n.r + 6;
          const maxX = width - n.r - 6;
          const minY = n.r + 6;
          const maxY = height - n.r - 6;
          if (n.x < minX) n.x = (n.x + minX) / 2;
          if (n.x > maxX) n.x = (n.x + maxX) / 2;
          if (n.y < minY) n.y = (n.y + minY) / 2;
          if (n.y > maxY) n.y = (n.y + maxY) / 2;
        }
      };

      const sim = d3
        .forceSimulation(nodes)
        .alpha(1)
        .alphaMin(0.02)
        .alphaDecay(0.06)
        .velocityDecay(0.35)
        .force("x", d3.forceX((d) => d.cx).strength(0.08))
        .force("y", d3.forceY((d) => d.cy).strength(0.08))
        .force("charge", d3.forceManyBody().strength(-10))
        .force(
          "collide",
          d3.forceCollide((d) => (d.r || Math.max(d.w, d.h) / 2) + pad).iterations(4),
        );
      sim.on("tick", boundsForce);

      // Run synchronously (no animation).
      for (let i = 0; i < 320; i += 1) sim.tick();
      sim.stop();

      // Clamp to viewport
      nodes.forEach((n) => {
        if (n.pinned || n.locked) return;
        n.x = clamp(n.x, n.r + 6, width - n.r - 6);
        n.y = clamp(n.y, n.r + 6, height - n.r - 6);
      });

      // Extra collision passes after clamping (edge cases near borders)
      for (let pass = 0; pass < 2; pass += 1) {
        const sim2 = d3
          .forceSimulation(nodes)
          .alpha(0.9)
          .alphaMin(0.08)
          .alphaDecay(0.12)
          .velocityDecay(0.4)
          .force("x", d3.forceX((d) => d.cx).strength(0.05))
          .force("y", d3.forceY((d) => d.cy).strength(0.05))
          .force("charge", d3.forceManyBody().strength(-6))
          .force("collide", d3.forceCollide((d) => (d.r || 8) + pad).iterations(6));
        sim2.on("tick", boundsForce);
        for (let i = 0; i < 160; i += 1) sim2.tick();
        sim2.stop();
        nodes.forEach((n) => {
          if (n.pinned || n.locked) return;
          n.x = clamp(n.x, n.r + 6, width - n.r - 6);
          n.y = clamp(n.y, n.r + 6, height - n.r - 6);
        });
      }

      // Apply positions
      merged.attr("transform", (x) => {
        const n = nodeByUf.get(x.uf);
        if (!n) return "translate(-9999,-9999)";
        return `translate(${n.x},${n.y})`;
      });

      if (shouldShowLeaderLines && leaderGroup) {
        const lines = leaderGroup.selectAll("path.leader").data(nodes, (d) => d.uf);
        lines
          .join("path")
          .attr("class", "leader")
          .attr("fill", "none")
          .attr("stroke", "rgba(33,28,22,.32)")
          .attr("stroke-width", 1.5)
          .attr("marker-end", `url(#${svgId}__arrow)`)
          .attr("d", (d) => {
            // straight-ish with a small bend for nicer aesthetics
            const x1 = d.cx;
            const y1 = d.cy;
            const x2 = d.x;
            const y2 = d.y;
            const mx = (x1 + x2) / 2;
            return `M ${x1} ${y1} Q ${mx} ${y1} ${x2} ${y2}`;
          });
      }
    }

    labelSel.exit().remove();
  }

  // Siglas das UFs ampliadas: aparecem só quando a região está em foco.
  // A lupa desaparece nesse modo, então o mapa precisa identificar os estados.
  if (insetFeatures.length) {
    siglaGroup = g.append("g").attr("class", "inset-siglas").style("display", "none");
    siglaGroup
      .selectAll("text")
      .data(insetFeatures)
      .join("text")
      .attr("x", (d) => path.centroid(d)[0])
      .attr("y", (d) => path.centroid(d)[1] + 3)
      .attr("text-anchor", "middle")
      .attr("font-size", 8)
      .attr("font-weight", 700)
      .attr("fill", "#211c16")
      .attr("stroke", "#fffdf8")
      .attr("stroke-width", 2.4)
      .attr("paint-order", "stroke")
      .style("pointer-events", "none")
      .text((d) => normalizeUf(d?.properties?.SIGLA));
  }

  // Área ampliada: retângulo tracejado no mapa principal + painel de zoom.
  if (insetFeatures.length && insetUfs.length) {
    const zoomBounds = path.bounds({ type: "FeatureCollection", features: insetFeatures });
    zoomTarget = g.append("rect")
      .attr("class", "zoom-target")
      .attr("x", zoomBounds[0][0] - 5)
      .attr("y", zoomBounds[0][1] - 5)
      .attr("width", zoomBounds[1][0] - zoomBounds[0][0] + 10)
      .attr("height", zoomBounds[1][1] - zoomBounds[0][1] + 10)
      .attr("rx", 4)
      .attr("fill", "none")
      .attr("stroke", "#8a5a2b")
      .attr("stroke-opacity", 0.55)
      .attr("stroke-width", 1)
      .attr("stroke-dasharray", "3 3")
      .style("pointer-events", "none");

    insetGroup = drawZoomInset({
      svg,
      features,
      insetUfs,
      color,
      valueByUf,
      labelLinesByUf,
      formatValue,
      width,
      height,
      title: zoomInset?.title || "Detalhe",
      tooltip,
    });
  }

  // Title overlay
  if (title || subtitle) {
    const t = svg.append("g").attr("transform", "translate(14,18)");
    if (title)
      t.append("text")
        .text(title)
        .attr("fill", "#211c16")
        .attr("font-size", 14)
        .attr("font-weight", 700);
    if (subtitle)
      t.append("text")
        .text(subtitle)
        .attr("y", 16)
        .attr("fill", "#6b6154")
        .attr("font-size", 12)
        .attr("font-weight", 600);
  }

  // Legend (min/0/max)
  const legendHost = wrap.querySelector?.(`[data-legend-for="${svgId}"]`);
  if (legendHost) {
    const minTxt = formatLegend ? formatLegend(-maxAbs) : formatSignedPct(-maxAbs);
    const maxTxt = formatLegend ? formatLegend(maxAbs) : formatSignedPct(maxAbs);
    legendHost.innerHTML = `
      <div class="legend">
        <span class="mono">${minTxt}</span>
        <span class="legend__bar" aria-hidden="true"></span>
        <span class="mono">${maxTxt}</span>
        <span class="muted">${subtitle ?? ""}</span>
      </div>
    `;
  }

  const inRegion = (feature) =>
    !activeRegion || regionByUf?.get?.(normalizeUf(feature?.properties?.SIGLA)) === activeRegion;

  function setRegion(region) {
    activeRegion = region || null;
    statePaths
      .attr("opacity", (d) => (inRegion(d) ? 1 : 0.22))
      .attr("stroke", (d) => (activeRegion && inRegion(d) ? "#8a5a2b" : "#c6b69c"))
      .attr("stroke-width", (d) => (activeRegion && inRegion(d) ? 1.6 : 0.9));
    if (labelGroup) {
      labelGroup.selectAll("g.label").attr("opacity", (d) => (inRegion(d.d) ? 1 : 0.22));
    }
    if (leaderGroup) leaderGroup.attr("opacity", activeRegion ? 0.25 : 1);
    if (siglaGroup) {
      const insetRegion = insetUfs.length ? regionByUf?.get?.(insetUfs[0]) : null;
      siglaGroup.style(
        "display",
        activeRegion && activeRegion === insetRegion ? null : "none",
      );
    }
    if (insetGroup) insetGroup.style("display", activeRegion ? "none" : null);
    if (zoomTarget) zoomTarget.style("display", activeRegion ? "none" : null);
  }

  function focus(uf) {
    statePaths.classed(
      "is-focused",
      (d) => !!uf && normalizeUf(d?.properties?.SIGLA) === uf,
    );
  }

  setRegion(null);
  return { color, maxAbs, setRegion, focus };
}

function _serializeSvg(svgNode) {
  const clone = svgNode.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");

  // Ensure width/height are present (helps some renderers)
  const vb = clone.getAttribute("viewBox");
  if (vb) {
    const parts = vb.split(/\s+/).map((x) => Number(x));
    if (parts.length === 4 && parts.every((n) => Number.isFinite(n))) {
      clone.setAttribute("width", String(parts[2]));
      clone.setAttribute("height", String(parts[3]));
    }
  }

  const serializer = new XMLSerializer();
  return serializer.serializeToString(clone);
}

function downloadSvg(svgId, filename) {
  const svgNode = document.getElementById(svgId);
  if (!svgNode) return;
  const svgText = _serializeSvg(svgNode);
  const blob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || `${svgId}.svg`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function svgToPngDataUrl(svgNode, { scale = 2 } = {}) {
  const svgText = _serializeSvg(svgNode);
  const blob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);

  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      try {
        const vb = svgNode.getAttribute("viewBox");
        let w = svgNode.clientWidth || 800;
        let h = svgNode.clientHeight || 420;
        if (vb) {
          const parts = vb.split(/\s+/).map((x) => Number(x));
          if (parts.length === 4 && parts.every((n) => Number.isFinite(n))) {
            w = parts[2];
            h = parts[3];
          }
        }
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(w * scale);
        canvas.height = Math.round(h * scale);
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("Canvas 2D context unavailable");
        ctx.setTransform(scale, 0, 0, scale, 0, 0);
        ctx.clearRect(0, 0, w, h);
        ctx.drawImage(img, 0, 0);
        resolve(canvas.toDataURL("image/png"));
      } catch (e) {
        reject(e);
      } finally {
        URL.revokeObjectURL(url);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Falha ao converter SVG em PNG"));
    };
    img.src = url;
  });
}

async function downloadPng(svgId, filename, { scale } = {}) {
  const svgNode = document.getElementById(svgId);
  if (!svgNode) return;
  const dataUrl = await svgToPngDataUrl(svgNode, { scale: scale || Math.max(2, Math.floor(window.devicePixelRatio || 1)) });
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename || `${svgId}.png`;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function wireMapDownloads() {
  const btns = document.querySelectorAll("[data-download-map]");
  btns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const svgId = btn.getAttribute("data-svg-id");
      const kind = btn.getAttribute("data-kind") || "png";
      const filename = btn.getAttribute("data-filename") || undefined;
      if (!svgId) return;
      if (kind === "svg") downloadSvg(svgId, filename);
      else downloadPng(svgId, filename).catch((e) => {
        // eslint-disable-next-line no-console
        console.error(e);
        alert("Não foi possível baixar a imagem. Veja o console.");
      });
    });
  });
}
