// Canlı harita: uçak, uydu, gemi ve herkese açık kameralar.
import { $, el, getJson } from "./ui.js";

const SHAPES = { // Birim çizimler, kuzeye bakar.
  plane: [[0, -1], [.18, -.3], [1, .25], [1, .45], [.18, .2], [.14, .7], [.42, .95], [-.42, .95], [-.14, .7], [-.18, .2], [-1, .45], [-1, .25], [-.18, -.3]],
  ship: [[0, -1], [.45, -.35], [.45, .9], [-.45, .9], [-.45, -.35]],
  diamond: [[0, -1], [.8, 0], [0, 1], [-.8, 0]],
  square: [[-.75, -.75], [.75, -.75], [.75, .75], [-.75, .75]],
};

const number = (value, unit) => value === null || value === undefined ? null : `${value.toLocaleString("tr-TR")} ${unit}`;

const LAYERS = [
  {
    key: "aircraft", title: "Uçaklar", color: "#e0561b", shape: "plane", size: 9, on: true, unit: "uçak",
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
    key: "cameras", title: "Açık kameralar", color: "#c2185b", shape: "square", size: 5, on: false, unit: "kamera", note: "Kurumların yayınladığı yol kameraları",
    places: { "Londra": [51.507, -.12, 11], "Finlandiya": [62.5, 26, 6] }, url: () => "/api/live/cameras",
    details: p => [["Kaynak", p.owner]],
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
  for (const src of item.images || []) box.append(el("img", { src: `${src}?t=${Math.floor(Date.now() / 60000)}`, alt: `${item.name} kamerası` }));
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
      marker = new layer.Marker([item.lat, item.lon], { renderer, radius: layer.size, shape: SHAPES[layer.shape], color: "#fff", weight: 1, fillColor: layer.color, fillOpacity: 1 });
      marker.bindPopup(() => popup(layer, marker.item), { maxWidth: 300, minWidth: 200, maxHeight: 400, autoPan: !["satellites"].includes(layer.key) });
      if (layer.key === "satellites") marker.on("click", () => showTrack(item.id));
      marker.addTo(layer.group);
      layer.markers.set(item.id, marker);
    }
    marker.item = item;
    marker.options.heading = item.heading;
    marker.setLatLng([item.lat, item.lon]);
  }
  for (const [id, marker] of layer.markers) if (!seen.has(id) && !marker.isPopupOpen()) {
    marker.remove();
    layer.group.removeLayer(marker);
    layer.markers.delete(id);
  }
}

async function refresh(layer) {
  clearTimeout(layer.timer);
  if (!active || !layer.on) return;
  const turn = layer.turn = (layer.turn || 0) + 1;
  let wait = 30;
  try {
    const b = map.getBounds(), limit = (v, max) => Math.max(-max, Math.min(max, v)).toFixed(3);
    const data = await getJson(layer.url({ south: limit(b.getSouth(), 90), west: limit(b.getWest(), 180), north: limit(b.getNorth(), 90), east: limit(b.getEast(), 180) }));
    if (turn !== layer.turn || !layer.on) return; // Bu arada harita kaydı, eski yanıtı çizme.
    draw(layer, data.items);
    layer.status.textContent = [`${data.items.length.toLocaleString("tr-TR")} ${layer.unit}`, layer.note, `Kaynak: ${data.source}`].filter(Boolean).join(". ");
    wait = data.refresh;
  } catch (error) {
    if (turn !== layer.turn) return;
    layer.status.textContent = error.message;
  }
  clearTimeout(layer.timer);
  if (active && layer.on) layer.timer = setTimeout(() => refresh(layer), wait * 1000);
}

function clear(layer) {
  layer.group.clearLayers();
  layer.markers.clear();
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
    for (const layer of LAYERS) Object.assign(layer, { Marker: Shape, markers: new Map(), group: L.layerGroup().addTo(map) });
    $("layers").append(...LAYERS.map(panel));
    let moved;
    map.on("moveend", () => { clearTimeout(moved); moved = setTimeout(() => refresh(LAYERS[0]), 400); });
  }
  map.invalidateSize();
  LAYERS.forEach(refresh);
}

export function hideMap() {
  active = false;
  LAYERS.forEach(layer => clearTimeout(layer.timer));
}
