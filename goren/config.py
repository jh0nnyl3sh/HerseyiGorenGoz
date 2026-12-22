"""İsteğe bağlı ayarlar. Proje klasöründeki .env dosyasından ya da ortam değişkeninden okunur.

.env dosyası .gitignore içindedir, repoya girmez. Anahtarları asla koda yazma.
"""

import os
from pathlib import Path

ENV_FILE = Path(__file__).parent.parent / ".env"


def get(name: str) -> str:
    if value := os.environ.get(name, "").strip():
        return value
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() == name:
                return value.strip().strip("\"'")
    return ""
