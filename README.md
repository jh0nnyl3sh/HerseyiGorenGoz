# HerseyiGorenGoz

Kişisel kullanım ve öğrenme amaçlı OSINT aracı. Şu anki modüller pasiftir: hedefin
web sunucusuna istek göndermez, DNS ve herkese açık kayıtları sorgular.

## Kurulum (PowerShell)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

## Kullanım

    .venv\Scripts\python -m goren example.com     # komut satırı
    .venv\Scripts\python -m goren web             # http://127.0.0.1:8000
    .venv\Scripts\python -m pytest                # testler

## Yapı

- `goren/targets.py`: girdiyi doğrular (domain mi, IP mi?)
- `goren/core.py`: modülleri kaydeder ve paralel çalıştırır
- `goren/modules/`: veri kaynakları
- `goren/web.py`, `goren/static/`: web arayüzü

## Yeni modül yazmak

`goren/modules/` içine bir dosya koyman yeterli, otomatik yüklenir:

```python
from goren.core import Finding, module

@module("ornek", "Örnek modül", {"domain"})   # hedef türü: "domain" ve/veya "ip"
async def ornek(target, client):              # client: httpx.AsyncClient
    response = await client.get("https://api.example.com/", params={"q": target.value})
    response.raise_for_status()
    return [Finding("Tür", "değer", "isteğe bağlı ayrıntı")]
```
