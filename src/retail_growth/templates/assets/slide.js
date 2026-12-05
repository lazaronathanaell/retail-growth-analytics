function setMode(mode) {
  if (!mode) return;
  document.body.setAttribute("data-mode", mode);
}

function getModeFromUrl() {
  const u = new URL(window.location.href);
  return u.searchParams.get("mode");
}

function applySlideScale() {
  const mode = document.body.getAttribute("data-mode");
  if (mode !== "slide") return;

  const frame = document.querySelector(".slide-frame");
  if (!frame) return;

  const slideW =
    Number(getComputedStyle(document.documentElement).getPropertyValue("--slide-w")) || 1365;
  const slideH =
    Number(getComputedStyle(document.documentElement).getPropertyValue("--slide-h")) || 768;

  const pad = 16;
  const topbar = document.querySelector(".topbar");
  const topH = topbar ? Math.ceil(topbar.getBoundingClientRect().height) : 0;
  const availW = Math.max(320, window.innerWidth - pad * 2);
  const availH = Math.max(320, window.innerHeight - pad * 2 - topH);

  // Usa a altura real do conteúdo (sem transform), não uma altura fixa:
  // páginas mais altas que 16:9 são reduzidas em vez de cortadas.
  const contentH = Math.max(slideH, frame.offsetHeight || slideH);
  const scale = Math.min(availW / slideW, availH / contentH);

  frame.style.transform = `scale(${Math.max(0.2, Math.min(1.0, scale)).toFixed(4)})`;
}

function initSlideMode() {
  const mode = getModeFromUrl();
  if (mode) setMode(mode);
  applySlideScale();
  window.addEventListener("resize", () => applySlideScale());
}

function toggleMode() {
  const u = new URL(window.location.href);
  const cur = document.body.getAttribute("data-mode") || "";
  const next = cur === "slide" ? "" : "slide";
  if (next) u.searchParams.set("mode", next);
  else u.searchParams.delete("mode");
  window.location.href = u.toString();
}

function wireModeToggle() {
  const btn = document.getElementById("modeToggle");
  if (!btn) return;
  const cur = document.body.getAttribute("data-mode") || "";
  btn.textContent = cur === "slide" ? "Modo normal" : "Modo slide";
  btn.addEventListener("click", () => toggleMode());
}
