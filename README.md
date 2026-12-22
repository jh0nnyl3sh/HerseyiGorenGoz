<p align="center">
  <img src="docs/banner.svg" alt="HerseyiGorenGoz: Açık kaynaklarda ne var, gör. Kendi izini sil." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-1237a8" alt="Python 3.11 ve üzeri">
  <img src="https://img.shields.io/badge/API_anahtarı-gerekmez-4fb3e8" alt="API anahtarı gerekmez">
  <img src="https://img.shields.io/badge/Çalıştığı_yer-kendi_bilgisayarın-0b1430" alt="Kendi bilgisayarında çalışır">
</p>

<p align="center">
  Kendi bilgisayarında çalışan OSINT sitesi. E-posta, telefon, kullanıcı adı, domain ve IP araştırır,<br>
  dijital ayak izini silmen için plan çıkarır, gökyüzünü ve denizi canlı gösterir.
</p>

<p align="center">
  <a href="#kurulum">Kurulum</a> ·
  <a href="#neler-yapıyor">Neler yapıyor</a> ·
  <a href="#hangi-bilgi-nereye-gidiyor">Gizlilik</a> ·
  <a href="#kendi-modülünü-yaz">Modül yaz</a>
</p>

![Canlı harita: Türkiye çevresindeki uçaklar](docs/harita.jpg)

| İlişki grafiği | Silme planı |
|:---:|:---:|
| ![python.org alan adının IP ve alt alan adlarıyla ilişki grafiği](docs/arama.png) | ![Sızıntılardan çıkarılan öncelikli silme planı](docs/ayak-izi.png) |

## Kurulum

Windows PowerShell için:

```powershell
git clone https://github.com/jh0nnyl3sh/HerseyiGorenGoz.git
cd HerseyiGorenGoz
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m goren web
```

Ardından tarayıcıda **http://127.0.0.1:8000** adresini aç.

> [!TIP]
> Dünya geneli Windy kameraları için (isteğe bağlı) ücretsiz bir [Windy anahtarı](https://api.windy.com/keys) alıp `.env.example` dosyasını `.env` adıyla kopyala ve anahtarı içine yaz. Anahtar olmadan diğer tüm kaynaklar çalışır.

## Neler yapıyor

### 🔎 Ara

| Yazdığın | Bulduğu |
|---|---|
| **E-posta** | Geçtiği veri sızıntıları, Gravatar profili, posta sunucusu |
| **Kullanıcı adı** | 600'den fazla sitede hesap araması |
| **Telefon** | Ülke, bölge, hat türü, ilk operatör |
| **Domain** | DNS, kayıt bilgisi (RDAP/WHOIS), alt alan adları |
| **IP** | Açık portlar, olası CVE'ler, ters DNS, IP bloğunun sahibi |

**Kendi bağlantını tara:** Ara ekranındaki düğme, genel IP'ni kontrol edip kameran ya da bir cihazın internete açık kalmış mı diye uyarır.

Bulunan IP ve sunucuları ilişki grafiğinde tıklayıp taramayı genişletebilirsin.

### 🧹 Ayak izim

- Hesap ve sızıntılardan, parolası sızanlar başta olmak üzere sıralı silme planı
- 2.600'den fazla site için hesap silme rehberi
- KVKK ve GDPR için hazır silme dilekçesi
- Parolanı kimseye göndermeden sızıntı kontrolü

### 🌍 Harita

| Katman | Kapsam |
|---|---|
| Uçaklar | Dünya geneli |
| Uydular | Dünya geneli, yörünge çizgisiyle (ISS'in NASA canlı yayını bağlantısıyla) |
| Gemiler | Baltık Denizi |
| Yol/şehir kameraları | Türkiye (resmî sayfalar), İzmir, Londra, Finlandiya, Kanada, Hong Kong, İzlanda, Singapur, Yeni Zelanda; isteğe bağlı Windy ile dünya geneli |
| Depremler | Son 24 saat: dünya (USGS) ve Türkiye (AFAD) |
| Yağış radarı | Dünya geneli (RainViewer) |

Kameralarda yalnızca kurumların **bilerek yayınladığı** görüntüler gösterilir; başkalarının özel kameraları eklenmez.

### 🕘 Geçmiş

Eski taramaları saklar, aynı hedefte son taramadan beri neyin değiştiğini gösterir.

## Komut satırı

```powershell
.venv\Scripts\python -m goren example.com      # domain veya IP
.venv\Scripts\python -m goren kullaniciadi     # kullanıcı adı
.venv\Scripts\python -m goren "@ahmet.y"       # nokta içeren kullanıcı adı, tırnak şart
.venv\Scripts\python -m goren ad@example.com   # e-posta
.venv\Scripts\python -m goren 05321234567      # telefon
```

## Hangi bilgi nereye gidiyor

| Tarama | Sorgulanan yer |
|---|---|
| E-posta | Adres XposedOrNot'a, özeti (SHA-256) Gravatar'a |
| Parola | Yalnızca SHA-1 özetinin ilk 5 karakteri Pwned Passwords'a |
| Telefon | Hiçbir yere, çevrimdışı çalışır |
| Kullanıcı adı | Yüzlerce siteye, senin IP adresinden |
| Domain | DNS, rdap.org, crt.sh, Cert Spotter |
| IP | DNS, rdap.org, Shodan InternetDB |
| Kendi bağlantım | Genel IP api.ipify.org'dan alınır, sonra yukarıdaki IP taramasının aynısı çalışır |
| Harita | Baktığın bölge adsb.lol, OpenStreetMap, RainViewer'a; depremler USGS/AFAD'a |

> [!NOTE]
> Sitedeki taramalar yalnızca bilgisayarındaki `gecmis.db` dosyasında durur. Bu dosya kişisel
> veri içerir ve repoya girmez. Komut satırı taramaları kaydedilmez.

> [!IMPORTANT]
> Aracı kendi bilgilerin için ya da meşru bir amaçla kullan. Aynı kullanıcı adı aynı kişi demek
> değildir, bulguları ayrıca doğrula.

## Nasıl çalışıyor

```mermaid
flowchart LR
    G[Yazdığın metin] --> T[targets.py<br>türünü bulur] --> C[core.py<br>modülleri paralel çalıştırır]
    C --> M1[DNS, RDAP, alt alan adları]
    C --> M2[Sızıntılar, Gravatar]
    C --> M3[Kullanıcı adı]
    C --> M4[Telefon, açık portlar]
    M1 & M2 & M3 & M4 --> W[web.py<br>liste ve grafik]
    W --> H[(history.py<br>geçmiş)]
    H --> F[footprint.py<br>silme planı]
```

Harita verileri ayrı bir dosyadan, `goren/live.py` üzerinden gelir.

## Kendi modülünü yaz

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

<details>
<summary><b>Testler ve veri setlerini güncellemek</b></summary>

```powershell
.venv\Scripts\python -m pytest
curl.exe -o goren/data/wmn-data.json https://raw.githubusercontent.com/WebBreacher/WhatsMyName/main/wmn-data.json
curl.exe -o goren/data/jdm-sites.json https://raw.githubusercontent.com/jdm-contrib/jdm/master/_data/sites.json
```

</details>

## Teşekkürler

[WhatsMyName](https://github.com/WebBreacher/WhatsMyName) (CC BY-SA 4.0) ·
[USGS](https://earthquake.usgs.gov) ·
[AFAD](https://deprem.afad.gov.tr) ·
[RainViewer](https://www.rainviewer.com) ·
[NASA](https://www.nasa.gov/live/) ·
[Windy](https://api.windy.com/webcams) ·
[JustDeleteMe](https://github.com/jdm-contrib/jdm) (MIT) ·
[XposedOrNot](https://xposedornot.com) ·
[Pwned Passwords](https://haveibeenpwned.com/Passwords) ·
[Shodan InternetDB](https://internetdb.shodan.io) ·
[OpenSky Network](https://opensky-network.org) ·
[adsb.lol](https://adsb.lol) ·
[CelesTrak](https://celestrak.org) ·
[Fintraffic](https://www.digitraffic.fi/en/) (CC BY 4.0) ·
[TfL Open Data](https://tfl.gov.uk/info-for/open-data-users/) ·
[OpenStreetMap](https://www.openstreetmap.org/copyright) ·
[Leaflet](https://leafletjs.com) ·
[Cytoscape.js](https://js.cytoscape.org)
