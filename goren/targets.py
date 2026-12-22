"""Kullanıcının yazdığı metni doğrulanmış bir hedefe çevirir."""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import idna
import phonenumbers

USERNAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{1,39}")
EMAIL_LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
PHONE = re.compile(r"\+?[\d\s()-]{10,25}")
# Ad soyad: en az 2 harfli, 2–4 kelime. Rakam ve tek harfli kelimeleri almaz, böylece
# "a b" ya da telefon gibi girdiler ada benzemez.
_NAME_WORD = r"[^\W\d_](?:['.\-]?[^\W\d_])+"
NAME = re.compile(rf"{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,3}}")
DEFAULT_REGION = "TR"  # Ülke kodu yazılmayan telefonlar için.


@dataclass(frozen=True)
class Target:
    kind: str  # "domain", "ip", "username", "email", "phone" veya "name"
    value: str


def _domain(host: str, raw: str) -> str:
    try:
        # Türkçe karakterli alan adlarını DNS'in anladığı biçime (xn--...) çevirir.
        domain = idna.encode(host.rstrip("."), uts46=True).decode("ascii")
    except idna.IDNAError:
        raise ValueError(f"Geçersiz hedef: {raw!r}") from None
    if "." not in domain or domain.rsplit(".", 1)[1].isdigit():
        raise ValueError(f"Tanınmayan hedef: {raw!r}")
    return domain


def parse_target(raw: str) -> Target:
    """'https://Example.com/yol' -> domain, '8.8.8.8' -> ip, 'ahmet' -> username,
    'ahmet@example.com' -> email, '0532 123 45 67' -> phone

    Nokta içeren kullanıcı adları domain'e benzediği için başına @ ister.
    Geçersiz girdide ValueError fırlatır. Bu değer daha sonra URL'lerin içine
    yazıldığı için doğrulama burada, tek yerde yapılır.
    """
    text = raw.strip()
    try:
        return Target("ip", str(ipaddress.ip_address(text)))
    except ValueError:
        pass

    if text.startswith("@"):
        if USERNAME.fullmatch(text[1:]):
            return Target("username", text[1:])
        raise ValueError(f"Geçersiz kullanıcı adı: {raw!r}")

    if "@" in text and "/" not in text:
        local, _, host = text.lower().rpartition("@")
        if not EMAIL_LOCAL.fullmatch(local) or len(local) > 64:
            raise ValueError(f"Geçersiz e-posta adresi: {raw!r}")
        return Target("email", f"{local}@{_domain(host, raw)}")

    if PHONE.fullmatch(text):
        try:
            number = phonenumbers.parse(text, DEFAULT_REGION)
        except phonenumbers.NumberParseException:
            number = None
        if number is None or not phonenumbers.is_valid_number(number):
            raise ValueError(f"Geçersiz telefon numarası: {raw!r}")
        return Target(
            "phone", phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
        )

    if USERNAME.fullmatch(text) and "." not in text:
        return Target("username", text)

    if " " in text and NAME.fullmatch(text):
        return Target("name", " ".join(text.split()))

    try:
        # urlsplit host kısmını ancak "//" görürse ayırır.
        host = urlsplit(text if "://" in text else f"//{text}").hostname or ""
    except ValueError:
        raise ValueError(f"Geçersiz hedef: {raw!r}") from None
    try:
        return Target("ip", str(ipaddress.ip_address(host)))
    except ValueError:
        return Target("domain", _domain(host, raw))
