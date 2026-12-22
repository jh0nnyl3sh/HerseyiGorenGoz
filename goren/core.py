"""Çekirdek: modül kaydı ve modülleri paralel çalıştırma."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

import httpx

from goren.targets import Target


@dataclass(frozen=True)
class Finding:
    """Tek bir bulgu. Örnek: type="A", value="93.184.216.34"."""

    type: str
    value: str
    detail: str = ""
    # "found": hesap var, "breach": sızıntı, "check": elle kontrol, "warn": uyarı
    status: str = ""
    url: str = ""  # İlgili sayfa
    domain: str = ""  # Bulgunun ait olduğu site, silme rehberiyle eşleştirmek için
    pivot: str = ""  # Yeni bir taramanın hedefi olabilecek değer


class ModuleError(Exception):
    """Modülün kullanıcıya göstermek istediği, beklenen bir hata."""


RunFunc = Callable[[Target, httpx.AsyncClient], Awaitable[list[Finding]]]


@dataclass(frozen=True)
class Module:
    name: str
    description: str
    kinds: frozenset[str]
    run: RunFunc


@dataclass
class ModuleResult:
    module: str
    description: str
    findings: list[Finding] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0


MODULES: dict[str, Module] = {}


def module(name: str, description: str, kinds: set[str]):
    """Bir fonksiyonu OSINT modülü olarak kaydeden decorator."""

    def register(func: RunFunc) -> RunFunc:
        if name in MODULES:
            raise RuntimeError(f"Aynı isimde iki modül var: {name}")
        MODULES[name] = Module(name, description, frozenset(kinds), func)
        return func

    return register


async def run_module(mod: Module, target: Target, client: httpx.AsyncClient) -> ModuleResult:
    result = ModuleResult(mod.name, mod.description)
    start = time.perf_counter()
    try:
        result.findings = await mod.run(target, client)
    except ModuleError as exc:
        result.error = str(exc)
    except httpx.TimeoutException:
        result.error = "Kaynak zamanında yanıt vermedi"
    except httpx.HTTPStatusError as exc:
        result.error = f"Kaynak HTTP {exc.response.status_code} döndürdü"
    except Exception as exc:  # Bozuk bir modül diğerlerini durdurmamalı.
        result.error = f"{type(exc).__name__}: {exc}"
    result.seconds = round(time.perf_counter() - start, 2)
    return result


def modules_for(target: Target) -> list[Module]:
    return [m for m in MODULES.values() if target.kind in m.kinds]


async def scan_stream(target: Target) -> AsyncIterator[ModuleResult]:
    """Uygun modülleri aynı anda çalıştırır, her sonucu biter bitmez verir."""
    async with httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": "osint-learning-tool/0.1"},
    ) as client:
        tasks = [asyncio.create_task(run_module(m, target, client)) for m in modules_for(target)]
        try:
            for done in asyncio.as_completed(tasks):
                yield await done
        finally:
            for task in tasks:  # Kullanıcı sayfayı kapattıysa kalan istekleri durdur.
                task.cancel()


async def scan(target: Target) -> list[ModuleResult]:
    return [result async for result in scan_stream(target)]
