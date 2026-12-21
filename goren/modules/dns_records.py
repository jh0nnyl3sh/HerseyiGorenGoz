"""DNS kayıtları ve ters DNS."""

import asyncio

import dns.asyncresolver
import dns.exception
import dns.resolver
import dns.reversename

from goren.core import Finding, ModuleError, module

RECORD_TYPES = ["A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA"]


async def _query(name, record_type: str) -> list[str]:
    try:
        answer = await dns.asyncresolver.resolve(name, record_type, lifetime=8)
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
        return []
    return [record.to_text() for record in answer]


@module("dns", "DNS kayıtları", {"domain"})
async def dns_records(target, client):
    # _dmarc: domain adına sahte e-posta gönderilmesine karşı politika kaydı.
    queries = [(t, target.value, t) for t in RECORD_TYPES]
    queries.append(("DMARC", f"_dmarc.{target.value}", "TXT"))

    answers = await asyncio.gather(
        *(_query(name, rtype) for _, name, rtype in queries), return_exceptions=True
    )

    findings, failed = [], []
    for (label, _, _), answer in zip(queries, answers):
        if isinstance(answer, dns.exception.DNSException):
            failed.append(label)
        elif isinstance(answer, BaseException):
            raise answer
        else:
            findings += [Finding(label, value) for value in sorted(answer)]

    if failed and not findings:
        raise ModuleError("DNS sunucusu sorguları yanıtlamadı")
    if failed:
        findings.append(Finding("Uyarı", "Yanıtsız sorgular: " + ", ".join(failed)))
    return findings


@module("reverse_dns", "Ters DNS (PTR)", {"ip"})
async def reverse_dns(target, client):
    name = dns.reversename.from_address(target.value)
    return [Finding("PTR", value) for value in await _query(name, "PTR")]
