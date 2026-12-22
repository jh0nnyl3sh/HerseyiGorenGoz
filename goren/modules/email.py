"""E-posta: bilinen sızıntılar, Gravatar profili ve posta sunucusu."""

import hashlib

from goren.core import Finding, module
from goren.modules.dns_records import query

DATA_NAMES = {
    "Email addresses": "E-posta", "Passwords": "Parola", "Names": "Ad", "Usernames": "Kullanıcı adı",
    "Phone numbers": "Telefon", "Physical addresses": "Adres", "Dates of birth": "Doğum tarihi",
    "IP addresses": "IP adresi", "Genders": "Cinsiyet", "Geographic locations": "Konum",
    "Social media profiles": "Sosyal medya", "Job titles": "Unvan", "Employers": "İşveren",
    "Password hints": "Parola ipucu", "Purchases": "Satın almalar",
}  # fmt: skip
PASSWORD_RISK = {
    "plaintext": "parolalar düz metin",
    "easytocrack": "parolalar kolay kırılır",
    "hardtocrack": "parolalar zor kırılır",
    "stronghash": "parolalar zor kırılır",
}


def parse_breaches(data: dict) -> list[Finding]:
    breaches = (data.get("ExposedBreaches") or {}).get("breaches_details") or []
    findings = []
    for b in sorted(breaches, key=lambda b: str(b.get("xposed_date")), reverse=True):
        leaked = [x.strip() for x in (b.get("xposed_data") or "").split(";") if x.strip()]
        detail = "Sızan: " + ", ".join(DATA_NAMES.get(x, x) for x in leaked)
        risk = PASSWORD_RISK.get(str(b.get("password_risk")).lower())
        if risk and "Passwords" in leaked:
            detail += f" ({risk})"
        name = f"{b.get('breach')} ({b.get('xposed_date')})"
        findings.append(Finding("Sızıntı", name, detail, "breach", domain=b.get("domain") or ""))
    return findings


@module("breaches", "Veri sızıntıları (XposedOrNot)", {"email"})
async def breaches(target, client):
    response = await client.get(
        "https://api.xposedornot.com/v1/breach-analytics", params={"email": target.value}
    )
    if response.status_code == 404:
        return []
    response.raise_for_status()
    return parse_breaches(response.json())


@module("gravatar", "Gravatar profili", {"email"})
async def gravatar(target, client):
    digest = hashlib.sha256(target.value.encode()).hexdigest()
    response = await client.get(f"https://api.gravatar.com/v3/profiles/{digest}")
    if response.status_code == 404:
        return []
    response.raise_for_status()
    data = response.json()
    url = data.get("profile_url") or ""
    findings = [Finding("Gravatar", url, "Herkese açık profil", "found", url, "gravatar.com")]
    for key, label in [("display_name", "Ad"), ("location", "Konum"), ("description", "Hakkında")]:
        if data.get(key):
            findings.append(Finding(label, str(data[key])))
    for account in data.get("verified_accounts") or []:
        link = account.get("url") or ""
        findings.append(Finding(account.get("service_label") or "Hesap", link, "", "found", link))
    return findings


@module("email_domain", "Posta sunucusu", {"email"})
async def email_domain(target, client):
    domain = target.value.rpartition("@")[2]
    # "0 ." kaydı "bu domain e-posta kabul etmiyor" demektir (RFC 7505).
    servers = [s for s in await query(domain, "MX") if not s.endswith(" .")]
    findings = [Finding("Domain", domain, pivot=domain)]
    findings += [Finding("MX", s, pivot=s.split()[-1].rstrip(".")) for s in sorted(servers)]
    if not servers:
        text = "Posta sunucusu yok, adres büyük ihtimalle e-posta alamıyor"
        findings.append(Finding("Uyarı", text, status="warn"))
    return findings
