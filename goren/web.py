"""Yerel web arayüzü."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

import goren.modules  # noqa: F401  (modülleri kaydeder)
from goren.core import scan
from goren.targets import parse_target

app = FastAPI(title="HerseyiGorenGoz")

# DNS rebinding koruması: kötü niyetli bir site kendi domain'ini 127.0.0.1'e
# yönlendirip bu API'yi okuyamasın diye yalnızca yerel Host adlarını kabul et.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/scan")
async def api_scan(target: str):
    try:
        parsed = parse_target(target)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"target": parsed, "results": await scan(parsed)}
