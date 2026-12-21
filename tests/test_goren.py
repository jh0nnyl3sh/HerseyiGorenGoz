"""İnternet gerektirmeyen testler."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from goren.core import Module, ModuleError, run_module
from goren.modules.rdap import parse_rdap
from goren.modules.subdomains import clean_names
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
        ("http://8.8.8.8/", "ip", "8.8.8.8"),
        ("2001:4860:4860::8888", "ip", "2001:4860:4860::8888"),
    ],
)
def test_valid_targets(raw, kind, value):
    assert parse_target(raw) == Target(kind, value)


@pytest.mark.parametrize("raw", ["", "localhost", "999.1.1.1", "a b.com", "a..com", "http://[", "a%2f.com"])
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
    assert client.get("/api/scan", params={"target": "localhost"}).status_code == 400
    assert client.get("/", headers={"Host": "evil.com"}).status_code == 400
