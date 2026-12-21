"""Kullanıcının yazdığı metni doğrulanmış bir hedefe çevirir."""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import idna

USERNAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{1,39}")


@dataclass(frozen=True)
class Target:
    kind: str  # "domain", "ip" veya "username"
    value: str


def parse_target(raw: str) -> Target:
    """'https://Example.com/yol' -> domain example.com, '8.8.8.8' -> ip 8.8.8.8
    'ahmet' veya '@ahmet.y' -> username

    Nokta içeren kullanıcı adları domain'e benzediği için başına @ ister.

    Geçersiz girdide ValueError fırlatır. Bu değer daha sonra URL'lerin içine
    yazıldığı için doğrulama burada, tek yerde yapılır.
    """
    text = raw.strip()
    if text.startswith("@") or "." not in text:
        name = text.removeprefix("@")
        if USERNAME.fullmatch(name):
            return Target("username", name)
        if text.startswith("@"):
            raise ValueError(f"Geçersiz kullanıcı adı: {raw!r}")

    try:
        return Target("ip", str(ipaddress.ip_address(text)))
    except ValueError:
        pass  # IP değil, domain ya da URL olabilir

    try:
        # urlsplit host kısmını ancak "//" görürse ayırır.
        host = urlsplit(text if "://" in text else f"//{text}").hostname or ""
    except ValueError:
        raise ValueError(f"Geçersiz hedef: {raw!r}") from None

    try:
        return Target("ip", str(ipaddress.ip_address(host)))
    except ValueError:
        pass

    try:
        # Türkçe karakterli alan adlarını DNS'in anladığı biçime (xn--...) çevirir.
        domain = idna.encode(host.rstrip("."), uts46=True).decode("ascii")
    except idna.IDNAError:
        raise ValueError(f"Geçersiz hedef: {raw!r}") from None

    if "." not in domain or domain.rsplit(".", 1)[1].isdigit():
        raise ValueError(f"Geçerli bir domain, IP ya da kullanıcı adı değil: {raw!r}")
    return Target("domain", domain)
