"""Bu klasördeki her .py dosyası otomatik yüklenir ve modüllerini kaydeder."""

import importlib
import pkgutil

for _info in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{_info.name}")
