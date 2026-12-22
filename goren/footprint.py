"""Tarama sonuçlarından hesap silme planı çıkarır (JustDeleteMe rehberiyle)."""

import json
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "jdm-sites.json"
PRIORITY = {3: "Önce", 2: "Sonra", 1: "Fırsat bulunca"}


@lru_cache
def _guide() -> tuple[list[dict], dict[str, dict]]:
    sites = []
    for s in json.loads(DATA_FILE.read_text(encoding="utf-8")):
        if s["url"].startswith(("https://", "http://")):
            sites.append(
                {
                    "name": s["name"],
                    "url": s["url"],
                    "difficulty": s["difficulty"],
                    "notes": s.get("notes_tr") or s.get("notes") or "",
                    "email": s.get("email") or "",
                    "domains": s["domains"],
                }
            )
    return sites, {d: s for s in sites for d in s["domains"]}


def find_guide(domain: str) -> dict | None:
    """'www.youtube.com' için sırayla www.youtube.com, youtube.com adreslerine bakar."""
    labels = domain.lower().split(".")
    for i in range(len(labels) - 1):
        if site := _guide()[1].get(".".join(labels[i:])):
            return site
    return None


def search_guide(text: str, limit: int = 20) -> list[dict]:
    text = text.strip().lower()
    if not text:
        return []
    hits = [
        s for s in _guide()[0] if text in s["name"].lower() or any(text in d for d in s["domains"])
    ]
    hits.sort(key=lambda s: (not s["name"].lower().startswith(text), len(s["name"])))
    return hits[:limit]


def build_plan(results: list[dict]) -> list[dict]:
    """Aynı siteye ait hesap ve sızıntıları tek adımda birleştirir, önem sırasına dizer."""
    steps: dict[str, dict] = {}
    for finding in (f for r in results for f in r["findings"]):
        status, domain = finding.get("status"), finding.get("domain", "")
        if status not in ("found", "breach") or "." not in domain:
            continue
        guide = find_guide(domain)
        key = guide["name"] if guide else domain.removeprefix("www.")
        step = steps.setdefault(
            key, {"name": key, "domain": domain, "guide": guide, "reasons": [], "priority": 1}
        )
        if status == "breach":
            step["reasons"].append(f"{finding['value']}. {finding['detail']}")
            step["priority"] = max(step["priority"], 3 if "Parola" in finding["detail"] else 2)
        else:
            step["reasons"].append(f"Hesap bulundu: {finding['value']}")
    ordered = sorted(steps.values(), key=lambda s: (-s["priority"], s["name"].lower()))
    return [s | {"label": PRIORITY[s["priority"]]} for s in ordered]
