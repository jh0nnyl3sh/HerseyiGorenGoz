"""Yerel web arayüzü."""

import json
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

import goren.modules  # noqa: F401  (modülleri kaydeder)
from goren import cameras, footprint, history, live
from goren.core import modules_for, scan_stream
from goren.targets import parse_target

STATIC = Path(__file__).parent / "static"
# Tarayıcıya yalnızca bu kaynaklara izin ver. Sayfaya sızan bir betik çalışamaz,
# veriyi başka bir adrese gönderemez.
CSP = "; ".join(
    [
        "default-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: https://tile.openstreetmap.org https://weathercam.digitraffic.fi"
        " https://s3-eu-west-1.amazonaws.com https://trafficnz.info https://www.drivebc.ca"
        " https://tdcctv.data.one.gov.hk https://www.vegagerdin.is https://images.data.gov.sg"
        " https://*.windy.com https://tilecache.rainviewer.com",
        "connect-src 'self' https://api.pwnedpasswords.com",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

app = FastAPI(title="HerseyiGorenGoz", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    # CSRF koruması: başka bir site bu API'ye tarama ya da silme isteği gönderemesin.
    origin = request.headers.get("origin")
    if request.method != "GET" and origin and origin != f"http://{request.headers.get('host')}":
        return JSONResponse({"detail": "Yabancı kaynaktan istek"}, 403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Statik dosyalar (css/js) önbelleğe alınmasın ki her değişiklik anında görünsün.
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/static") else "no-cache"
    return response


# DNS rebinding koruması: kötü niyetli bir site kendi domain'ini 127.0.0.1'e
# yönlendirip bu API'yi okuyamasın diye yalnızca yerel Host adlarını kabul et.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(live.LiveError)
async def live_error(request: Request, exc: live.LiveError):
    return JSONResponse({"detail": str(exc)}, 502)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


class ScanRequest(BaseModel):
    target: str


class PlanRequest(BaseModel):
    scans: list[int]


@app.post("/api/scan")
async def api_scan(body: ScanRequest):
    """Her satırı ayrı bir JSON olan akış: başlangıç, modül sonuçları, bitiş."""
    try:
        target = parse_target(body.target)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None

    async def events():
        names = [{"module": m.name, "description": m.description} for m in modules_for(target)]
        yield {"event": "start", "target": asdict(target), "modules": names}
        results = []
        async for result in scan_stream(target):
            results.append(asdict(result))
            yield {"event": "result", "result": results[-1]}
        scan_id = history.save(target.kind, target.value, results)
        yield {"event": "done", "id": scan_id, "diff": history.get(scan_id)["diff"]}

    async def lines():
        async for event in events():
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.get("/api/history")
def api_history():
    return history.list_scans()


@app.get("/api/history/{scan_id}")
def api_history_item(scan_id: int):
    if (scan := history.get(scan_id)) is None:
        raise HTTPException(404, "Kayıt bulunamadı")
    return scan


@app.delete("/api/history/{scan_id}", status_code=204)
def api_history_delete(scan_id: int):
    history.delete(scan_id)


@app.delete("/api/history", status_code=204)
def api_history_clear():
    history.delete()


@app.post("/api/plan")
def api_plan(body: PlanRequest):
    scans = [scan for i in body.scans if (scan := history.get(i))]
    return footprint.build_plan([r for scan in scans for r in scan["results"]])


@app.get("/api/guide")
def api_guide(q: str = Query(max_length=100)):
    return footprint.search_guide(q)


@app.get("/api/live/aircraft")
async def api_aircraft(
    south: float = Query(ge=-90, le=90),
    west: float = Query(ge=-180, le=180),
    north: float = Query(ge=-90, le=90),
    east: float = Query(ge=-180, le=180),
):
    return await live.aircraft(south, west, north, east)


@app.get("/api/live/ships")
async def api_ships():
    return await live.ships()


@app.get("/api/live/satellites")
async def api_satellites(group: str = "stations"):
    return await live.satellites(group)


@app.get("/api/live/satellites/{group}/{norad}/track")
async def api_track(group: str, norad: int):
    return await live.satellite_track(group, norad)


@app.get("/api/live/cameras")
async def api_cameras():
    return await cameras.public_cameras()


@app.get("/api/live/windy")
async def api_windy(
    south: float = Query(ge=-90, le=90),
    west: float = Query(ge=-180, le=180),
    north: float = Query(ge=-90, le=90),
    east: float = Query(ge=-180, le=180),
):
    return await cameras.windy(south, west, north, east)


@app.get("/api/live/earthquakes")
async def api_earthquakes():
    return await live.earthquakes()


@app.get("/api/live/radar")
async def api_radar():
    return await live.radar()


@app.get("/api/myip")
async def api_myip():
    """Kullanıcının genel IP adresi. Yalnızca kendi bağlantısını taraması için; kaydedilmez."""
    try:
        data = await live.fetch("https://api.ipify.org", format="json")
    except Exception:
        raise HTTPException(502, "Genel IP adresi alınamadı") from None
    return {"ip": data["ip"]}
