"""Shodan InternetDB: IP'nin bilinen açık portları ve zafiyetleri.

Hedefe bağlanmaz, Shodan'ın daha önce yaptığı taramaların sonucunu okur.
"""

import ipaddress

from goren.core import Finding, ModuleError, module


def parse_internetdb(data: dict) -> list[Finding]:
    findings = [Finding("Açık port", str(p)) for p in data.get("ports", [])]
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
