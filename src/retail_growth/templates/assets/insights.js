/* Carrossel "leitura rápida": cada ponto vira uma lâmina com um mini-visual. */

/** Ciclo normal de avanço. */
const INSIGHTS_INTERVAL_MS = 12_000;
/** Quanto tempo fica parado depois que o usuário interage. */
const INSIGHTS_HOLD_MS = 45_000;
/** Deslocamento inicial por carrossel, para dois na mesma página não trocarem juntos. */
const INSIGHTS_STAGGER_MS = 4_000;

function _prefersReducedMotion() {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
}

const VISUAL_TONES = {
  positive: "#1e6b63",
  negative: "#ad4630",
  neutral: "#4f6373",
};

function _svgEl(name, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value));
  return el;
}

function _tone(spec) {
  return VISUAL_TONES[spec?.tone] || VISUAL_TONES.neutral;
}

function _fmtVisual(value, format) {
  if (!isFiniteNumber(value)) return "–";
  if (format === "brl") return formatCurrencyBRL(value);
  if (format === "brl_compact") return formatCompactBRL(value);
  if (format === "pct") return formatSignedPct(value);
  if (format === "pct_abs") return formatPct(value);
  if (format === "score") return formatScore(value);
  if (format === "p") return formatNumber(value, { digits: 3 });
  if (format === "int") return formatInt(value);
  return formatNumber(value, { digits: 1 });
}

function _renderStat(host, spec) {
  const box = document.createElement("div");
  box.className = "vstat";
  box.innerHTML = `
    <span class="vstat__value" style="color:${_tone(spec)}">${escapeHtml(_fmtVisual(spec.value, spec.format))}</span>
    <span class="vstat__label">${escapeHtml(spec.label || "")}</span>
  `;
  host.appendChild(box);
}

function _renderBars(host, spec) {
  const rows = spec.items || [];
  if (!rows.length) return;
  const width = 132;
  const rowHeight = 30;
  const height = rows.length * rowHeight;
  const positiveOnly = rows.every((row) => row.value >= 0);
  const negativeOnly = rows.every((row) => row.value <= 0);
  const zero = positiveOnly ? 0 : negativeOnly ? width : width / 2;
  const maxAbs = Math.max(...rows.map((row) => Math.abs(row.value) || 0), 1e-9);
  const fmt = (value) =>
    spec.format === "brl" ? formatCompactBRL(value, { digits: 1 }) : _fmtVisual(value, spec.format);

  const svg = _svgEl("svg", { viewBox: `0 0 ${width} ${height}`, width: "100%", height });
  rows.forEach((row, index) => {
    const top = index * rowHeight;

    const label = _svgEl("text", { x: 0, y: top + 9, "font-size": 8.5, fill: "#6b6154" });
    label.textContent = row.label;
    svg.appendChild(label);

    const value = _svgEl("text", {
      x: width,
      y: top + 9,
      "text-anchor": "end",
      "font-size": 8.5,
      "font-weight": 700,
      fill: "#3d352b",
    });
    value.textContent = fmt(row.value);
    svg.appendChild(value);

    svg.appendChild(
      _svgEl("line", { x1: 0, x2: width, y1: top + 18, y2: top + 18, stroke: "#ece4d6" }),
    );
    svg.appendChild(
      _svgEl("line", { x1: zero, x2: zero, y1: top + 14, y2: top + 22, stroke: "#d8cab2" }),
    );

    const span = positiveOnly || negativeOnly ? width - 2 : width / 2 - 2;
    const barWidth = (Math.abs(row.value) / maxAbs) * span;
    const barX = positiveOnly ? 0 : negativeOnly ? width - barWidth : row.value >= 0 ? zero : zero - barWidth;
    svg.appendChild(
      _svgEl("rect", {
        x: barX,
        y: top + 15,
        width: Math.max(1, barWidth),
        height: 6,
        rx: 2,
        fill: row.value >= 0 ? VISUAL_TONES.positive : VISUAL_TONES.negative,
      }),
    );
  });
  host.appendChild(svg);
}

function _renderShare(host, spec) {
  const total = isFiniteNumber(spec.value) ? Math.max(0, Math.min(1, spec.value)) : 0;
  const size = 104;
  const radius = 34;
  const center = size / 2;
  const circumference = 2 * Math.PI * radius;

  const svg = _svgEl("svg", { viewBox: `0 0 ${size} 92`, width: size, height: 92 });
  svg.appendChild(
    _svgEl("circle", {
      cx: center,
      cy: center,
      r: radius,
      fill: "none",
      stroke: "#ece4d6",
      "stroke-width": 8,
    }),
  );
  svg.appendChild(
    _svgEl("circle", {
      cx: center,
      cy: center,
      r: radius,
      fill: "none",
      stroke: _tone(spec),
      "stroke-width": 8,
      "stroke-linecap": "round",
      "stroke-dasharray": `${circumference * total} ${circumference}`,
      transform: `rotate(-90 ${center} ${center})`,
    }),
  );

  const value = _svgEl("text", {
    x: center,
    y: center + 6,
    "text-anchor": "middle",
    "font-size": 17,
    "font-weight": 700,
    fill: "#211c16",
  });
  value.textContent = formatPct(total, { digits: 0 });
  svg.appendChild(value);

  const label = _svgEl("text", {
    x: center,
    y: 88,
    "text-anchor": "middle",
    "font-size": 8.5,
    fill: "#6b6154",
  });
  label.textContent = spec.label || "";
  svg.appendChild(label);
  host.appendChild(svg);
}

function _renderRange(host, spec) {
  const low = spec.low;
  const high = spec.high;
  if (!isFiniteNumber(low) || !isFiniteNumber(high)) return;
  const width = 132;
  const height = 92;
  const left = 8;
  const right = width - 8;
  const span = Math.abs(high - low) || 1;
  const padding = span * 0.35;
  const min = Math.min(low, high) - padding;
  const max = Math.max(low, high) + padding;
  const x = (value) => left + ((value - min) / (max - min)) * (right - left);

  const svg = _svgEl("svg", { viewBox: `0 0 ${width} ${height}`, width: "100%", height });
  svg.appendChild(
    _svgEl("line", { x1: left, x2: right, y1: 54, y2: 54, stroke: "#e2d7c5", "stroke-width": 3, "stroke-linecap": "round" }),
  );
  svg.appendChild(
    _svgEl("line", { x1: x(low), x2: x(high), y1: 54, y2: 54, stroke: "#1e6b63", "stroke-width": 3, "stroke-linecap": "round" }),
  );
  [
    [low, "#8a5a2b"],
    [high, "#1e6b63"],
  ].forEach(([value, color]) => {
    svg.appendChild(_svgEl("circle", { cx: x(value), cy: 54, r: 4.5, fill: color, stroke: "#fffdf8", "stroke-width": 2 }));
  });

  const labelLow = _svgEl("text", { x: x(low), y: 74, "text-anchor": "middle", "font-size": 8.5, fill: "#6b6154" });
  labelLow.textContent = _fmtVisual(low, spec.format);
  svg.appendChild(labelLow);

  const labelHigh = _svgEl("text", { x: x(high), y: 74, "text-anchor": "middle", "font-size": 8.5, fill: "#3d352b", "font-weight": 700 });
  labelHigh.textContent = _fmtVisual(high, spec.format);
  svg.appendChild(labelHigh);

  const caption = _svgEl("text", { x: width / 2, y: 14, "text-anchor": "middle", "font-size": 8.5, fill: "#6b6154" });
  caption.textContent = spec.label || "";
  svg.appendChild(caption);
  host.appendChild(svg);
}

function _renderRank(host, spec) {
  const rows = spec.items || [];
  const max = Math.max(...rows.map((row) => Math.abs(row.value) || 0), 1e-9);
  const box = document.createElement("div");
  box.className = "vrank";
  box.innerHTML = rows
    .map(
      (row) => `
      <div class="vrank__row">
        <span class="vrank__label">${escapeHtml(row.label)}</span>
        <span class="vrank__track"><i style="width:${Math.max(4, (row.value / max) * 100)}%"></i></span>
        <span class="vrank__value">${escapeHtml(formatScore(row.value))}</span>
      </div>`,
    )
    .join("");
  host.appendChild(box);
}

function _renderTags(host, spec) {
  const box = document.createElement("div");
  box.className = "vtags";
  box.innerHTML = (spec.items || [])
    .map((text) => `<span class="vtag">${escapeHtml(text)}</span>`)
    .join("");
  host.appendChild(box);
}

function _renderChecks(host, spec) {
  const threshold = isFiniteNumber(spec.threshold) ? spec.threshold : 0.05;
  const format = spec.format || "p";
  const mode = spec.mode || "pvalue";
  const box = document.createElement("div");
  box.className = "vchecks";
  box.innerHTML = (spec.items || [])
    .map((item) => {
      // p-valor alto não é "ruim", é ausência de evidência: fica neutro.
      const ok =
        mode === "quality"
          ? !isFiniteNumber(item.value) || item.value <= (spec.threshold ?? 0)
          : item.value < threshold;
      const color =
        mode === "quality"
          ? ok
            ? VISUAL_TONES.positive
            : VISUAL_TONES.negative
          : item.value < threshold
            ? VISUAL_TONES.negative
            : VISUAL_TONES.neutral;
      const text = format === "int" ? formatInt(item.value) : `p = ${_fmtVisual(item.value, "p")}`;
      return `
        <div class="vcheck">
          <span class="vcheck__dot" style="background:${color}"></span>
          <span class="vcheck__label">${escapeHtml(item.label)}</span>
          <span class="vcheck__value">${escapeHtml(text)}</span>
        </div>`;
    })
    .join("");
  host.appendChild(box);
}

function renderInsightVisual(host, spec) {
  if (!host || !spec) return;
  host.innerHTML = "";
  switch (spec.type) {
    case "stat":
      return _renderStat(host, spec);
    case "bars":
      return _renderBars(host, spec);
    case "share":
      return _renderShare(host, spec);
    case "range":
      return _renderRange(host, spec);
    case "rank":
      return _renderRank(host, spec);
    case "tags":
      return _renderTags(host, spec);
    case "pvalues":
      return _renderChecks(host, spec);
    default:
      return undefined;
  }
}

function initInsightCarousel(root) {
  if (!root) return null;
  const slides = [...root.querySelectorAll(".insight-slide")];
  if (!slides.length) return null;

  const dotsHost = root.querySelector(".insights__dots");
  const counter = root.querySelector(".insights__counter");
  const progress = root.querySelector("[data-progress]");
  const total = slides.length;
  const order = [...document.querySelectorAll("[data-insights]")].indexOf(root);
  const autoplay = !_prefersReducedMotion() && total > 1;

  let index = 0;
  let timer = null;

  slides.forEach((slide) => {
    const host = slide.querySelector("[data-visual]");
    if (!host) return;
    try {
      renderInsightVisual(host, JSON.parse(host.dataset.visual || "{}"));
    } catch (error) {
      console.error("Falha ao desenhar visual do insight", error);
    }
  });

  // Barra fina que mostra quanto falta para o próximo avanço automático.
  function animateProgress(ms) {
    if (!progress) return;
    progress.style.animation = "none";
    void progress.offsetWidth;
    if (ms > 0) progress.style.animation = `insights-progress ${ms}ms linear forwards`;
  }

  function schedule(ms) {
    clearTimeout(timer);
    if (!autoplay) {
      animateProgress(0);
      return;
    }
    animateProgress(ms);
    timer = setTimeout(() => show(index + 1), ms);
  }

  /** Avança para `next`; `hold` mantém a lâmina por 45s após uma interação. */
  function show(next, { hold = false } = {}) {
    index = (next + total) % total;
    slides.forEach((slide, position) => slide.classList.toggle("is-active", position === index));
    dots.forEach((dot, position) => {
      dot.classList.toggle("is-active", position === index);
      dot.setAttribute("aria-current", position === index ? "true" : "false");
    });
    if (counter) counter.textContent = `${index + 1} / ${total}`;
    schedule(hold ? INSIGHTS_HOLD_MS : INSIGHTS_INTERVAL_MS);
  }

  const dots = slides.map((_, position) => {
    const dot = document.createElement("button");
    dot.type = "button";
    dot.className = "dot-btn";
    dot.setAttribute("aria-label", `Ir para o ponto ${position + 1}`);
    dot.addEventListener("click", () => show(position, { hold: true }));
    dotsHost?.appendChild(dot);
    return dot;
  });

  root.querySelector("[data-prev]")?.addEventListener("click", () => show(index - 1, { hold: true }));
  root.querySelector("[data-next]")?.addEventListener("click", () => show(index + 1, { hold: true }));

  // Qualquer clique/toque no bloco segura a lâmina atual (sem trocar).
  root.addEventListener("pointerdown", () => {
    if (autoplay) schedule(INSIGHTS_HOLD_MS);
  });

  root.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      show(index - 1, { hold: true });
    }
    if (event.key === "ArrowRight") {
      event.preventDefault();
      show(index + 1, { hold: true });
    }
  });

  // Aba em segundo plano não deve consumir lâminas.
  document.addEventListener("visibilitychange", () => {
    if (!autoplay) return;
    if (document.hidden) {
      clearTimeout(timer);
      progress?.style.setProperty("animation-play-state", "paused");
    } else {
      progress?.style.removeProperty("animation-play-state");
      schedule(INSIGHTS_INTERVAL_MS);
    }
  });

  show(0);
  if (autoplay) schedule(INSIGHTS_INTERVAL_MS + Math.max(0, order) * INSIGHTS_STAGGER_MS);

  return { show, getIndex: () => index };
}
