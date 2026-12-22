"""İnternet gerektirmeyen testler."""

import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from goren import cameras, config, core, footprint, history, live
from goren.core import Finding, Module, ModuleError, run_module
from goren.modules.email import parse_breaches
from goren.modules.phone import phone
from goren.modules.rdap import parse_rdap
from goren.modules.subdomains import clean_names
from goren.modules.username import check, classify, load_sites, profile_url, verified_check
from goren.targets import Target, parse_target
from goren.web import app


@pytest.mark.parametrize(
    "raw, kind, value",
    [
        ("example.com", "domain", "example.com"),
        (" https://WWW.Example.com:443/yol?a=1 ", "domain", "www.example.com"),
        ("example.com.", "domain", "example.com"),
        ("çiçek.com", "domain", "xn--iek-1lab.com"),
        ("8.8.8.8", "ip", "8.8.8.8"),
        ("ahmet_y", "username", "ahmet_y"),
        ("@ahmet.y", "username", "ahmet.y"),
        ("@05321234567", "username", "05321234567"),
        (" Ahmet.Y+x@Example.com ", "email", "ahmet.y+x@example.com"),
        ("0532 123 45 67", "phone", "+905321234567"),
        ("+90 (532) 123-45-67", "phone", "+905321234567"),
        ("+44 20 7946 0958", "phone", "+442079460958"),
        ("http://8.8.8.8/", "ip", "8.8.8.8"),
        ("2001:4860:4860::8888", "ip", "2001:4860:4860::8888"),
    ],
)
def test_valid_targets(raw, kind, value):
    assert parse_target(raw) == Target(kind, value)


@pytest.mark.parametrize("raw", ["", "@", "@a/b", "@..", "http://localhost", "999.1.1.1", "a b.com", "a..com", "http://[", "a%2f.com", "a@b", "a b@c.com", "a@b@c.com", "0000000000"])
def test_invalid_targets(raw):
    with pytest.raises(ValueError):
        parse_target(raw)


def test_clean_names():
    names = ["*.a.example.com", "A.example.com", "evil-example.com", "example.com"]
    assert [f.value for f in clean_names(names, "example.com")] == ["a.example.com"]


def test_rdap_entity_name():
    data = {"entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Acme"]]]}]}
    (finding,) = parse_rdap(data)
    assert (finding.value, finding.detail) == ("Acme", "registrar")


@pytest.mark.parametrize("exc, expected", [(ModuleError("yok"), "yok"), (KeyError("x"), "KeyError: 'x'")])
def test_broken_module_is_isolated(exc, expected):
    async def broken(target, client):
        raise exc

    mod = Module("m", "M", frozenset({"domain"}), broken)
    assert asyncio.run(run_module(mod, Target("domain", "example.com"), None)).error == expected


@pytest.fixture
def web(tmp_path, monkeypatch):
    """Geçici veritabanı ve internete çıkmayan tek bir sahte modülle web istemcisi."""

    async def fake(target, client):
        return [Finding("A", "1.2.3.4", pivot="1.2.3.4")]

    monkeypatch.setattr(history, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(core, "MODULES", {"m": Module("m", "M", frozenset({"domain"}), fake)})
    return TestClient(app, base_url="http://127.0.0.1")


def test_web_scan_and_history(web):
    for _ in range(2):
        response = web.post("/api/scan", json={"target": "example.com"})
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [e["event"] for e in events] == ["start", "result", "done"]
    assert events[-1]["diff"]["added"] == events[-1]["diff"]["removed"] == []

    scans = web.get("/api/history").json()
    assert [(s["value"], s["count"]) for s in scans] == [("example.com", 1)] * 2
    assert web.delete(f"/api/history/{scans[0]['id']}").status_code == 204
    assert web.get(f"/api/history/{scans[0]['id']}").status_code == 404
    assert web.delete("/api/history").status_code == 204
    assert web.get("/api/history").json() == []


def test_web_protection(web):
    page = web.get("/")
    assert page.status_code == 200
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    assert web.post("/api/scan", json={"target": "a b"}).status_code == 400
    assert web.get("/", headers={"Host": "evil.com"}).status_code == 400
    evil = {"Origin": "https://evil.com"}
    assert web.delete("/api/history", headers=evil).status_code == 403
    assert web.post("/api/scan", json={"target": "a.com"}, headers=evil).status_code == 403


SITE = {
    "name": "S", "uri_check": "https://s.test/{account}", "cat": "social",
    "e_code": 200, "e_string": "profile", "m_code": 404, "m_string": "not found",
}  # fmt: skip


@pytest.mark.parametrize(
    "status, body, expected",
    [(200, "profile", True), (404, "not found", False), (404, "yeni metin", False), (403, "captcha", None), (200, "login", None)],
)
def test_classify(status, body, expected):
    assert classify(SITE, status, body) is expected


@pytest.mark.parametrize("always_yes, expected", [(False, True), (True, None)])
def test_false_positive_is_dropped(always_yes, expected):
    def handler(request):
        if always_yes or request.url.path == "/ahmet":
            return httpx.Response(200, text="profile")
        return httpx.Response(404, text="not found")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await verified_check(SITE, "ahmet", client, asyncio.Semaphore(1))

    assert asyncio.run(go()) is expected


def test_site_data():
    sites = load_sites()
    assert len(sites) > 500
    assert profile_url(SITE | {"strip_bad_char": "."}, "a.b") == "https://s.test/ab"


@pytest.mark.parametrize("wall, expected", [(False, False), (True, None)])
def test_popular_site_login_wall_is_not_reported_as_missing(wall, expected):
    site = SITE | {"name": "Instagram", "known": ["cristiano"]}

    def handler(request):
        if not wall and request.url.path == "/cristiano":
            return httpx.Response(200, text="profile")
        return httpx.Response(404, text="not found")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await verified_check(site, "ahmet", client, asyncio.Semaphore(1))

    assert asyncio.run(go()) is expected


def test_login_redirect_is_unknown():
    site = SITE | {"m_code": 302, "m_string": ""}
    transport = httpx.MockTransport(
        lambda request: httpx.Response(302, headers={"Location": "https://s.test/login/"})
    )

    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await check(site, "ahmet", client)

    assert asyncio.run(go()) is None


def test_phone_is_offline():
    findings = asyncio.run(phone(Target("phone", "+905321234567"), None))
    values = {f.type: f.value for f in findings}
    assert values["Hat türü"] == "Cep telefonu"
    assert values["Ülke"] == "Türkiye"


BREACH = {"breach": "X", "domain": "instagram.com", "xposed_date": "2020",
          "xposed_data": "Email addresses;Passwords", "password_risk": "plaintext"}  # fmt: skip


def test_breaches():
    (finding,) = parse_breaches({"ExposedBreaches": {"breaches_details": [BREACH]}})
    assert finding.detail == "Sızan: E-posta, Parola (parolalar düz metin)"
    assert parse_breaches({"ExposedBreaches": None}) == []


def test_plan_merges_account_and_breach():
    results = [
        {"findings": [
            {"type": "Instagram", "value": "u", "detail": "", "status": "found", "domain": "www.instagram.com"},
            {"type": "GitHub", "value": "g", "detail": "", "status": "found", "domain": "github.com"},
            {"type": "Reddit", "value": "r", "detail": "", "status": "check", "domain": "reddit.com"},
            {"type": "Sızıntı", "value": "X", "detail": "Sızan: Parola", "status": "breach", "domain": "instagram.com"},
        ]}
    ]  # fmt: skip
    plan = footprint.build_plan(results)
    assert [(s["name"], s["priority"], len(s["reasons"])) for s in plan] == [("Instagram", 3, 2), ("GitHub", 1, 1)]
    assert plan[0]["guide"]["url"].startswith("https://")


def test_diff_ignores_failed_modules():
    def result(name, values, error=None):
        findings = [{"type": "A", "value": v, "status": ""} for v in values]
        return {"module": name, "error": error, "findings": findings}

    old = [result("dns", ["1", "2"]), result("crtsh", ["x"])]
    new = [result("dns", ["2", "3"]), result("crtsh", [], "HTTP 502")]
    changes = history.diff(old, new)
    assert changes == {"added": [{"type": "A", "value": "3"}], "removed": [{"type": "A", "value": "1"}]}


def test_satellite_position():
    """Yer durağan uydu ekvatorda, ~35.786 km yükseklikte ve sabit boylamda kalmalı."""
    sat = live.Satrec()
    live.omm.initialize(sat, {
        "OBJECT_ID": "2020-001A", "EPOCH": "2026-01-01T00:00:00.000000", "MEAN_MOTION": 1.00273791,
        "ECCENTRICITY": 0.00001, "INCLINATION": 0.01, "RA_OF_ASC_NODE": 0, "ARG_OF_PERICENTER": 0,
        "MEAN_ANOMALY": 0, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U", "NORAD_CAT_ID": 1,
        "ELEMENT_SET_NO": 1, "REV_AT_EPOCH": 1, "BSTAR": 0, "MEAN_MOTION_DOT": 0, "MEAN_MOTION_DDOT": 0,
    })  # fmt: skip
    first = live.position(sat, datetime(2026, 1, 1, 0, tzinfo=timezone.utc))
    later = live.position(sat, datetime(2026, 1, 1, 9, tzinfo=timezone.utc))
    # 1 Ocak 2026 00:00 UTC'de Greenwich yıldız zamanı ~100.7 derece.
    assert first["lon"] == pytest.approx(-100.7, abs=0.5)
    assert later["lon"] == pytest.approx(first["lon"], abs=0.3)
    assert abs(first["lat"]) < 0.1
    assert first["altitude_km"] == pytest.approx(35786, abs=30)


def test_cache_serves_stale_data_and_backs_off():
    calls = []

    async def good():
        return "veri"

    async def bad():
        calls.append(1)
        raise httpx.ConnectError("yok")

    async def go():
        cache = live.Cache()
        assert await cache.get("k", 0.01, good) == "veri"
        await asyncio.sleep(0.02)
        assert await cache.get("k", 0.01, bad) == "veri"
        for _ in range(3):
            with pytest.raises(live.LiveError):
                await cache.get("baska", 1, bad)
        assert len(calls) == 2  # Hata veren kaynak hemen yeniden denenmez.

    asyncio.run(go())


def test_cameras_at_same_place_are_merged():
    a = cameras.camera("1", 49.1, -122.4, "Doğu", "x", ["a"])
    b = cameras.camera("2", 49.1, -122.4, "Batı", "x", ["b"])
    c = cameras.camera("3", 49.2, -122.4, "Uzak", "x", ["c"])
    assert [x["images"] for x in cameras.merge([a, b, c])] == [["a", "b"], ["c"]]


def test_one_broken_camera_source_does_not_hide_others(monkeypatch):
    async def good():
        return [cameras.camera("1", 1, 2, "A", "x", ["a"])]

    async def bad():
        raise httpx.ConnectError("yok")

    monkeypatch.setattr(cameras, "cache", live.Cache())
    monkeypatch.setattr(cameras, "SOURCES", {"İyi": (good, 60), "Bozuk": (bad, 60)})
    data = asyncio.run(cameras.public_cameras())
    assert len(data["items"]) == 1
    assert data["failed"] == ["Bozuk"]


def test_config_reads_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("WINDY_API_KEY", raising=False)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    assert config.get("WINDY_API_KEY") == ""
    config.ENV_FILE.write_text("# not\nWINDY_API_KEY = 'abc=1'\n", encoding="utf-8-sig")
    assert config.get("WINDY_API_KEY") == "abc=1"


def test_windy(monkeypatch):
    """Belgelenen yanıt biçimiyle; gerçek anahtar gerektirmez."""
    seen = []

    def handler(request):
        seen.append(request)
        if request.headers["x-windy-api-key"] != "iyi":
            return httpx.Response(403, json={})
        cam = {
            "webcamId": 5, "title": "Kız Kulesi", "status": "active",
            "images": {"current": {"preview": "https://images.windy.com/5.jpg?token=x"}},
            "location": {"latitude": 41.02, "longitude": 29.0},
            "urls": {"detail": "https://windy.com/webcams/5"},
        }  # fmt: skip
        return httpx.Response(200, json={"total": 2, "webcams": [cam, cam | {"status": "disabled"}]})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        cameras.httpx, "AsyncClient", lambda **k: client(transport=httpx.MockTransport(handler), **k)
    )
    monkeypatch.setattr(cameras, "cache", live.Cache())
    key = ""
    monkeypatch.setattr(config, "get", lambda name: key)
    area = (40.55, 28.33, 41.31, 29.99)
    assert asyncio.run(cameras.windy(*area))["missing_key"]
    assert not seen
    key = "iyi"
    (item,) = asyncio.run(cameras.windy(*area))["items"]
    assert (item["name"], item["page"]) == ("Kız Kulesi", "https://windy.com/webcams/5")
    assert seen[0].url.params["bbox"] == "41.4,30.0,40.4,28.2"  # kuzey, doğu, güney, batı
    key = "gecersiz"
    monkeypatch.setattr(cameras, "cache", live.Cache())
    with pytest.raises(live.LiveError, match="anahtarı"):
        asyncio.run(cameras.windy(*area))


def test_iss_gets_official_live_stream(monkeypatch):
    sat = live.Satrec()
    live.omm.initialize(sat, {
        "OBJECT_ID": "1998-067A", "EPOCH": "2026-01-01T00:00:00.000000", "MEAN_MOTION": 15.5,
        "ECCENTRICITY": 0.0006, "INCLINATION": 51.6, "RA_OF_ASC_NODE": 90, "ARG_OF_PERICENTER": 150,
        "MEAN_ANOMALY": 200, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U", "NORAD_CAT_ID": 25544,
        "ELEMENT_SET_NO": 1, "REV_AT_EPOCH": 1, "BSTAR": 0, "MEAN_MOTION_DOT": 0, "MEAN_MOTION_DDOT": 0,
    })  # fmt: skip

    async def fake_group(group):
        return {25544: ("ISS (ZARYA)", sat), 99999: ("BAŞKA UYDU", sat)}

    monkeypatch.setattr(live, "_load_group", fake_group)
    items = {i["name"]: i for i in asyncio.run(live.satellites("stations"))["items"]}
    assert items["ISS (ZARYA)"]["live"].startswith("https://www.nasa.gov/")
    assert items["BAŞKA UYDU"]["live"] == ""


def test_internetdb_warns_about_exposed_camera():
    from goren.modules.internetdb import camera_warning, parse_internetdb
    assert camera_warning({"ports": [80, 443]}) is None
    warn = camera_warning({"ports": [80, 554], "cpes": ["cpe:/a:hikvision:firmware"], "tags": []})
    assert warn.status == "breach" and "554" in warn.detail and "hikvision" in warn.detail
    # Uyarı sonuç listesinin başında gelir.
    assert parse_internetdb({"ports": [554]})[0].type == "Kamera açık olabilir"


def test_usgs_skips_turkey_and_normalizes_time():
    from goren import live
    feature = lambda eid, lon, lat: {
        "id": eid, "properties": {"mag": 5.0, "place": "X", "time": 1797957479594, "url": "u"},
        "geometry": {"coordinates": [lon, lat, 10]},
    }  # fmt: skip
    monkey = {"features": [feature("a", 67.6, -1.3), feature("b", 35.0, 39.0)]}  # ikincisi Türkiye

    async def fake(url, **k):
        return monkey

    import goren.live as L
    orig = L.fetch
    L.fetch = fake
    try:
        quakes = asyncio.run(L._usgs())
    finally:
        L.fetch = orig
    assert [q["id"] for q in quakes] == ["usgsa"]
    assert quakes[0]["time"].endswith("+00:00") and quakes[0]["source"] == "USGS"


def test_radar_builds_tile_url():
    from goren import live
    data = {"host": "https://tilecache.rainviewer.com", "radar": {"past": [
        {"time": 1797960000, "path": "/v2/radar/abc"}, {"time": 1797960600, "path": "/v2/radar/def"}]}}
    frame = live.radar_tiles(data)
    assert frame["url"] == "https://tilecache.rainviewer.com/v2/radar/def/256/{z}/{x}/{y}/4/1_1.png"
    with pytest.raises(live.LiveError):
        live.radar_tiles({"host": "h", "radar": {"past": []}})


def test_myip_endpoint(web, monkeypatch):
    async def fake_fetch(url, **params):
        assert "ipify" in url
        return {"ip": "203.0.113.9"}

    monkeypatch.setattr(live, "fetch", fake_fetch)
    assert web.get("/api/myip").json() == {"ip": "203.0.113.9"}


@pytest.mark.parametrize(
    "raw, value",
    [("Ahmet Yılmaz", "Ahmet Yılmaz"), ("  Ayşe   Demir ", "Ayşe Demir"),
     ("Mehmet Can Öztürk", "Mehmet Can Öztürk"), ("o'brien mctavish", "o'brien mctavish")],
)
def test_name_targets(raw, value):
    assert parse_target(raw) == Target("name", value)


@pytest.mark.parametrize("raw", ["a b", "123 456", "x"])
def test_single_letters_or_numbers_are_not_names(raw):
    target = None
    try:
        target = parse_target(raw)
    except ValueError:
        pass
    assert target is None or target.kind != "name"


def test_username_candidates_from_name():
    from goren.modules.person import usernames
    cands = usernames("Ahmet Yılmaz")
    assert "ahmetyilmaz" in cands and "ahmet.yilmaz" in cands
    assert "ayilmaz" in cands and "yilmazahmet" in cands
    assert all(2 <= len(c) <= 30 for c in cands)


def test_name_modules_build_links_and_pivots():
    from goren.modules.person import name_links, name_usernames
    links = asyncio.run(name_links(Target("name", "Ahmet Yılmaz"), None))
    urls = [f.url for f in links if f.url]
    assert any("google.com" in u for u in urls) and any("linkedin.com" in u for u in urls)
    assert all(u.startswith("https://") for u in urls)
    assert any(f.status == "warn" for f in links)  # "aynı ad aynı kişi değil" uyarısı

    pivots = [f.pivot for f in asyncio.run(name_usernames(Target("name", "Ahmet Yılmaz"), None))]
    assert "ahmetyilmaz" in pivots
    assert "@ahmet.yilmaz" in pivots  # noktalı adlar @ ile kullanıcı adı olarak taranır
