"""RDAP: WHOIS'in JSON döndüren modern karşılığı."""

import ipaddress

from goren.core import Finding, ModuleError, module

RDAP_URL = "https://rdap.org"  # Sorguyu yetkili kayıt kurumuna yönlendirir.


def _entity_name(entity: dict) -> str:
    """vCard içindeki 'fn' (görünen ad) alanını bulur."""
    for item in (entity.get("vcardArray") or [None, []])[1]:
        if item[0] == "fn" and item[3]:
            return str(item[3])
    return entity.get("handle") or ""


def parse_rdap(data: dict) -> list[Finding]:
    findings = []
    for key, label in [
        ("ldhName", "Domain"),
        ("name", "Ağ adı"),
        ("startAddress", "Blok başlangıcı"),
        ("endAddress", "Blok sonu"),
        ("country", "Ülke"),
    ]:
        if data.get(key):
            findings.append(Finding(label, str(data[key])))
    for entity in data.get("entities", []):
        if name := _entity_name(entity):
            findings.append(Finding("Kurum/kişi", name, ", ".join(entity.get("roles", []))))
    for event in data.get("events", []):
        if event.get("eventAction") == "last update of RDAP database":
            continue  # Hedefle ilgisiz ve her taramada değişir.
        findings.append(Finding("Tarih", event.get("eventDate", ""), event.get("eventAction", "")))
    for server in data.get("nameservers", []):
        findings.append(Finding("Ad sunucusu", server.get("ldhName", "")))
    for status in data.get("status", []):
        findings.append(Finding("Durum", status))
    return findings


@module("rdap", "Kayıt bilgisi (RDAP/WHOIS)", {"domain", "ip"})
async def rdap(target, client):
    if target.kind == "ip":
        if not ipaddress.ip_address(target.value).is_global:
            raise ModuleError("Bu IP internete açık değil (özel/ayrılmış), kaydı yok")
        candidates = [target.value]
    else:
        # www.example.com kayıtlı bir domain değildir; example.com'a kadar yukarı çık.
        labels = target.value.split(".")
        candidates = [".".join(labels[i:]) for i in range(len(labels) - 1)]

    for name in candidates:
        response = await client.get(f"{RDAP_URL}/{target.kind}/{name}")
        if response.status_code == 404:
            continue
        response.raise_for_status()
        return parse_rdap(response.json())
    raise ModuleError("Kayıt bulunamadı ya da bu uzantı RDAP desteklemiyor")
