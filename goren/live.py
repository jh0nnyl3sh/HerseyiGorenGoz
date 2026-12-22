"""Canlı harita verileri: uçaklar, gemiler ve uydular (kameralar: cameras.py)."""

import asyncio
import json
import math
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sgp4 import omm
from sgp4.api import Satrec, jday

HEADERS = {"User-Agent": "osint-learning-tool/0.1", "Digitraffic-User": "osint-learning-tool",
           "Accept": "application/json, */*;q=0.5"}  # fmt: skip
CACHE_DIR = Path(__file__).parent.parent / ".cache"
RETRY_AFTER = 30  # Hata veren kaynağı en erken bu kadar saniye sonra yeniden dene.
SATELLITE_GROUPS = {"stations", "visual", "weather", "gps-ops", "galileo", "science"}
NEAR_LIMIT_NM = 250  # adsb.lol'un izin verdiği en büyük yarıçap


class LiveError(Exception):
    pass


async def _get(url: str, params: dict | None = None) -> httpx.Response:
    async with httpx.AsyncClient(timeout=30, headers=HEADERS, follow_redirects=True) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response


async def fetch(url: str, **params):
    return (await _get(url, params or None)).json()


async def fetch_text(url: str) -> str:
    return (await _get(url)).content.decode("utf-8-sig")


class Cache:
    """Kaynakları yormamak için yanıtları süreli saklar, hata olursa eskisini verir."""

    def __init__(self):
        self._items: dict[str, tuple[float, object]] = {}
        self._failed: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, key: str, ttl: float, load: Callable[[], Awaitable]):
        async with self._locks.setdefault(key, asyncio.Lock()):
            now = time.monotonic()
            item = self._items.get(key)
            if item and now - item[0] < ttl:
                return item[1]
            if now - self._failed.get(key, -RETRY_AFTER) >= RETRY_AFTER:
                try:
                    value = await load()
                    self._items[key] = (time.monotonic(), value)
                    self._failed.pop(key, None)
                    return value
                except (httpx.HTTPError, SyntaxError, ValueError, KeyError, TypeError):  # XML hatası SyntaxError'dır.
                    self._failed[key] = now
            if item and now - item[0] < ttl * 5:
                return item[1]
            raise LiveError("Kaynak şu an yanıt vermiyor, birazdan yeniden denenecek")


cache = Cache()


# --- Uçaklar ---------------------------------------------------------------


def distance_nm(lat1, lon1, lat2, lon2) -> float:
    a, b = math.radians(lat1), math.radians(lat2)
    h = (
        math.sin((b - a) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 3440.065 * math.asin(math.sqrt(min(1, h)))


async def _adsb(lat: float, lon: float, radius: int) -> list[dict]:
    data = await fetch(f"https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}")
    planes = []
    for a in data["ac"]:
        if "lat" in a and "lon" in a:
            altitude = a.get("alt_baro")
            planes.append(
                {
                    "id": a["hex"], "lat": a["lat"], "lon": a["lon"],
                    "name": (a.get("flight") or a.get("r") or a["hex"]).strip(),
                    "heading": a.get("track", a.get("true_heading")),
                    "altitude_m": 0 if altitude == "ground" else round(altitude * 0.3048) if altitude is not None else None,
                    "speed_kmh": round(a["gs"] * 1.852) if "gs" in a else None,
                    "aircraft": a.get("t"), "registration": a.get("r"), "country": None,
                }
            )  # fmt: skip
    return planes


async def _opensky() -> list[dict]:
    data = await fetch("https://opensky-network.org/api/states/all")
    return [
        {
            "id": s[0], "lat": s[6], "lon": s[5], "name": (s[1] or s[0]).strip() or s[0],
            "heading": s[10], "altitude_m": 0 if s[8] else s[7] and round(s[7]),
            "speed_kmh": None if s[9] is None else round(s[9] * 3.6),
            "aircraft": None, "registration": None, "country": s[2],
        }
        for s in data["states"] or []
        if s[5] is not None and s[6] is not None
    ]  # fmt: skip


async def aircraft(south: float, west: float, north: float, east: float) -> dict:
    lat, lon = (south + north) / 2, (west + east) / 2
    radius = distance_nm(lat, lon, north, east)
    if radius <= NEAR_LIMIT_NM and east - west < 90:
        # Yuvarlama, haritanın küçük kaymalarında önbelleğin işe yaramasını sağlar.
        lat, lon = round(lat, 1), round(lon, 1)
        radius = min(NEAR_LIMIT_NM, math.ceil(radius / 25) * 25)
        items = await cache.get(f"adsb/{lat}/{lon}/{radius}", 8, lambda: _adsb(lat, lon, radius))
        source, refresh = "adsb.lol", 10
    else:
        # Anonim kullanımda günde ~100 dünya geneli sorgu hakkı var.
        items = await cache.get("opensky", 180, _opensky)
        source, refresh = "OpenSky Network", 180
    inside = [p for p in items if south <= p["lat"] <= north and west <= p["lon"] <= east]
    return {"items": inside, "source": source, "refresh": refresh}


# --- Gemiler ---------------------------------------------------------------

AIS = "https://meri.digitraffic.fi/api/ais/v1"


def ship_type(code: int | None) -> str:
    names = {3: "Balıkçı, römorkör veya özel", 4: "Hızlı tekne", 5: "Hizmet gemisi",
             6: "Yolcu gemisi", 7: "Yük gemisi", 8: "Tanker"}  # fmt: skip
    return names.get((code or 0) // 10, "Diğer")


async def ships() -> dict:
    vessels = await cache.get("vessels", 3600, lambda: fetch(f"{AIS}/vessels"))
    locations = await cache.get("ships", 60, lambda: fetch(f"{AIS}/locations"))
    info = {v["mmsi"]: v for v in vessels}
    oldest = (time.time() - 3600) * 1000
    items = []
    for f in locations["features"]:
        p, (lon, lat) = f["properties"], f["geometry"]["coordinates"][:2]
        if p["timestampExternal"] < oldest:
            continue
        v = info.get(p["mmsi"], {})
        items.append(
            {
                "id": p["mmsi"], "lat": lat, "lon": lon,
                "name": (v.get("name") or "").strip() or f"MMSI {p['mmsi']}",
                # AIS'te 511 yön, 360 rota, 102.3 hız "bilinmiyor" demektir.
                "heading": p["heading"] if p["heading"] < 360 else p["cog"] if p["cog"] < 360 else None,
                "speed_kn": p["sog"] if p["sog"] < 102 else None,
                "type": ship_type(v.get("shipType")),
                "destination": (v.get("destination") or "").strip(),
            }
        )  # fmt: skip
    return {"items": items, "source": "Fintraffic / digitraffic.fi (CC BY 4.0)", "refresh": 60}


# --- Uydular ---------------------------------------------------------------


async def _elements(group: str) -> list[dict]:
    """CelesTrak aynı verinin 2 saatten sık indirilmesini engelliyor, o yüzden diske de yaz."""
    path = CACHE_DIR / f"{group}.json"
    if path.exists() and time.time() - path.stat().st_mtime < 7200:
        return json.loads(path.read_text(encoding="utf-8"))
    data = await fetch("https://celestrak.org/NORAD/elements/gp.php", GROUP=group, FORMAT="json")
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


async def _satellites(group: str) -> dict[int, tuple[str, Satrec]]:
    satellites = {}
    for fields in await _elements(group):
        sat = Satrec()
        omm.initialize(sat, fields)
        satellites[int(fields["NORAD_CAT_ID"])] = (fields["OBJECT_NAME"], sat)
    return satellites


def position(sat: Satrec, when: datetime) -> dict | None:
    """Uydunun o anki enlem, boylam ve yüksekliği (WGS84)."""
    jd, fraction = jday(
        when.year, when.month, when.day, when.hour, when.minute, when.second + when.microsecond / 1e6
    )
    error, (x, y, z), velocity = sat.sgp4(jd, fraction)
    if error:
        return None
    # Uzayda sabit eksenden (TEME) Dünya ile dönen eksene: yıldız zamanı kadar döndür.
    t = (jd - 2451545.0 + fraction) / 36525
    gmst = math.radians(
        (67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t * t) / 240 % 360
    )
    lon = (math.degrees(math.atan2(y, x) - gmst) + 180) % 360 - 180
    a, e2, r = 6378.137, 0.00669437999, math.hypot(x, y)
    lat = math.atan2(z, r)
    for _ in range(6):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + n * e2 * math.sin(lat), r)
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    # Kutuplarda cos(lat) sıfıra gittiği için kararlı olan formül:
    altitude = r * math.cos(lat) + z * math.sin(lat) - a * a / n
    return {
        "lat": round(math.degrees(lat), 4),
        "lon": round(lon, 4),
        "altitude_km": round(altitude),
        "speed_kmh": round(math.hypot(*velocity) * 3600),
    }


async def _load_group(group: str) -> dict[int, tuple[str, Satrec]]:
    if group not in SATELLITE_GROUPS:
        raise LiveError("Bilinmeyen uydu grubu")
    return await cache.get(f"sat/{group}", 7200, lambda: _satellites(group))


# Resmî kurumların herkese açık canlı yayını olan uydular (NORAD numarasına göre).
LIVE_STREAMS = {25544: "https://www.nasa.gov/live/"}  # Uluslararası Uzay İstasyonu, NASA


async def satellites(group: str) -> dict:
    now = datetime.now(timezone.utc)
    items = [
        {"id": norad, "name": name, "live": LIVE_STREAMS.get(norad, ""), **place}
        for norad, (name, sat) in (await _load_group(group)).items()
        if (place := position(sat, now))
    ]
    return {"items": items, "source": "CelesTrak", "refresh": 3}


async def satellite_track(group: str, norad: int) -> list[list[float]]:
    """Uydunun bir tur boyunca yer izi."""
    entry = (await _load_group(group)).get(norad)
    if entry is None:
        raise LiveError("Uydu bulunamadı")
    sat = entry[1]
    period = 2 * math.pi / sat.no_kozai  # dakika
    now = datetime.now(timezone.utc)
    places = (position(sat, now + timedelta(minutes=period * i / 180)) for i in range(181))
    return [[p["lat"], p["lon"]] for p in places if p]


# --- Depremler -------------------------------------------------------------

TURKEY_BBOX = (35.8, 25.6, 42.3, 44.9)  # güney, batı, kuzey, doğu


def _in_turkey(lat: float, lon: float) -> bool:
    s, w, n, e = TURKEY_BBOX
    return s <= lat <= n and w <= lon <= e


def _epoch_to_iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="seconds")


async def _usgs() -> list[dict]:
    data = await fetch("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson")
    quakes = []
    for f in data["features"]:
        coords = f["geometry"]["coordinates"]
        lon, lat = coords[0], coords[1]
        depth = coords[2] if len(coords) > 2 else None
        p = f["properties"]
        if lat is None or _in_turkey(lat, lon):  # Türkiye'yi AFAD daha ayrıntılı veriyor.
            continue
        quakes.append(
            {
                "id": f"usgs{f['id']}", "lat": lat, "lon": lon, "mag": p.get("mag"),
                "place": p.get("place") or "", "depth_km": depth,
                "time": _epoch_to_iso(p["time"]) if p.get("time") else "",
                "url": p.get("url") or "", "source": "USGS",
            }
        )  # fmt: skip
    return quakes


async def _afad() -> list[dict]:
    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=24)
    fmt = "%Y-%m-%d %H:%M:%S"
    data = await fetch(
        "https://deprem.afad.gov.tr/apiv2/event/filter",
        start=start.strftime(fmt), end=end.strftime(fmt), orderby="timedesc", limit=500,
    )  # fmt: skip
    return [
        {
            "id": f"afad{q['eventID']}", "lat": float(q["latitude"]), "lon": float(q["longitude"]),
            "mag": float(q["magnitude"]), "place": q.get("location") or "",
            "depth_km": float(q["depth"]), "time": q["date"] + "+00:00",
            "url": "", "source": "AFAD",
        }
        for q in data
    ]  # fmt: skip


async def earthquakes() -> dict:
    world, turkey = await asyncio.gather(
        cache.get("quakes/usgs", 300, _usgs),
        cache.get("quakes/afad", 300, _afad),
        return_exceptions=True,
    )
    quakes, failed = [], []
    for name, result in [("USGS", world), ("AFAD", turkey)]:
        if isinstance(result, LiveError):
            failed.append(name)
        elif isinstance(result, BaseException):
            raise result
        else:
            quakes += result
    if len(failed) == 2:
        raise LiveError("Deprem kaynakları şu an yanıt vermiyor")
    quakes.sort(key=lambda q: q["time"], reverse=True)
    return {"items": quakes, "failed": failed, "source": "USGS, AFAD", "refresh": 300}


# --- Yağış radarı ----------------------------------------------------------


def radar_tiles(data: dict) -> dict:
    """RainViewer'ın son karesinden Leaflet'in kullanacağı döşeme adresini üretir."""
    frames = data.get("radar", {}).get("past", [])
    if not frames:
        raise LiveError("Radar verisi yok")
    frame = frames[-1]
    # Biçim: {host}{path}/{boyut}/{z}/{x}/{y}/{renk}/{yumuşatma}_{kar}.png — renk 4: mavi.
    url = f"{data['host']}{frame['path']}/256/{{z}}/{{x}}/{{y}}/4/1_1.png"
    return {"url": url, "time": _epoch_to_iso(frame["time"] * 1000), "source": "RainViewer", "refresh": 300}


async def radar() -> dict:
    data = await cache.get(
        "radar", 180, lambda: fetch("https://api.rainviewer.com/public/weather-maps.json")
    )
    return radar_tiles(data)
