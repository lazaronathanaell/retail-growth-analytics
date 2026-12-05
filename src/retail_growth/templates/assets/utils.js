/* Utilitários compartilhados pelas páginas do relatório. */

function getData() {
  const data = window.__RETAIL_GROWTH__;
  if (!data) {
    throw new Error("Payload não carregado. Abra o relatório via ./index.html (data.js).");
  }
  return data;
}

function isFiniteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function formatInt(value) {
  if (!isFiniteNumber(value)) return "-";
  return new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }).format(value);
}

function formatNumber(value, { digits = 0 } = {}) {
  if (!isFiniteNumber(value)) return "-";
  return new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

function formatCurrencyBRL(value) {
  if (!isFiniteNumber(value)) return "-";
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatCompactBRL(value, { digits = 1 } = {}) {
  if (!isFiniteNumber(value)) return "-";
  const sign = value < 0 ? "-" : "";
  const size = Math.abs(value);
  if (size >= 1e9) return `${sign}R$ ${formatNumber(size / 1e9, { digits })} bi`;
  if (size >= 1e6) return `${sign}R$ ${formatNumber(size / 1e6, { digits })} mi`;
  if (size >= 1e3) return `${sign}R$ ${formatNumber(size / 1e3, { digits })} mil`;
  return `${sign}R$ ${formatNumber(size, { digits: 0 })}`;
}

function formatPct(value, { digits = 1 } = {}) {
  if (!isFiniteNumber(value)) return "-";
  const scaled = value * 100;
  // Evita "-0,0%": arredonda para zero quando a variação é menor que a precisão.
  const rounded = Math.abs(scaled) < 0.5 * 10 ** -digits ? 0 : scaled;
  return `${formatNumber(rounded, { digits })}%`;
}

function formatSignedPct(value, { digits = 1 } = {}) {
  if (!isFiniteNumber(value)) return "-";
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatPct(value, { digits })}`;
}

function formatScore(value, { digits = 1 } = {}) {
  return formatNumber(value, { digits });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function median(values) {
  const clean = (values || []).filter(isFiniteNumber).sort((a, b) => a - b);
  if (!clean.length) return null;
  const middle = Math.floor(clean.length / 2);
  return clean.length % 2 ? clean[middle] : (clean[middle - 1] + clean[middle]) / 2;
}

function standardDeviation(values) {
  const clean = (values || []).filter(isFiniteNumber);
  if (clean.length < 2) return null;
  const mean = clean.reduce((acc, value) => acc + value, 0) / clean.length;
  const variance =
    clean.reduce((acc, value) => acc + (value - mean) ** 2, 0) / (clean.length - 1);
  return Math.sqrt(variance);
}

function sumBy(rows, key) {
  return (rows || []).reduce((acc, row) => acc + (isFiniteNumber(row?.[key]) ? row[key] : 0), 0);
}
