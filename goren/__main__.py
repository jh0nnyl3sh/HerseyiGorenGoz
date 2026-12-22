"""Kullanım:
  python -m goren example.com     domain veya IP
  python -m goren kullaniciadi    kullanıcı adı
  python -m goren "@ahmet.y"      nokta içeren kullanıcı adı (PowerShell'de tırnak şart)
  python -m goren ad@example.com  e-posta
  python -m goren 05321234567     telefon
  python -m goren web             web arayüzü: http://127.0.0.1:8000
"""

import asyncio
import sys

import goren.modules  # noqa: F401  (modülleri kaydeder)
from goren.core import scan
from goren.targets import parse_target


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "web":
        import uvicorn

        # 127.0.0.1: arayüze yalnızca bu bilgisayardan erişilebilir.
        uvicorn.run("goren.web:app", host="127.0.0.1", port=8000)
        return 0

    try:
        target = parse_target(sys.argv[1])
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    print(f"Hedef: {target.value} ({target.kind})")
    for result in asyncio.run(scan(target)):
        print(f"\n== {result.description} [{result.seconds} sn]")
        if result.error:
            print(f"  HATA: {result.error}")
        elif not result.findings:
            print("  Sonuç yok")
        for f in result.findings:
            print(f"  {f.type:<16} {f.value}" + (f"  ({f.detail})" if f.detail else ""))
    return 0


if __name__ == "__main__":
    # Windows'ta çıktı dosyaya yönlendirilince Türkçe karakterler bozulmasın.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
