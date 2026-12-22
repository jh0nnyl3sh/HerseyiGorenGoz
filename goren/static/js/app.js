// Sayfa geçişleri, arama ve geçmiş.
import { $, el, api, getJson, scan, formatDate, KINDS } from "./ui.js";
import { createResults } from "./results.js";
import { initFootprint } from "./footprint.js";
import { showMap, hideMap } from "./map.js";

const VIEWS = ["ara", "izim", "harita", "gecmis"];
let running;

function showView() {
  const name = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "ara";
  for (const view of VIEWS) $(view).hidden = view !== name;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === `#${name}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  if (name === "harita") showMap(); else hideMap();
  if (name === "gecmis") showHistory();
}

async function search(text) {
  running?.abort(); // Yeni arama eskisini durdurur.
  const control = running = new AbortController();
  const output = $("search-output");
  $("target").value = text;
  location.hash = "ara";
  output.replaceChildren();
  document.body.classList.add("scanning");
  let view;
  try {
    await scan(text, event => {
      if (control.signal.aborted) return;
      if (event.event === "start") view = createResults(output, event.target, event.modules, search);
      if (event.event === "result") view.add(event.result);
      if (event.event === "done") view.finish(event.diff);
    }, control.signal);
  } catch (error) {
    if (!control.signal.aborted) output.prepend(el("p", { className: "error" }, error.message));
  } finally {
    if (running === control) document.body.classList.remove("scanning");
  }
}

async function openScan(id) {
  try {
    const item = await getJson(`/api/history/${id}`);
    running?.abort();
    document.body.classList.remove("scanning");
    const view = createResults($("search-output"), item.target, item.results, search);
    item.results.forEach(view.add);
    view.finish(item.diff);
    $("target").value = (item.target.kind === "username" ? "@" : "") + item.target.value;
    location.hash = "ara";
  } catch (error) {
    $("history-output").prepend(el("p", { className: "error" }, error.message));
  }
}

async function showHistory() {
  const output = $("history-output");
  try {
    const items = await getJson("/api/history");
    if (!items.length) return output.replaceChildren(el("p", {}, "Henüz tarama yok. ", el("a", { href: "#ara" }, "İlk taramayı yap")));
    const remove = async path => {
      try { await api(path, { method: "DELETE" }); showHistory(); }
      catch (error) { output.prepend(el("p", { className: "error" }, error.message)); }
    };
    output.replaceChildren(
      el("div", { className: "toolbar" }, el("button", { className: "quiet", type: "button", onclick: () => confirm("Bütün geçmiş kalıcı olarak silinsin mi?") && remove("/api/history") }, "Tümünü sil")),
      ...items.map(i => el("div", { className: "history-row" },
        el("strong", {}, i.value), el("span", { className: "muted" }, KINDS[i.kind]), el("span", { className: "muted count" }, `${i.count} bulgu, ${formatDate(i.created)}`),
        el("button", { className: "quiet", type: "button", "aria-label": `${i.value} taramasını aç`, onclick: () => openScan(i.id) }, "Aç"),
        el("button", { className: "quiet", type: "button", "aria-label": `${i.value} taramasını sil`, onclick: () => remove(`/api/history/${i.id}`) }, "Sil"))));
  } catch (error) {
    output.replaceChildren(el("p", { className: "error" }, error.message));
  }
}

// Göz bebeği imleci izler.
addEventListener("pointermove", event => {
  const box = $("eye").getBoundingClientRect();
  if (!box.width || document.body.classList.contains("scanning")) return;
  const dx = event.clientX - box.x - box.width / 2, dy = event.clientY - box.y - box.height / 2;
  const reach = 22 * Math.min(1, Math.hypot(dx, dy) / 260), angle = Math.atan2(dy, dx);
  $("pupil").style.transform = `translate(${Math.cos(angle) * reach}px, ${Math.sin(angle) * reach}px)`;
});

$("search-form").addEventListener("submit", event => { event.preventDefault(); search($("target").value); });
$("scan-me").addEventListener("click", async () => {
  const button = $("scan-me");
  button.disabled = true;
  const previous = button.textContent;
  button.textContent = "Genel IP alınıyor…";
  try {
    const { ip } = await getJson("/api/myip");
    search(ip);
  } catch (error) {
    $("search-output").replaceChildren(el("p", { className: "error" }, error.message));
  } finally {
    button.disabled = false;
    button.textContent = previous;
  }
});
addEventListener("hashchange", showView);
initFootprint();
showView();
