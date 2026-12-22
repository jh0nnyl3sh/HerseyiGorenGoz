"""Herkese açık kameralar. Yalnızca kurumların bilerek yayınladığı kaynaklar kullanılır."""

import asyncio
import csv
import io
import math
import xml.etree.ElementTree as ET

import httpx

from goren import config
from goren.live import HEADERS, LiveError, cache, fetch, fetch_text

MAX_IMAGES = 4
WINDY = "https://api.windy.com/webcams/api/v3/webcams"
IZMIR_CSV = (
    "https://acikveri.bizizmir.com/dataset/a5cda2f2-ccbd-4fac-a4bb-c691abff28f1"
    "/resource/b91cb15d-05c6-45b7-8a75-48e030aad368/download/trafikkameralari.csv"
)


def camera(id, lat, lon, name, owner, images=(), page="", note="") -> dict:
    """images: haritada gösterilecek resimler. page: yayının izlendiği resmî sayfa."""
    return {
        "id": id, "lat": float(lat), "lon": float(lon), "name": name.strip(),
        "owner": owner, "images": list(images), "page": page, "note": note,
    }  # fmt: skip


def merge(cameras: list[dict]) -> list[dict]:
    """Aynı direkteki farklı yönlere bakan kameraları tek işarette toplar."""
    places: dict[tuple, dict] = {}
    for c in cameras:
        key = (round(c["lat"], 4), round(c["lon"], 4))
        if key in places:
            places[key]["images"] = (places[key]["images"] + c["images"])[:MAX_IMAGES]
        else:
            places[key] = c
    return list(places.values())


async def finland() -> list[dict]:
    data = await fetch("https://tie.digitraffic.fi/api/weathercam/v1/stations")
    cameras = []
    for f in data["features"]:
        lon, lat = f["geometry"]["coordinates"][:2]
        presets = [p["id"] for p in f["properties"]["presets"] if p.get("inCollection")]
        if presets:
            name = f["properties"]["name"].partition("_")[2].replace("_", " ")
            images = [f"https://weathercam.digitraffic.fi/{p}.jpg" for p in presets[:MAX_IMAGES]]
            cameras.append(camera(f["id"], lat, lon, name, "Fintraffic (CC BY 4.0)", images))
    return cameras


async def london() -> list[dict]:
    cameras = []
    for place in await fetch("https://api.tfl.gov.uk/Place/Type/JamCam"):
        extra = {p["key"]: p["value"] for p in place["additionalProperties"]}
        if extra.get("available") == "true" and extra.get("imageUrl"):
            cameras.append(
                camera(place["id"], place["lat"], place["lon"], place["commonName"],
                       "Powered by TfL Open Data", [extra["imageUrl"]])
            )  # fmt: skip
    return cameras


async def new_zealand() -> list[dict]:
    data = await fetch("https://trafficnz.info/service/traffic/rest/4/cameras/all")
    return [
        camera(f"nz{c['id']}", c["latitude"], c["longitude"], c["name"],
               "NZ Transport Agency Waka Kotahi", ["https://trafficnz.info" + c["imageUrl"]])
        for c in data["response"]["camera"]
        if not c["offline"] and not c["underMaintenance"]
    ]  # fmt: skip


async def british_columbia() -> list[dict]:
    cameras = []
    for c in await fetch("https://www.drivebc.ca/api/webcams/"):
        if c["is_on"] and c["should_appear"]:
            lon, lat = c["location"]["coordinates"][:2]
            image = f"https://www.drivebc.ca/images/{int(c['id'])}.jpg"
            cameras.append(camera(f"bc{c['id']}", lat, lon, c["name"], "DriveBC.ca", [image]))
    return merge(cameras)


async def hong_kong() -> list[dict]:
    text = await fetch_text(
        "https://static.data.gov.hk/td/traffic-snapshot-images/code/Traffic_Camera_Locations_En.xml"
    )
    return merge(
        [
            camera(c.findtext("key"), c.findtext("latitude"), c.findtext("longitude"),
                   c.findtext("description"), "Hong Kong Transport Department", [c.findtext("url")])
            for c in ET.fromstring(text)
        ]
    )  # fmt: skip


async def iceland() -> list[dict]:
    data = await fetch("https://gagnaveita.vegagerdin.is/api/vefmyndavelar2014_1")
    return merge(
        [
            camera(f"is{i}", c["Breidd"], c["Lengd"], c["Myndavel"], "Vegagerðin", [c["Slod"]])
            for i, c in enumerate(data)
        ]
    )


async def singapore() -> list[dict]:
    data = await fetch("https://api.data.gov.sg/v1/transport/traffic-images")
    return [
        camera(f"sg{c['camera_id']}", c["location"]["latitude"], c["location"]["longitude"],
               f"Singapur {c['camera_id']}", "LTA, data.gov.sg", [c["image"]])
        for c in data["items"][0]["cameras"]
    ]  # fmt: skip


# Bu belediyeler görüntüyü yalnızca kendi sayfalarında yayınlıyor. Akışları oradan
# sökmek yerine resmî sayfaya bağlantı veriyoruz. Konum şehir merkezidir.
TURKEY_PAGES = [
    camera("tr-istanbul", 41.0082, 28.9784, "İstanbul'u Seyret", "İstanbul Büyükşehir Belediyesi",
           page="https://istanbuluseyret.ibb.istanbul/tr", note="Turistik kameralar"),
    camera("tr-kocaeli", 40.7654, 29.9408, "Kocaeli'yi Seyret", "Kocaeli Büyükşehir Belediyesi",
           page="https://www.kocaeliyiseyret.com/",
           note="Kartepe, Millet Bahçesi, Umuttepe, Karamürsel ve Kerpe sahili gibi noktalar"),
    camera("tr-samsun", 41.2867, 36.33, "Samsun şehir kameraları", "Samsun Büyükşehir Belediyesi",
           page="https://samsun.bel.tr/canli-yayinlar",
           note="İstiklal ve Saathane meydanları, Batıpark, Amisos gibi noktalar"),
    camera("tr-trabzon", 41.0027, 39.7168, "Trabzon şehir kameraları", "Trabzon Büyükşehir Belediyesi",
           page="https://www.trabzon.bel.tr/Web/SehirKameralari",
           note="Boztepe, Ayasofya, Atatürk Köşkü, Akçaabat gibi noktalar"),
]  # fmt: skip


async def turkey() -> list[dict]:
    return TURKEY_PAGES


async def izmir() -> list[dict]:
    """Belediyenin açık verisi yalnızca kamera adlarını ve konumlarını içeriyor."""
    rows = csv.DictReader(io.StringIO(await fetch_text(IZMIR_CSV)), delimiter=";")
    return [
        camera(f"izmir{i}", r["ENLEM"], r["BOYLAM"], r["ADI"],
               "İzmir Büyükşehir Belediyesi Açık Veri (CC BY 4.0)", page="https://izum.izmir.bel.tr/",
               note="Trafik kamerasının konumu (2022 verisi), görüntü açık veride yok")
        for i, r in enumerate(rows)
        if r["ENLEM"] and r["BOYLAM"]
    ]  # fmt: skip


SOURCES = {  # ad: (yükleyici, saniye olarak önbellek süresi)
    "Türkiye": (turkey, 86400),
    "İzmir": (izmir, 86400),
    "Finlandiya": (finland, 3600),
    "Londra": (london, 3600),
    "Yeni Zelanda": (new_zealand, 3600),
    "Kanada": (british_columbia, 3600),
    "Hong Kong": (hong_kong, 86400),
    "İzlanda": (iceland, 86400),
    "Singapur": (singapore, 300),  # Resim adresleri her çekimde değişir.
}


async def public_cameras() -> dict:
    loaded = await asyncio.gather(
        *(cache.get(f"cam/{name}", ttl, load) for name, (load, ttl) in SOURCES.items()),
        return_exceptions=True,
    )
    items, failed = [], []
    for name, result in zip(SOURCES, loaded):
        if isinstance(result, LiveError):
            failed.append(name)
        elif isinstance(result, BaseException):
            raise result
        else:
            items += result
    return {"items": items, "failed": failed, "source": "resmî kurumlar", "refresh": 300}


# --- Windy Webcams (dünya geneli, ücretsiz anahtar gerekir) ------------------


def parse_windy(data: dict) -> list[dict]:
    cameras = []
    for w in data["webcams"]:
        current = (w.get("images") or {}).get("current") or {}
        image = current.get("preview") or current.get("thumbnail")
        if w["status"] == "active" and image:
            place = w["location"]
            cameras.append(
                camera(w["webcamId"], place["latitude"], place["longitude"], w["title"], "Windy.com",
                       [image], page=(w.get("urls") or {}).get("detail") or "")
            )  # fmt: skip
    return cameras


async def _windy(bbox: str, key: str) -> list[dict]:
    cameras = []
    async with httpx.AsyncClient(timeout=20, headers=HEADERS | {"x-windy-api-key": key}) as client:
        for offset in range(0, 200, 50):  # En popüler 200 kamera yeterli, servisi yormayalım.
            response = await client.get(
                WINDY,
                params={
                    "bbox": bbox, "limit": 50, "offset": offset, "lang": "tr",
                    "include": "images,location,urls", "sortKey": "popularity", "sortDirection": "desc",
                },
            )  # fmt: skip
            if response.status_code in (401, 403):
                raise LiveError("Windy anahtarı kabul edilmedi, .env dosyasını kontrol et")
            response.raise_for_status()
            data = response.json()
            cameras += parse_windy(data)
            if offset + 50 >= data["total"]:
                break
    return cameras


async def windy(south: float, west: float, north: float, east: float) -> dict:
    result = {"items": [], "source": "Windy.com", "refresh": 480, "missing_key": False}
    key = config.get("WINDY_API_KEY")
    if not key:
        return result | {"missing_key": True}
    # Dışa doğru yuvarla ki haritanın küçük kaymaları yeni istek doğurmasın.
    step = 1 if max(north - south, east - west) > 5 else 0.2
    n, e = min(90, math.ceil(north / step) * step), min(180, math.ceil(east / step) * step)
    s, w = max(-90, math.floor(south / step) * step), max(-180, math.floor(west / step) * step)
    bbox = f"{n:.1f},{e:.1f},{s:.1f},{w:.1f}"
    # Ücretsiz anahtarda resim adresleri 10 dakika geçerli, o yüzden 8 dakikada bir yenile.
    result["items"] = await cache.get(f"windy/{bbox}", 470, lambda: _windy(bbox, key))
    return result
