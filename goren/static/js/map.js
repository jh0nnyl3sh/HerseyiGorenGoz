// Canlı harita: uçak, uydu, gemi ve herkese açık kameralar.
import { $, el, link, getJson } from "./ui.js";

const SHAPES = { // Birim çizimler, kuzeye bakar.
  plane: [[0, -1], [.18, -.3], [1, .25], [1, .45], [.18, .2], [.14, .7], [.42, .95], [-.42, .95], [-.14, .7], [-.18, .2], [-1, .45], [-1, .25], [-.18, -.3]],
  ship: [[0, -1], [.45, -.35], [.45, .9], [-.45, .9], [-.45, -.35]],
  diamond: [[0, -1], [.8, 0], [0, 1], [-.8, 0]],
  square: [[-.75, -.75], [.75, -.75], [.75, .75], [-.75, .75]],
  circle: Array.from({ length: 16 }, (_, i) => [Math.sin(i / 16 * 2 * Math.PI), -Math.cos(i / 16 * 2 * Math.PI)]),
};

const when = t => t ? new Date(t).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : null;
const number = (value, unit) => value === null || value === undefined ? null : `${value.toLocaleString("tr-TR")} ${unit}`;

const LAYERS = [
  {
    key: "aircraft", title: "Uçaklar", color: "#e0561b", shape: "plane", size: 9, on: true, unit: "uçak", bounded: true,
    url: bounds => "/api/live/aircraft?" + new URLSearchParams(bounds),
    details: p => [["Kayıt", p.registration], ["Tip", p.aircraft], ["Ülke", p.country], ["İrtifa", p.altitude_m === 0 ? "Yerde" : number(p.altitude_m, "m")], ["Hız", number(p.speed_kmh, "km/sa")]],
  },
  {
    key: "satellites", title: "Uydular", color: "#7a3fd1", shape: "diamond", size: 7, on: true, unit: "uydu",
    groups: { stations: "Uzay istasyonları", visual: "En parlak uydular", weather: "Hava durumu", "gps-ops": "GPS", galileo: "Galileo", science: "Bilim" },
    url: () => `/api/live/satellites?group=${group}`,
    details: p => [["NORAD no", String(p.id)], ["Yükseklik", number(p.altitude_km, "km")], ["Hız", number(p.speed_kmh, "km/sa")]],
  },
  {
    key: "ships", title: "Gemiler", color: "#0b7a75", shape: "ship", size: 7, on: false, unit: "gemi", note: "Yalnızca Baltık Denizi",
    places: { "Baltık'a git": [60, 23.5, 6] }, url: () => "/api/live/ships",
    details: p => [["Tür", p.type], ["Hedef", p.destination], ["Hız", number(p.speed_kn, "knot")], ["MMSI", String(p.id)]],
  },
  {
    key: "cameras", title: "Açık kameralar", color: "#c2185b", shape: "square", size: 5, on: false, unit: "nokta", note: "Dolu kareler görüntülü, içi boş kareler resmî yayın sayfasına bağlantı",
    places: { "Türkiye": [39.6, 33.5, 6], "Londra": [51.507, -.12, 11], "Finlandiya": [62.5, 26, 6], "İzlanda": [64.9, -18.7, 6], "Kanada": [52, -122, 5], "Hong Kong": [22.35, 114.13, 11], "Singapur": [1.35, 103.82, 11], "Yeni Zelanda": [-41, 173, 5] }, url: () => "/api/live/cameras",
    details: p => [["Bilgi", p.note], ["Kaynak", p.owner]],
  },
  {
    key: "windy", title: "Windy kameraları", color: "#b7791f", shape: "square", size: 5, on: false, unit: "kamera", bounded: true,
    note: "Dünya geneli, ücretsiz anahtar ister", places: { "Türkiye": [39.6, 33.5, 6] },
    url: bounds => "/api/live/windy?" + new URLSearchParams(bounds), details: () => [],
  },
  {
    key: "earthquakes", title: "Depremler", color: "#e3342f", shape: "circle", size: 6, on: false, unit: "deprem",
    note: "Son 24 saat (dünya ≥2.5, Türkiye tümü)", sizeFor: q => 3 + Math.max(0, q.mag || 0) * 2.3,
    places: { "Türkiye": [39, 35, 6], "Dünya": [20, 0, 3] }, url: () => "/api/live/earthquakes",
    details: q => [["Büyüklük", q.mag], ["Yer", q.place], ["Derinlik", number(q.depth_km, "km")], ["Zaman", when(q.time)], ["Kaynak", q.source]],
  },
  {
    key: "radar", title: "Yağış radarı", color: "#2b6cb0", tile: true, on: false,
    note: "Son 10 dakikanın yağışı", url: () => "/api/live/radar", details: () => [],
  },
];

let map, group = "stations", track, renderer, active = false;

const Marker = () => L.CircleMarker.extend({
  // Leaflet'in tuval çizicisi her işaret için bunu çağırır; daire yerine yönlü şekil çiziyoruz.
  _updatePath() {
    const canvas = this._renderer;
    if (!canvas._drawing || this._empty()) return;
    const ctx = canvas._ctx, { x, y } = this._point, size = this._radius;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate((this.options.heading || 0) * Math.PI / 180);
    ctx.beginPath();
    for (const [dx, dy] of this.options.shape) ctx.lineTo(dx * size, dy * size);
    ctx.closePath();
    canvas._fillStroke(ctx, this);
    ctx.restore();
  },
});

function popup(layer, item) {
  const box = el("div", {}, el("h3", {}, item.name));
  const list = el("dl");
  for (const [label, value] of layer.details(item)) if (value) list.append(el("dt", {}, label), el("dd", {}, value));
  box.append(list);
  if (item.url) box.append(el("p", {}, link(item.url, "Ayrıntı")));
  if (item.live) box.append(el("p", {}, link(item.live, "Canlı yayını izle")));
  const windy = layer.key === "windy";
  for (const src of item.images || []) {
    // Windy adreslerinde imzalı belirteç var, değiştirilemez. Diğerlerinde dakikada bir taze resim iste.
    const image = el("img", { src: windy ? src : `${src}?t=${Math.floor(Date.now() / 60000)}`, alt: `${item.name} kamerası` });
    image.addEventListener("error", () => image.replaceWith(el("p", { className: "muted" }, "Görüntü şu an alınamıyor.")));
    // Windy'nin koşulları: her resim kendi sayfasına bağlanmalı, büyütülmemeli, kaynak yazılmalı.
    if (windy) image.className = "natural";
    box.append(windy ? el("a", { href: item.page.startsWith("https://") ? item.page : "https://www.windy.com/webcams", target: "_blank", rel: "noopener" }, image) : image);
  }
  if (windy) box.append(el("p", { className: "muted" }, "Webcams provided by ", link("https://www.windy.com/", "windy.com"), " — ", link("https://www.windy.com/webcams/add", "add a webcam")));
  else if (item.page) box.append(el("p", {}, link(item.page, "Resmî sayfayı aç")));
  return box;
}

async function showTrack(id) {
  track?.remove();
  const points = await getJson(`/api/live/satellites/${group}/${id}/track`).catch(() => []);
  // 180. meridyeni geçince çizgiyi böl, yoksa haritayı boydan boya keser.
  const parts = [[]];
  points.forEach((p, i) => {
    if (i && Math.abs(p[1] - points[i - 1][1]) > 180) parts.push([]);
    parts.at(-1).push(p);
  });
  track = L.polyline(parts, { color: "#7a3fd1", weight: 2, dashArray: "6 5", interactive: false }).addTo(map);
}

function draw(layer, items) {
  const seen = new Set();
  for (const item of items) {
    seen.add(item.id);
    let marker = layer.markers.get(item.id);
    if (!marker) {
      marker = new layer.Marker([item.lat, item.lon], { renderer, radius: layer.sizeFor ? layer.sizeFor(item) : layer.size, shape: SHAPES[layer.shape], color: "#fff", weight: 1, fillColor: layer.color, fillOpacity: 1 });
      marker.bindPopup(() => popup(layer, marker.item), { maxWidth: 300, minWidth: 200, maxHeight: 400, autoPan: !["satellites"].includes(layer.key) });
      if (layer.key === "satellites") marker.on("click", () => showTrack(item.id));
      marker.addTo(layer.group);
      layer.markers.set(item.id, marker);
    }
    marker.item = item;
    marker.options.heading = item.heading;
    if (layer.sizeFor) marker.setRadius(layer.sizeFor(item));
    if (item.images && !item.images.length) Object.assign(marker.options, { color: layer.color, fillColor: "#fff", weight: 2 });
    marker.setLatLng([item.lat, item.lon]);
  }
  for (const [id, marker] of layer.markers) if (!seen.has(id) && !marker.isPopupOpen()) {
    marker.remove();
    layer.group.removeLayer(marker);
    layer.markers.delete(id);
  }
}

async function refreshTile(layer) {
  clearTimeout(layer.timer);
  if (!active || !layer.on) return;
  const turn = layer.turn = (layer.turn || 0) + 1;
  try {
    const data = await getJson(layer.url());
    if (turn !== layer.turn || !layer.on) return;
    layer.tileLayer?.remove();
    layer.tileLayer = L.tileLayer(data.url, { opacity: .6, maxZoom: 19, attribution: 'Yağış: <a href="https://www.rainviewer.com/">RainViewer</a>' }).addTo(map);
    layer.status.textContent = `${when(data.time)} · Kaynak: ${data.source}`;
    layer.timer = setTimeout(() => refreshTile(layer), data.refresh * 1000);
  } catch (error) {
    if (turn === layer.turn) layer.status.textContent = error.message;
  }
}

async function refresh(layer) {
  if (layer.tile) return refreshTile(layer);
  clearTimeout(layer.timer);
  if (!active || !layer.on) return;
  const turn = layer.turn = (layer.turn || 0) + 1;
  let wait = 30;
  try {
    const b = map.getBounds(), limit = (v, max) => Math.max(-max, Math.min(max, v)).toFixed(3);
    const data = await getJson(layer.url({ south: limit(b.getSouth(), 90), west: limit(b.getWest(), 180), north: limit(b.getNorth(), 90), east: limit(b.getEast(), 180) }));
    if (turn !== layer.turn || !layer.on) return; // Bu arada harita kaydı, eski yanıtı çizme.
    draw(layer, data.items);
    if (data.missing_key) {
      layer.status.replaceChildren("Anahtar yok. ", link("https://api.windy.com/keys", "Ücretsiz anahtar al"), ", proje klasöründeki .env dosyasına WINDY_API_KEY=anahtarın olarak yaz ve sunucuyu yeniden başlat.");
      return;
    }
    const failed = data.failed?.length ? `Şu an alınamayan: ${data.failed.join(", ")}` : "";
    layer.status.textContent = [`${data.items.length.toLocaleString("tr-TR")} ${layer.unit}`, layer.note, `Kaynak: ${data.source}`, failed].filter(Boolean).join(". ");
    wait = data.refresh;
  } catch (error) {
    if (turn !== layer.turn) return;
    layer.status.textContent = error.message;
  }
  clearTimeout(layer.timer);
  if (active && layer.on) layer.timer = setTimeout(() => refresh(layer), wait * 1000);
}

function clear(layer) {
  layer.tileLayer?.remove();
  layer.group?.clearLayers();
  layer.markers?.clear();
  if (layer.key === "satellites") track?.remove();
}

function panel(layer) {
  const box = el("input", { type: "checkbox", checked: layer.on, onchange: () => {
    layer.on = box.checked;
    if (layer.on) { layer.status.textContent = "Yükleniyor"; refresh(layer); }
    else { clearTimeout(layer.timer); clear(layer); layer.status.textContent = layer.note || "Kapalı"; }
  } });
  const swatch = el("span", { className: "swatch" });
  swatch.style.background = layer.color;
  layer.status = el("p", { role: "status" }, layer.on ? "Yükleniyor" : layer.note || "Kapalı");
  const extra = el("div", { className: "extra" });
  if (layer.groups) extra.append(el("select", { "aria-label": "Uydu grubu", onchange: e => { group = e.target.value; clear(layer); refresh(layer); } },
    ...Object.entries(layer.groups).map(([value, text]) => el("option", { value }, text))));
  for (const [text, [lat, lon, zoom]] of Object.entries(layer.places || {})) extra.append(el("button", { className: "quiet", type: "button", onclick: () => {
    map.setView([lat, lon], zoom);
    if (!box.checked) box.click();
  } }, text));
  return el("div", { className: "layer" }, el("label", {}, box, layer.title, swatch), layer.status, extra);
}

export function showMap() {
  active = true;
  if (!map) {
    map = L.map("map", { minZoom: 3, maxBounds: [[-88, -180], [88, 180]], maxBoundsViscosity: 1 }).setView([39, 33], 6);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, noWrap: true, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> katkıcıları' }).addTo(map);
    renderer = L.canvas({ padding: .3, tolerance: 4 });
    const Shape = Marker();
    for (const layer of LAYERS) Object.assign(layer, layer.tile ? {} : { Marker: Shape, markers: new Map(), group: L.layerGroup().addTo(map) });
    $("layers").append(...LAYERS.map(panel));
    let moved;
    map.on("moveend", () => { clearTimeout(moved); moved = setTimeout(() => LAYERS.filter(l => l.bounded).forEach(refresh), 400); });
  }
  map.invalidateSize();
  LAYERS.forEach(refresh);
}

export function hideMap() {
  active = false;
  LAYERS.forEach(layer => clearTimeout(layer.timer));
}
