"""İnternet gerektirmeyen testler."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from goren.core import Module, ModuleError, run_module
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
        ("http://8.8.8.8/", "ip", "8.8.8.8"),
        ("2001:4860:4860::8888", "ip", "2001:4860:4860::8888"),
    ],
)
def test_valid_targets(raw, kind, value):
    assert parse_target(raw) == Target(kind, value)


@pytest.mark.parametrize("raw", ["", "@", "@a/b", "@..", "http://localhost", "999.1.1.1", "a b.com", "a..com", "http://[", "a%2f.com"])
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


def test_web():
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/").status_code == 200
    assert client.get("/api/scan", params={"target": "a b"}).status_code == 400
    assert client.get("/", headers={"Host": "evil.com"}).status_code == 400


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
