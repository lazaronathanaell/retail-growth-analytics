/* Tabelas HTML com formatação por coluna e botão "ver tudo". */

function renderTable({
  mountId,
  columns,
  rows,
  rowClassName,
  limit,
  showMoreLabel,
  showLessLabel,
  emptyLabel = "Sem dados",
}) {
  const mount = document.getElementById(mountId);
  if (!mount) return;

  const allRows = rows || [];
  const initialLimit = Number.isFinite(limit) ? Math.max(1, Math.floor(limit)) : null;
  const canToggle = initialLimit !== null && allRows.length > initialLimit;

  const renderCell = (column, row) => {
    const raw = typeof column.value === "function" ? column.value(row) : row?.[column.key];
    if (column.html) return column.format ? column.format(raw, row) : raw ?? "";
    const value = column.format ? column.format(raw, row) : raw ?? "-";
    return escapeHtml(value);
  };

  const header = `<thead><tr>${columns
    .map(
      (column) =>
        `<th class="${column.align === "right" ? "right" : ""}">${escapeHtml(column.label)}</th>`,
    )
    .join("")}</tr></thead>`;

  const renderBody = (subset) =>
    subset
      .map((row) => {
        const cells = columns
          .map(
            (column) =>
              `<td class="${column.align === "right" ? "right" : ""}">${renderCell(column, row)}</td>`,
          )
          .join("");
        const className = rowClassName ? rowClassName(row) : "";
        return `<tr class="${className}">${cells}</tr>`;
      })
      .join("");

  const render = (subset) => {
    if (!allRows.length) {
      mount.innerHTML = `<div class="empty">${escapeHtml(emptyLabel)}</div>`;
      return;
    }
    const toggle = canToggle
      ? `<div class="actions"><button class="btn" type="button" data-action="toggle">${
          showMoreLabel || `Ver tudo (${allRows.length})`
        }</button></div>`
      : "";
    mount.innerHTML = `<div class="table-wrap"><table>${header}<tbody>${renderBody(
      subset,
    )}</tbody></table></div>${toggle}`;
  };

  render(canToggle ? allRows.slice(0, initialLimit) : allRows);

  if (canToggle) {
    let expanded = false;
    mount.addEventListener("click", (event) => {
      const button = event.target.closest('button[data-action="toggle"]');
      if (!button) return;
      expanded = !expanded;
      render(expanded ? allRows : allRows.slice(0, initialLimit));
      const nextButton = mount.querySelector('button[data-action="toggle"]');
      if (nextButton) {
        nextButton.textContent = expanded
          ? showLessLabel || "Mostrar menos"
          : showMoreLabel || `Ver tudo (${allRows.length})`;
      }
    });
  }
}

function tag(text, kind) {
  const className = kind ? `tag tag--${kind}` : "tag";
  return `<span class="${className}">${escapeHtml(text)}</span>`;
}
