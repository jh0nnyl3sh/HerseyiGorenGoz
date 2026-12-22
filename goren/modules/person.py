"""Ad soyad araması.

Bir dosya toplamaz. Yazdığın ad için hazır arama bağlantıları ve olası kullanıcı
adları üretir; sen tıklayıp ararsın. Kendi ayak izini aramak için de birebir.
"""

import re
from urllib.parse import quote_plus

from goren.core import Finding, module

# Türkçe harfleri kullanıcı adlarının kabul ettiği ASCII karşılığına indirger.
_TR = str.maketrans("ıİşŞğĞüÜöÖçÇâîûÂÎÛ", "iissgguuooccaiuaiu")


def slug(part: str) -> str:
    return re.sub(r"[^a-z0-9]", "", part.translate(_TR).lower())


def usernames(name: str) -> list[str]:
    """'Ahmet Yılmaz' -> ahmetyilmaz, ahmet.yilmaz, ayilmaz, yilmazahmet ..."""
    parts = [s for p in name.split() if (s := slug(p))]
    if len(parts) < 2:
        return parts[:1]
    first, last = parts[0], parts[-1]
    candidates = [
        first + last, f"{first}.{last}", f"{first}_{last}", first[0] + last,
        f"{first[0]}.{last}", last + first, f"{last}.{first}", first + last[0],
        first, last, first + last + "1",
    ]  # fmt: skip
    seen = []
    for c in candidates:
        if 2 <= len(c) <= 30 and c not in seen:
            seen.append(c)
    return seen[:12]


@module("name_links", "Arama bağlantıları", {"name"})
async def name_links(target, client):
    name = target.value
    quoted = quote_plus(f'"{name}"')
    plain = quote_plus(name)
    dork = lambda q: f"https://www.google.com/search?q={quote_plus(q)}"  # noqa: E731
    links = [
        ("Google", f"https://www.google.com/search?q={quoted}", "Tam ad araması"),
        ("Google görseller", f"https://www.google.com/search?tbm=isch&q={quoted}", "Fotoğraflar"),
        ("Google haberler", f"https://www.google.com/search?tbm=nws&q={quoted}", "Haberlerde geçiyor mu"),
        ("LinkedIn", dork(f'site:linkedin.com/in "{name}"'), "İş profilleri"),
        ("X / Twitter", f"https://x.com/search?q={quoted}&f=user", "Kullanıcılar"),
        ("Facebook", f"https://www.facebook.com/search/people/?q={plain}", "Kişi araması"),
        ("Instagram", dork(f'site:instagram.com "{name}"'), "Instagram profilleri"),
        ("Belge / CV", dork(f'"{name}" (CV OR özgeçmiş OR resume) filetype:pdf'), "Sızmış belge/özgeçmiş"),
        ("DuckDuckGo", f"https://duckduckgo.com/?q={quoted}", "Farklı sonuçlar"),
    ]
    findings = [Finding(label, detail, "", "", url) for label, url, detail in links]
    findings.append(
        Finding("Not", "Aynı ad aynı kişi değildir. Sonuçları fotoğraf, konum, iş gibi "
                "bilgilerle doğrula; başkasının bilgisini meşru bir amaç olmadan araştırma.",
                status="warn")
    )  # fmt: skip
    return findings


@module("name_usernames", "Olası kullanıcı adları", {"name"})
async def name_usernames(target, client):
    # Noktalı adlar domain'e benzediği için pivot'a "@" ekliyoruz ki kullanıcı adı taransın.
    return [
        Finding("Kullanıcı adı", c, "'Tara' ile yüzlerce sitede ara",
                pivot=("@" + c) if "." in c else c)
        for c in usernames(target.value)
    ]
