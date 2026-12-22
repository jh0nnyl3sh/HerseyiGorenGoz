"""Certificate Transparency kayıtlarından alt alan adı bulma.

Her TLS sertifikası herkese açık kayıtlara yazılır. Bu yüzden alt alan adlarını
hedefe tek bir paket göndermeden, pasif olarak öğrenebiliriz. Kaynaklar sık sık
kesintiye uğradığı için iki bağımsız kaynak kullanıyoruz.
"""

import asyncio

from goren.core import Finding, module

CERTSPOTTER_MAX_PAGES = 5  # Anahtarsız kullanım limitini tüketmemek için.


def clean_names(names, domain: str) -> list[Finding]:
    """Yıldızları ve tekrarları atar, yalnızca hedefin alt alan adlarını bırakır."""
    cleaned = {name.strip().lower().removeprefix("*.") for name in names}
    return [Finding("Alt alan adı", n, pivot=n) for n in sorted(cleaned) if n.endswith("." + domain)]


@module("crtsh", "Alt alan adları (crt.sh)", {"domain"})
async def crtsh(target, client):
    # crt.sh yoğunken geçici 5xx, bazen de 404 döndürür, bu yüzden tekrar dene.
    for attempt in range(3):
        response = await client.get(
            "https://crt.sh/", params={"q": f"%.{target.value}", "output": "json"}
        )
        if response.status_code != 404 and response.status_code < 500:
            break
        if attempt < 2:
            await asyncio.sleep(2 * (attempt + 1))
    response.raise_for_status()
    names = [n for row in response.json() for n in row.get("name_value", "").splitlines()]
    return clean_names(names, target.value)


@module("certspotter", "Alt alan adları (Cert Spotter)", {"domain"})
async def certspotter(target, client):
    params = {"domain": target.value, "include_subdomains": "true", "expand": "dns_names"}
    names, warning = [], []
    for page in range(CERTSPOTTER_MAX_PAGES):
        response = await client.get("https://api.certspotter.com/v1/issuances", params=params)
        if page > 0 and response.status_code == 429:
            warning = [Finding("Uyarı", "İstek limiti doldu, liste eksik olabilir", status="warn")]
            break
        response.raise_for_status()
        rows = response.json()
        if not rows:
            break
        names += [n for row in rows for n in row["dns_names"]]
        params["after"] = rows[-1]["id"]  # Sonraki sayfa buradan devam eder.
    else:
        text = f"İlk {CERTSPOTTER_MAX_PAGES} sayfa alındı, liste eksik olabilir"
        warning = [Finding("Uyarı", text, status="warn")]
    return clean_names(names, target.value) + warning
