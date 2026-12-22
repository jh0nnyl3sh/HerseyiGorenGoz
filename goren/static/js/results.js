// Tarama sonuçlarını liste ve grafik olarak gösterir.
import { el, link, formatDate, KINDS } from "./ui.js";
import { createGraph } from "./graph.js";

const VISIBLE_ROWS = 40;

function row(finding, onPivot) {
  const value = el("div", { className: "value" }, link(finding.url || finding.value, finding.value));
  if (finding.detail) value.append(el("small", {}, finding.detail));
  return el("div", { className: `row ${finding.status || ""}` },
    el("div", { className: "type" }, finding.type), value,
    finding.pivot && onPivot
      ? el("button", { className: "quiet", type: "button", "aria-label": `${finding.pivot} hedefini tara`, onclick: () => onPivot(finding.pivot) }, "Tara")
      : null);
}

function fillModule(section, result, onPivot) {
  const main = result.findings.filter(f => f.status !== "check");
  const manual = result.findings.filter(f => f.status === "check");
  const count = main.filter(f => f.type !== "Özet" && f.type !== "Uyarı").length;
  section.replaceChildren(el("header", {}, el("h3", {}, result.description), el("span", {}, `${count} bulgu, ${result.seconds} sn`)));
  if (result.error) section.append(el("p", { className: "error" }, result.error));
  else if (!count) section.append(el("p", { className: "muted" }, result.module === "breaches" ? "Bilinen bir sızıntıda geçmiyor." : "Kayıt bulunamadı."));
  section.append(...main.slice(0, VISIBLE_ROWS).map(f => row(f, onPivot)));
  if (main.length > VISIBLE_ROWS) {
    const more = el("button", { className: "quiet", type: "button", onclick: () => more.replaceWith(...main.slice(VISIBLE_ROWS).map(f => row(f, onPivot))) },
      `Kalan ${main.length - VISIBLE_ROWS} satırı göster`);
    section.append(more);
  }
  if (manual.length) section.append(el("details", {}, el("summary", {}, `Elle kontrol edilecekler (${manual.length})`), ...manual.map(f => row(f))));
}

export function renderDiff(diff) {
  if (!diff) return null;
  const since = formatDate(diff.since);
  if (!diff.added.length && !diff.removed.length) return el("p", { className: "notice" }, `${since} tarihli taramadan beri değişiklik yok.`);
  const list = (title, items) => items.length
    ? el("div", {}, el("strong", {}, `${title} (${items.length})`), el("ul", {}, ...items.slice(0, 20).map(i => el("li", {}, `${i.type}: ${i.value}`)), items.length > 20 ? el("li", {}, `ve ${items.length - 20} tane daha`) : null))
    : null;
  return el("div", { className: "notice" }, el("p", {}, `${since} tarihli taramaya göre değişenler`), list("Yeni", diff.added), list("Artık yok", diff.removed));
}

// Sonuç görünümünü kurar. Döndürdüğü nesneyle sonuçlar geldikçe eklenir.
export function createResults(container, target, modules, onPivot) {
  const list = el("div");
  const graphBox = el("div", { hidden: true });
  const top = el("div");
  const sections = new Map();
  const results = [];
  let graph;

  const show = graphic => {
    list.hidden = graphic;
    graphBox.hidden = !graphic;
    listButton.setAttribute("aria-pressed", !graphic);
    graphButton.setAttribute("aria-pressed", graphic);
    if (graphic && !graph) {
      graph = createGraph(graphBox, target);
      graph.add(target, results);
    }
  };
  const listButton = el("button", { className: "quiet", type: "button", "aria-pressed": "true", onclick: () => show(false) }, "Liste");
  const graphButton = el("button", { className: "quiet", type: "button", "aria-pressed": "false", disabled: true, onclick: () => show(true) }, "İlişki grafiği");

  for (const m of modules) {
    const section = el("section", { className: "module" }, el("header", {}, el("h3", {}, m.description), el("span", {}, "Taranıyor")), el("div", { className: "pending" }));
    sections.set(m.module, section);
    list.append(section);
  }
  container.replaceChildren(
    el("div", { className: "toolbar" }, el("h2", {}, `${target.value} `, el("small", { className: "muted" }, KINDS[target.kind])), listButton, graphButton),
    top, list, graphBox);

  return {
    add(result) {
      results.push(result);
      fillModule(sections.get(result.module), result, onPivot);
    },
    finish(diff) {
      graphButton.disabled = false;
      const notice = renderDiff(diff);
      if (notice) top.append(notice);
    },
  };
}
