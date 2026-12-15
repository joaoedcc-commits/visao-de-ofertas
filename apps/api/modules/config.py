"""Lê o arquivo .env automaticamente (procura nas pastas acima)."""
import os
from pathlib import Path


def load_env(start: Path | None = None) -> str | None:
    here = (start or Path(__file__)).resolve()
    for folder in [here, *here.parents]:
        f = folder / ".env"
        if f.is_file():
            for line in f.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return str(f)
    return None
