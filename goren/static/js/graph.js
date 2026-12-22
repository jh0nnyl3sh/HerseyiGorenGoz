// İlişki grafiği: bulgular düğüm olur, taranabilir düğümler tıklanıp genişletilir.
import { el, link, scan } from "./ui.js";

const PER_TYPE = 25; // Bir türden en fazla bu kadar düğüm çiz, yoksa grafik okunmaz.
const SKIP = new Set(["Özet", "Uyarı", "Tarih", "Durum", "SOA", "TXT", "Saat dilimi", "Blok başlangıcı", "Blok sonu", "Ulusal", "Etiket", "Domain", "DMARC", "CAA", "Ad sunucusu"]);
const css = name => getComputedStyle(document.body).getPropertyValue(name).trim();

// light-dark() değerini tarayıcıya hesaplatıp düz renge çevirir.
function color(name) {
  const probe = el("span");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  const value = getComputedStyle(probe).color;
  probe.remove();
  return value;
}

export function createGraph(container, root) {
  const canvas = el("div", { className: "graph" });
  const info = el("div", { className: "graph-info" }, "Ayrıntı için bir düğüme tıkla. Mavi düğümler taranıp genişletilebilir.");
  const status = el("p", { className: "muted", role: "status" });
  const expandIps = el("button", { className: "quiet", type: "button", onclick: expandAllIps }, "Bulunan IP'leri tara");
  container.replaceChildren(info, canvas, el("div", { className: "toolbar" }, expandIps, status));

  const scanned = new Set([root.value]);
  const cy = cytoscape({
    container: canvas,
    maxZoom: 3,
    style: [
      { selector: "node", style: { label: "data(label)", "font-size": 11, "min-zoomed-font-size": 7, color: color("--ink"), "background-color": color("--muted"), width: 16, height: 16, "text-valign": "bottom", "text-margin-y": 4, "text-max-width": 130, "text-wrap": "ellipsis" } },
      { selector: "node[pivot]", style: { "background-color": css("--sky") } },
      { selector: "node.scanned", style: { "background-color": css("--cobalt"), width: 34, height: 34, "border-width": 4, "border-color": css("--sky"), "font-size": 14 } },
      { selector: "node.breach", style: { "background-color": color("--bad"), shape: "diamond" } },
      { selector: "node.warn", style: { "background-color": color("--warn"), shape: "triangle" } },
      { selector: "node.found", style: { "background-color": color("--good") } },
      { selector: "node:selected", style: { "border-width": 3, "border-color": color("--ink") } },
      { selector: "edge", style: { width: 1, "line-color": color("--line"), "curve-style": "haystack" } },
    ],
  });

  // Her hedefin bulgularını etrafında iç içe elipslere dizer. Etiketler yatay olduğu
  // için elipsler yatayda geniştir. Hedef kümeleri yan yana, ikişerli satırlar olur.
  function layout(focus) {
    const placed = new Set(), clusters = [];
    const centers = cy.nodes(".scanned").toArray();
    for (const center of centers) placed.add(center.id());
    for (const center of centers) {
      const children = center.neighborhood("node").toArray().filter(n => !placed.has(n.id()));
      const spots = [[center, 0, 0]];
      let ring = 0, rest = children;
      while (rest.length) {
        const now = rest.slice(0, 10 + 6 * ring);
        rest = rest.slice(now.length);
        now.forEach((node, i) => {
          const angle = 2 * Math.PI * (i + ring / 2) / now.length;
          spots.push([node, Math.cos(angle) * (190 + 170 * ring), Math.sin(angle) * (90 + 75 * ring)]);
          placed.add(node.id());
        });
        ring++;
      }
      clusters.push({ spots, width: 340 + 340 * ring, height: 140 + 150 * ring });
    }
    let top = 0;
    for (let i = 0; i < clusters.length; i += 2) {
      const pair = clusters.slice(i, i + 2), height = Math.max(...pair.map(c => c.height));
      let left = 0;
      for (const cluster of pair) {
        for (const [node, x, y] of cluster.spots) node.position({ x: left + cluster.width / 2 + x, y: top + height / 2 + y });
        left += cluster.width;
      }
      top += height;
    }
    cy.fit(undefined, 30);
    if (cy.zoom() < .65) { // Çok küçülürse son taranan hedefe odaklan, gerisi kaydırılarak görülür.
      cy.zoom(.8);
      cy.center(cy.getElementById(focus));
    }
  }

  function add(target, results) {
    const center = target.value;
    if (cy.getElementById(center).empty()) cy.add({ data: { id: center, label: center, type: "Hedef", value: center } });
    cy.getElementById(center).addClass("scanned");
    const counts = {};
    let hidden = 0;
    for (const f of results.flatMap(r => r.findings)) {
      if (SKIP.has(f.type) && !f.pivot || f.status === "check" || !f.value) continue;
      counts[f.type] = (counts[f.type] || 0) + 1;
      if (counts[f.type] > PER_TYPE) { hidden++; continue; }
      // Aynı IP ya da sunucu iki hedefte de çıkarsa tek düğümde birleşir; ilişki böyle görünür.
      const id = f.pivot || `${f.type}:${f.value}`;
      if (id === center) continue;
      if (cy.getElementById(id).empty()) {
        const label = f.status === "found" ? f.type : f.type === "Açık port" ? `port ${f.value}` : f.pivot || f.value;
        const data = { id, label, type: f.type, value: f.value, detail: f.detail, url: f.url };
        if (f.pivot) data.pivot = f.pivot;
        cy.add({ data, classes: f.status });
      }
      const edge = `${center}->${id}`;
      if (cy.getElementById(edge).empty()) cy.add({ data: { id: edge, source: center, target: id } });
    }
    if (hidden) status.textContent = `Okunabilirlik için ${hidden} düğüm çizilmedi, tamamı listede.`;
    expandIps.disabled = !pendingIps().length;
    layout(center);
  }

  const pendingIps = () => cy.nodes("[pivot]").filter(n => ["A", "AAAA"].includes(n.data("type")) && !scanned.has(n.id())).map(n => n.id());

  async function expand(value) {
    if (scanned.has(value)) return;
    scanned.add(value);
    status.textContent = `${value} taranıyor`;
    const results = [];
    let target;
    try {
      await scan(value, event => {
        if (event.event === "start") target = event.target;
        if (event.event === "result") results.push(event.result);
      });
      status.textContent = `${value} tarandı`;
      add(target, results);
    } catch (error) {
      scanned.delete(value);
      status.textContent = `${value}: ${error.message}`;
    }
  }

  async function expandAllIps() {
    expandIps.disabled = true;
    for (const ip of pendingIps().slice(0, 10)) await expand(ip);
    expandIps.disabled = !pendingIps().length;
  }

  cy.on("tap", "node", event => {
    const d = event.target.data();
    info.replaceChildren(el("strong", {}, d.type), link(d.url || d.value, d.value), d.detail || "");
    if (d.pivot && !scanned.has(d.pivot)) {
      const button = el("button", { className: "quiet", type: "button", onclick: () => { button.disabled = true; expand(d.pivot); } }, "Tara ve genişlet");
      info.append(button);
    }
  });

  return { add };
}
