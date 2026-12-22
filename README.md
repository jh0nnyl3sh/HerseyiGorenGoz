# HerseyiGorenGoz

Kişisel kullanım ve öğrenme amaçlı OSINT aracı. Kendi bilgisayarında çalışan bir web
sitesidir, API anahtarı istemez.

- **Ara:** e-posta, telefon, kullanıcı adı, domain ve IP; sonuçlar liste ve ilişki grafiği olarak
- **Ayak izim:** hesap ve sızıntılardan silme planı, parola kontrolü, silme rehberi, KVKK/GDPR dilekçesi
- **Harita:** canlı uçak, uydu, gemi ve kurumların yayınladığı yol kameraları
- **Geçmiş:** eski taramalar ve aynı hedefte neyin değiştiği

## Kurulum (PowerShell)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

## Kullanım

    .venv\Scripts\python -m goren web             # site: http://127.0.0.1:8000
    .venv\Scripts\python -m goren example.com     # domain veya IP
    .venv\Scripts\python -m goren kullaniciadi    # kullanıcı adı
    .venv\Scripts\python -m goren "@ahmet.y"      # nokta içeren ad (tırnak şart)
    .venv\Scripts\python -m goren ad@example.com  # e-posta
    .venv\Scripts\python -m goren 05321234567     # telefon
    .venv\Scripts\python -m pytest                # testler

## Hangi bilgi nereye gider?

| Tarama | Sorgulanan yer |
|---|---|
| E-posta | Adres XposedOrNot'a, özeti (SHA-256) Gravatar'a |
| Parola | Yalnızca SHA-1 özetinin ilk 5 karakteri Pwned Passwords'a |
| Telefon | Hiçbir yere, çevrimdışı çalışır |
| Kullanıcı adı | Yüzlerce siteye, senin IP adresinden |
| Domain | DNS, rdap.org, crt.sh, Cert Spotter |
| IP | DNS, rdap.org, Shodan InternetDB |
| Harita | Baktığın bölge adsb.lol ve OpenStreetMap'e |

Web taramaları `gecmis.db` dosyasına kaydedilir. Bu dosya kişisel veri içerir ve
`.gitignore` sayesinde repoya girmez. Komut satırı taramaları kaydedilmez.

## Yapı

- `goren/targets.py`: girdiyi doğrular ve türünü bulur
- `goren/core.py`: modülleri kaydeder ve paralel çalıştırır
- `goren/modules/`: veri kaynakları
- `goren/footprint.py`: silme planı ve rehberi
- `goren/history.py`: tarama geçmişi (SQLite)
- `goren/live.py`: harita verileri
- `goren/web.py`, `goren/static/`: web sitesi
- `goren/data/`: dış veri setleri ve lisansları

## Yeni modül yazmak

`goren/modules/` içine bir dosya koyman yeterli, otomatik yüklenir:

```python
from goren.core import Finding, module

@module("ornek", "Örnek modül", {"domain"})   # "domain", "ip", "username", "email", "phone"
async def ornek(target, client):              # client: httpx.AsyncClient
    response = await client.get("https://api.example.com/", params={"q": target.value})
    response.raise_for_status()
    return [Finding("Tür", "değer", "isteğe bağlı ayrıntı")]
```

`Finding` içindeki `pivot` alanına yeni bir hedef yazarsan sitede "Tara" düğmesi çıkar.

## Veri setlerini güncellemek

    curl.exe -o goren/data/wmn-data.json https://raw.githubusercontent.com/WebBreacher/WhatsMyName/main/wmn-data.json
    curl.exe -o goren/data/jdm-sites.json https://raw.githubusercontent.com/jdm-contrib/jdm/master/_data/sites.json
