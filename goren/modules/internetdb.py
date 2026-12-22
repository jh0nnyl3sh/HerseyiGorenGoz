"""Shodan InternetDB: IP'nin bilinen açık portları ve zafiyetleri.

Hedefe bağlanmaz, Shodan'ın daha önce yaptığı taramaların sonucunu okur.
"""

import ipaddress

from goren.core import Finding, ModuleError, module


# Kameraların sık kullandığı portlar ve üretici adları. Kendi IP'ni tarayınca
# kameranın internete açık olup olmadığını görmek için.
CAMERA_PORTS = {
    554: "RTSP video akışı", 8554: "RTSP video akışı", 37777: "Dahua kamera",
    34567: "XMeye/DVR", 8000: "kamera arayüzü", 88: "Hikvision kamera", 10554: "RTSP",
}
CAMERA_WORDS = ("hikvision", "dahua", "axis", "foscam", "reolink", "uniview", "vivotek",
                "mobotix", "webcam", "ipcam", "camera", "nvr", "dvr", "rtsp", "gstreamer")  # fmt: skip


def camera_warning(data: dict) -> Finding | None:
    ports = sorted(set(data.get("ports", [])) & CAMERA_PORTS.keys())
    software = sorted({w for c in data.get("cpes", []) for w in CAMERA_WORDS if w in c.lower()})
    tags = [t for t in data.get("tags", []) if any(w in t.lower() for w in CAMERA_WORDS)]
    if not (ports or software or tags):
        return None
    reasons = []
    if ports:
        reasons.append("açık port: " + ", ".join(f"{p} ({CAMERA_PORTS[p]})" for p in ports))
    if software:
        reasons.append("yazılım: " + ", ".join(software))
    if tags:
        reasons.append("etiket: " + ", ".join(tags))
    detail = (
        "Belirtiler — " + "; ".join(reasons) + ". Kamera ya da kayıt cihazın internete açık "
        "olabilir. Yönlendiricinde bu portların yönlendirmesini kapat, varsayılan parolayı "
        "değiştir ve cihaz yazılımını güncelle."
    )
    return Finding("Kamera açık olabilir", "Bu IP'de kamera belirtileri var", detail, "breach")


def parse_internetdb(data: dict) -> list[Finding]:
    findings = [f] if (f := camera_warning(data)) else []
    findings += [Finding("Açık port", str(p)) for p in data.get("ports", [])]
    for cve in sorted(data.get("vulns", [])):
        url = f"https://nvd.nist.gov/vuln/detail/{cve}"
        detail = "Sürüm bilgisinden tahmin, doğrulanmamış"
        findings.append(Finding("Olası zafiyet", cve, detail, "warn", url))
    findings += [Finding("Host adı", h, pivot=h) for h in data.get("hostnames", [])]
    findings += [Finding("Yazılım", c) for c in data.get("cpes", [])]
    findings += [Finding("Etiket", t) for t in data.get("tags", [])]
    return findings


@module("internetdb", "Açık portlar (Shodan InternetDB)", {"ip"})
async def internetdb(target, client):
    if not ipaddress.ip_address(target.value).is_global:
        raise ModuleError("Bu IP internete açık değil (özel/ayrılmış)")
    response = await client.get(f"https://internetdb.shodan.io/{target.value}")
    if response.status_code == 404:
        return []
    response.raise_for_status()
    return parse_internetdb(response.json())
