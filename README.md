# HerseyiGorenGoz

Kişisel kullanım ve öğrenme amaçlı OSINT aracı. Domain ve IP modülleri
pasiftir: hedefin web sunucusuna istek göndermez, DNS ve herkese açık kayıtları sorgular.
Kullanıcı adı modülü ise yüzlerce siteye, senin IP adresinden doğrudan istek gönderir.

## Kurulum (PowerShell)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

## Kullanım

    .venv\Scripts\python -m goren example.com     # domain veya IP
    .venv\Scripts\python -m goren kullaniciadi    # kullanıcı adı
    .venv\Scripts\python -m goren "@ahmet.y"      # nokta içeren ad (tırnak şart)
    .venv\Scripts\python -m goren web             # http://127.0.0.1:8000
    .venv\Scripts\python -m pytest                # testler

## Yapı

- `goren/targets.py`: girdiyi doğrular (domain, IP, kullanıcı adı)
- `goren/core.py`: modülleri kaydeder ve paralel çalıştırır
- `goren/modules/`: veri kaynakları
- `goren/data/`: kullanıcı adı site listesi (WhatsMyName, CC BY-SA 4.0)
- `goren/web.py`, `goren/static/`: web arayüzü

## Yeni modül yazmak

`goren/modules/` içine bir dosya koyman yeterli, otomatik yüklenir:

```python
from goren.core import Finding, module

@module("ornek", "Örnek modül", {"domain"})   # hedef türü: "domain", "ip", "username"
async def ornek(target, client):              # client: httpx.AsyncClient
    response = await client.get("https://api.example.com/", params={"q": target.value})
    response.raise_for_status()
    return [Finding("Tür", "değer", "isteğe bağlı ayrıntı")]
```

## Site listesini güncellemek

    curl.exe -o goren/data/wmn-data.json https://raw.githubusercontent.com/WebBreacher/WhatsMyName/main/wmn-data.json
