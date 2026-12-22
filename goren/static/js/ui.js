// Ortak yardımcılar.
//
// Sonuçlar dış kaynaklardan gelir ve güvenilmezdir (ör. bir TXT kaydına <script>
// yazılabilir). Bu yüzden hiçbir yerde innerHTML kullanılmaz, metinler hep
// textContent benzeri yollarla eklenir.

export const $ = id => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter(child => child !== null && child !== undefined && child !== ""));
  return node;
}

// Yalnızca http(s) adresleri bağlantı olur; "javascript:" gibi adresler düz metin kalır.
export function link(url, text = url) {
  if (!/^https?:\/\//i.test(url)) return document.createTextNode(text);
  return el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text);
}

export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Sunucuya ulaşılamıyor. PowerShell penceresi hâlâ açık mı?");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Hata: HTTP ${response.status}`);
  }
  return response;
}

export const getJson = async (path, options) => (await api(path, options)).json();
export const postJson = (path, data, options = {}) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), ...options });

// Taramayı başlatır, sunucudan gelen her satırı onEvent'e verir.
export async function scan(target, onEvent, signal) {
  const response = await postJson("/api/scan", { target }, { signal });
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "", last;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) onEvent(last = JSON.parse(line));
  }
  if (last?.event !== "done") throw new Error("Tarama yarıda kesildi");
  return last;
}

// localStorage'da tutulan işaretler (tamamlanan adımlar).
export const marks = {
  all: () => { try { return JSON.parse(localStorage.getItem("done")) || {}; } catch { return {}; } },
  has: key => Boolean(marks.all()[key]),
  set(key, on) {
    const all = marks.all();
    if (on) all[key] = 1; else delete all[key];
    localStorage.setItem("done", JSON.stringify(all));
  },
};

export const formatDate = iso => new Date(iso).toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
export const KINDS = { domain: "Domain", ip: "IP", username: "Kullanıcı adı", email: "E-posta", phone: "Telefon", name: "Ad soyad" };
