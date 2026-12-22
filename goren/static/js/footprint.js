// Dijital ayak izi: silme planı, parola kontrolü, rehber, dilekçe ve kontrol listesi.
import { $, el, link, scan, getJson, postJson, marks } from "./ui.js";

const DIFFICULTY = { easy: "Kolay", medium: "Orta", hard: "Zor, destekle yazışmak gerekebilir", limited: "Yalnızca bazı ülkelerde mümkün", impossible: "Silinemiyor" };
const CHECKLIST = [
  ["Sızan parolaları kullandığın her yerde değiştir, her siteye ayrı parola ver (parola yöneticisi işini kolaylaştırır)."],
  ["E-posta ve sosyal medya hesaplarında iki adımlı doğrulamayı aç."],
  ["Google aramada çıkan telefon, adres ve e-postanın kaldırılmasını iste.", "https://myactivity.google.com/results-about-you"],
  ["Silinmiş ama Google'da hâlâ görünen sayfaları bildir.", "https://search.google.com/search-console/remove-outdated-content"],
  ["E-postanı Have I Been Pwned'ın herkese açık aramasından çıkar.", "https://haveibeenpwned.com/OptOut"],
  ["Adına açılmış mobil hatları e-Devlet'ten kontrol et.", "https://www.turkiye.gov.tr/mobil-hat-sorgulama"],
  ["Ticari ileti izinlerini İYS üzerinden kapat.", "https://vatandas.iys.org.tr"],
  ["Eski fotoğraf, yorum ve gönderilerini hesapları kapatmadan önce sil."],
];

function guideInfo(guide) {
  return [
    el("p", {}, `Silme: ${DIFFICULTY[guide.difficulty] || guide.difficulty}. ${guide.notes}`),
    el("div", { className: "actions" }, link(guide.url, "Silme sayfasını aç"), guide.email ? el("span", {}, `E-posta: ${guide.email}`) : null),
  ];
}

function renderPlan(container, plan, manual) {
  const progress = el("progress", { max: plan.length || 1 });
  const counter = el("p", { className: "muted" });
  const update = () => {
    progress.value = plan.filter(s => marks.has(`step:${s.name}`)).length;
    counter.textContent = `${progress.value} / ${plan.length} adım tamamlandı`;
  };
  container.replaceChildren(el("h2", {}, "Silme planın"));
  if (!plan.length) container.append(el("p", {}, "Silinecek bir hesap ya da sızıntı bulunamadı."));
  else container.append(progress, counter, el("p", { className: "muted" }, "Sızıntıda geçmek hesabın hâlâ açık olduğunu, aynı kullanıcı adı da hesabın sana ait olduğunu kanıtlamaz. Silmeden önce kontrol et."));
  let label;
  for (const step of plan) {
    if (step.label !== label) container.append(el("h3", { className: "group" }, label = step.label, step.priority === 3 ? ": parolan sızmış" : ""));
    const key = `step:${step.name}`;
    const box = el("input", { type: "checkbox", checked: marks.has(key), "aria-label": `${step.name} tamamlandı`, onchange: () => {
      marks.set(key, box.checked);
      node.classList.toggle("done", box.checked);
      update();
    } });
    const letter = el("button", { className: "quiet", type: "button", onclick: () => {
      const form = $("letter-form");
      form.elements.company.value = step.name;
      form.scrollIntoView();
      form.elements.name.focus();
    } }, "Dilekçe hazırla");
    const node = el("div", { className: `step ${box.checked ? "done" : ""}` }, box,
      el("div", {}, el("h3", {}, step.name), ...step.reasons.map(r => el("p", {}, r)),
        ...(step.guide ? guideInfo(step.guide) : [el("p", { className: "muted" }, "Silme rehberi yok. Hesap ayarlarına bak ya da dilekçe gönder."), link(`https://${step.domain}`, step.domain), " "]), letter));
    container.append(node);
  }
  if (manual.length) container.append(el("details", {}, el("summary", {}, `Otomatik doğrulanamayan, senin bakman gerekenler (${manual.length})`),
    ...manual.map(f => el("p", {}, `${f.type}: `, link(f.url)))));
  update();
}

async function buildPlan(event) {
  event.preventDefault();
  const form = event.target, output = $("footprint-output"), button = form.querySelector("button");
  const split = name => form.elements[name].value.split(/[\s,;]+/).filter(Boolean);
  const targets = [...split("emails"), ...split("usernames").map(u => u.startsWith("@") ? u : `@${u}`)];
  if (!targets.length) return output.replaceChildren(el("p", { className: "error" }, "En az bir e-posta veya kullanıcı adı yaz."));
  button.disabled = true;
  output.replaceChildren();
  const ids = [], manual = [], errors = [];
  for (const target of targets) {
    output.replaceChildren(...errors, el("p", {}, `${target} taranıyor. Kullanıcı adları bir dakikaya yakın sürer.`), el("div", { className: "pending" }));
    try {
      const done = await scan(target, e => {
        if (e.event !== "result") return;
        manual.push(...e.result.findings.filter(f => f.status === "check"));
        if (e.result.error) errors.push(el("p", { className: "error" }, `${target}, ${e.result.description}: ${e.result.error}`));
      });
      ids.push(done.id);
    } catch (error) {
      errors.push(el("p", { className: "error" }, `${target}: ${error.message}`));
    }
  }
  try {
    const box = el("div");
    if (ids.length) renderPlan(box, await (await postJson("/api/plan", { scans: ids })).json(), manual);
    output.replaceChildren(...errors, box);
  } catch (error) {
    output.replaceChildren(el("p", { className: "error" }, error.message));
  } finally {
    button.disabled = false;
  }
}

async function checkPassword(event) {
  event.preventDefault();
  const input = $("password"), result = $("password-result");
  result.className = "";
  result.textContent = "Kontrol ediliyor";
  try {
    const digest = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(input.value));
    const hash = [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, "0")).join("").toUpperCase();
    // k-anonimlik: servis yalnızca ilk 5 karakteri görür, eşleştirmeyi tarayıcı yapar.
    const response = await fetch(`https://api.pwnedpasswords.com/range/${hash.slice(0, 5)}`, { headers: { "Add-Padding": "true" } });
    if (!response.ok) throw new Error();
    const hit = (await response.text()).split("\n").map(l => l.trim().split(":")).find(([suffix]) => suffix === hash.slice(5));
    const count = Number(hit?.[1] || 0);
    result.className = count ? "error" : "good";
    result.textContent = count ? `Bu parola sızıntılarda ${count.toLocaleString("tr-TR")} kez geçiyor. Kullandığın her yerde değiştir.` : "Bilinen sızıntılarda geçmiyor. Yine de her sitede farklı parola kullan.";
    input.value = "";
  } catch {
    result.className = "error";
    result.textContent = "Kontrol servisine ulaşılamadı, biraz sonra yeniden dene.";
  }
}

async function searchGuide(event) {
  event.preventDefault();
  const output = $("guide-output");
  try {
    const sites = await getJson("/api/guide?" + new URLSearchParams({ q: $("guide-query").value }));
    output.replaceChildren(...sites.map(s => el("div", { className: "step" }, el("span"), el("div", {}, el("h3", {}, s.name), ...guideInfo(s)))));
    if (!sites.length) output.append(el("p", {}, "Bu site rehberde yok. Aşağıdan silme dilekçesi hazırlayabilirsin."));
  } catch (error) {
    output.replaceChildren(el("p", { className: "error" }, error.message));
  }
}

function letterText({ company, name, email, law }) {
  const date = new Date().toLocaleDateString(law === "kvkk" ? "tr-TR" : "en-GB");
  if (law === "gdpr") return `Date: ${date}
To: ${company}, Data Protection Officer
Subject: Request for erasure under Article 17 GDPR

I am the data subject for the account and personal data linked to ${email}.

Under Article 17 of the General Data Protection Regulation, I request that you:

1. erase all personal data you hold about me, including any account linked to the address above,
2. inform every recipient to whom you have disclosed my data of this erasure (Article 19),
3. confirm in writing once the erasure is complete.

If you previously relied on my consent, I withdraw it. If you must keep some of the data by law, please tell me which data, on what legal basis, and for how long.

Please reply within one month of receipt, as required by Article 12(3).

${name}
${email}`;
  return `Tarih: ${date}
Kime: ${company} (veri sorumlusu)
Konu: KVKK madde 11 kapsamında kişisel verilerimin silinmesi talebi

${email} adresiyle ilişkili hesabın ve kişisel verilerin sahibiyim.

6698 sayılı Kişisel Verilerin Korunması Kanunu'nun 7. ve 11. maddeleri uyarınca:

1. hakkımda hangi kişisel verileri, hangi amaçla işlediğinizi bildirmenizi,
2. hesabımın ve kişisel verilerimin silinmesini veya yok edilmesini,
3. verilerimin aktarıldığı üçüncü kişilere bu işlemin bildirilmesini,
4. sonucun tarafıma yazılı olarak iletilmesini talep ediyorum.

Daha önce verdiğim açık rızayı geri alıyorum. Kanunen saklamanız gereken veriler varsa hangileri olduğunu, hukuki sebebini ve saklama süresini belirtmenizi rica ederim.

Kanun'un 13. maddesi gereği talebimi en geç otuz gün içinde sonuçlandırmanızı, aksi hâlde Kişisel Verileri Koruma Kurulu'na şikâyet hakkımı kullanacağımı bildiririm.

${name}
${email}`;
}

function makeLetter(event) {
  event.preventDefault();
  const text = el("textarea", { value: letterText(Object.fromEntries(new FormData(event.target))), "aria-label": "Dilekçe metni" });
  const copy = el("button", { type: "button", onclick: async () => {
    try { await navigator.clipboard.writeText(text.value); copy.textContent = "Kopyalandı"; }
    catch { text.select(); copy.textContent = "Ctrl+C ile kopyala"; }
  } }, "Metni kopyala");
  $("letter-output").replaceChildren(text, copy, el("p", { className: "hint" },
    "Gönderim adresini şirketin gizlilik ya da KVKK aydınlatma sayfasında bulabilirsin. Yanıt gelmezse ", link("https://sikayet.kvkk.gov.tr", "Kurul'a şikâyet edebilirsin"), ". Bu metin genel bir şablondur, hukuki danışmanlık değildir."));
}

export function initFootprint() {
  $("footprint-form").addEventListener("submit", buildPlan);
  $("password-form").addEventListener("submit", checkPassword);
  $("guide-form").addEventListener("submit", searchGuide);
  $("letter-form").addEventListener("submit", makeLetter);
  $("checklist").append(...CHECKLIST.map(([text, url], i) => {
    const key = `check:${i}`;
    const box = el("input", { type: "checkbox", checked: marks.has(key), onchange: () => marks.set(key, box.checked) });
    return el("li", {}, el("label", {}, box, el("span", {}, text, " ", url ? link(url, "Aç") : "")));
  }));
}
