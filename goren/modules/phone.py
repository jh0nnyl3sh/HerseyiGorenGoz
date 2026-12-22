"""Telefon numarası bilgisi. Tamamen çevrimdışı çalışır, numara hiçbir yere gönderilmez."""

from urllib.parse import quote_plus

import phonenumbers
from phonenumbers import PhoneNumberFormat, PhoneNumberType, carrier, geocoder, timezone

from goren.core import Finding, module

TYPES = {
    PhoneNumberType.MOBILE: "Cep telefonu",
    PhoneNumberType.FIXED_LINE: "Sabit hat",
    PhoneNumberType.FIXED_LINE_OR_MOBILE: "Sabit hat veya cep telefonu",
    PhoneNumberType.TOLL_FREE: "Ücretsiz hat",
    PhoneNumberType.PREMIUM_RATE: "Yüksek ücretli hat",
    PhoneNumberType.VOIP: "İnternet telefonu (VoIP)",
    PhoneNumberType.UAN: "Kurumsal numara",
}


@module("phone", "Telefon numarası", {"phone"})
async def phone(target, client):
    number = phonenumbers.parse(target.value)
    national = phonenumbers.format_number(number, PhoneNumberFormat.NATIONAL)
    findings = [
        Finding("Uluslararası", phonenumbers.format_number(number, PhoneNumberFormat.INTERNATIONAL)),
        Finding("Ulusal", national),
        Finding("Hat türü", TYPES.get(phonenumbers.number_type(number), "Bilinmiyor")),
    ]
    if country := geocoder.country_name_for_number(number, "tr"):
        findings.append(Finding("Ülke", country))
    region = geocoder.description_for_number(number, "tr")
    if region and region != country:
        findings.append(Finding("Bölge", region))
    if operator := carrier.name_for_number(number, "tr"):
        findings.append(Finding("İlk operatör", operator, "Numara taşındıysa güncel operatör farklıdır"))
    findings.append(Finding("Saat dilimi", ", ".join(timezone.time_zones_for_number(number))))
    query = quote_plus(f'"{target.value}" OR "{national}"')
    url = f"https://duckduckgo.com/?q={query}"
    findings.append(Finding("Web'de ara", url, "Numara açık bir sayfada geçiyor mu?", "check", url))
    return findings
