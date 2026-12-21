"""Kullanıcının yazdığı metni doğrulanmış bir hedefe çevirir."""

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

import idna


@dataclass(frozen=True)
class Target:
    kind: str  # "domain" veya "ip"
    value: str


def parse_target(raw: str) -> Target:
    """'https://Example.com/yol' -> domain example.com, '8.8.8.8' -> ip 8.8.8.8

    Geçersiz girdide ValueError fırlatır. Bu değer daha sonra URL'lerin içine
    yazıldığı için doğrulama burada, tek yerde yapılır.
    """
    text = raw.strip()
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
        raise ValueError(f"Geçerli bir domain ya da IP değil: {raw!r}")
    return Target("domain", domain)
