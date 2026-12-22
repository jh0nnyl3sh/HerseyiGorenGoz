"""Kullanıcı adını yüzlerce sitede arar.

Site kuralları WhatsMyName veri setinden gelir. Her kural, hesap varken ve yokken
beklenen HTTP kodunu ve sayfada geçen metni söyler.
"""

import asyncio
import json
import secrets
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from goren.core import Finding, module

DATA_FILE = Path(__file__).parent.parent / "data" / "wmn-data.json"
CONCURRENCY = 50
SITE_TIMEOUT = 15  # saniye, site başına toplam süre
MAX_BODY = 3_000_000  # bayt
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0"

# Sosyal medya olmayan ve hassas kişisel veri ortaya çıkarabilen kategoriler.
SKIP_CATEGORIES = {"xx NSFW xx", "dating", "health", "political"}
SKIP_SITES = {"Discord (Invite)"}  # Kullanıcı değil, sunucu daveti arıyor.

# Listenin başında gösterilir, doğrulanamazsa elle kontrol bağlantısı verilir.
POPULAR = [
    "Instagram", "Facebook", "X", "TikTok", "YouTube User2", "Threads", "Reddit",
    "Telegram", "Snapchat", "Pinterest", "Twitch", "Discord (User)", "Bluesky Username",
    "VK", "tumblr", "Medium", "Spotify", "Steam", "GitHub (User)",
]  # fmt: skip
# Otomatik kontrole izin vermeyen, veri setinde bulunmayan siteler.
MANUAL = {
    "LinkedIn": "https://www.linkedin.com/in/{account}",
    "Ekşi Sözlük": "https://eksisozluk.com/biri/{account}",
}


def load_sites() -> list[dict]:
    sites = json.loads(DATA_FILE.read_text(encoding="utf-8"))["sites"]
    return [
        s
        for s in sites
        if s["cat"] not in SKIP_CATEGORIES
        and s["name"] not in SKIP_SITES
        and s.get("valid", True)
    ]


def fill(site: dict, key: str, username: str) -> str:
    """Kuraldaki {account} yerine, sitenin kabul etmediği karakterler atılmış adı koyar."""
    for char in site.get("strip_bad_char", ""):
        username = username.replace(char, "")
    return site[key].replace("{account}", username)


def profile_url(site: dict, username: str) -> str:
    if "post_body" in site and "uri_pretty" not in site:
        return urljoin(site["uri_check"], "/")  # POST adresi tarayıcıda açılmaz.
    return fill(site, "uri_pretty" if "uri_pretty" in site else "uri_check", username)


def classify(site: dict, status: int, body: str) -> bool | None:
    """True: hesap var, False: yok, None: anlaşılamadı (engel, captcha, değişen sayfa)."""
    exists = status == site["e_code"] and site["e_string"] in body
    missing = status == site["m_code"] and site["m_string"] in body
    if exists and missing:
        # Boş m_string her sayfayla eşleşir; o durumda dolu olan kurala güven.
        return True if site["e_string"] and not site["m_string"] else None
    if exists:
        return True
    # Sayfa metni değişmiş olsa da 404/410 "böyle bir sayfa yok" demektir.
    gone = status in (404, 410) and status != site["e_code"]
    return False if missing or gone else None


async def check(site: dict, username: str, client: httpx.AsyncClient) -> bool | None:
    headers = {"User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"}
    headers |= site.get("headers", {})
    content = None
    if "post_body" in site:
        content = fill(site, "post_body", username)
        if "content-type" not in {h.lower() for h in headers}:
            is_json = content.startswith("{")
            headers["Content-Type"] = (
                "application/json" if is_json else "application/x-www-form-urlencoded"
            )
    try:
        async with asyncio.timeout(SITE_TIMEOUT):
            async with client.stream(
                "POST" if content else "GET",
                fill(site, "uri_check", username),
                headers=headers,
                content=content,
                follow_redirects=False,  # Kurallar yönlendirme kodlarını da kullanıyor.
            ) as response:
                if "login" in response.headers.get("location", "").lower():
                    return None  # Giriş duvarı: hesabın varlığı hakkında bilgi vermez.
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BODY:
                        break
                return classify(site, response.status_code, body.decode("utf-8", "replace"))
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError, OSError):
        return None


async def verified_check(site, username, client, semaphore) -> bool | None:
    async with semaphore:
        state = await check(site, username, client)
        if state:
            # Site uydurma bir ada da "var" diyorsa kuralı bozulmuştur.
            if await check(site, "zq" + secrets.token_hex(6), client):
                return None
        elif state is False and site["name"] in POPULAR:
            # Site var olan bir hesaba da "yok" diyorsa (ör. giriş duvarı) yanıtına güvenme.
            if not await check(site, site["known"][0], client):
                return None
        return state


@module("username", "Kullanıcı adı arama", {"username"})
async def username_search(target, client):
    name = target.value
    sites = load_sites()
    semaphore = asyncio.Semaphore(CONCURRENCY)
    states = await asyncio.gather(*(verified_check(s, name, client, semaphore) for s in sites))

    rank = {site: i for i, site in enumerate(POPULAR)}
    order = lambda s: (rank.get(s["name"], len(rank)), s["name"].lower())  # noqa: E731
    found = sorted((s for s, state in zip(sites, states) if state), key=order)
    unknown = sorted((s for s, state in zip(sites, states) if state is None), key=order)

    def finding(site: str, url: str, detail: str, status: str) -> Finding:
        return Finding(site, url, detail, status, url, urlsplit(url).hostname or "")

    findings = [finding(s["name"], profile_url(s, name), s["cat"], "found") for s in found]
    findings += [
        finding(s["name"], profile_url(s, name), "doğrulanamadı, elle kontrol et", "check")
        for s in unknown
        if s["name"] in rank
    ]
    findings += [
        finding(site, url.replace("{account}", name), "otomatik kontrol yok", "check")
        for site, url in MANUAL.items()
    ]
    findings.append(
        Finding(
            "Özet",
            f"{len(sites)} site: {len(found)} bulundu, "
            f"{len(sites) - len(found) - len(unknown)} yok, {len(unknown)} doğrulanamadı",
            "Aynı ad, aynı kişi demek değildir",
        )
    )
    return findings
