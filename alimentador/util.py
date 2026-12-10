"""Utilidades compartidas: slugs, nombres de archivo y destinos sin colisión."""
from __future__ import annotations

import re
import shutil
import unicodedata
from datetime import date
from pathlib import Path


def slugify(nombre: str) -> str:
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:80] or "documento"


def nombre_seguro(nombre: str) -> str:
    """Nombre de archivo saneado (conserva la extensión)."""
    p = Path(Path(nombre).name)
    stem = slugify(p.stem)
    return f"{stem}{p.suffix}" if p.suffix else stem


def nombre_entrada(stem: str, fecha: date | None = None) -> str:
    """Nomenclatura del vault: ``AAAA-MM-DD_slug.md``."""
    fecha = fecha or date.today()
    return f"{fecha.isoformat()}_{slugify(stem)}.md"


def destino_libre(dst_dir: Path, nombre: str) -> Path:
    """``dst_dir/nombre``; si existe, añade ``-1``, ``-2``... antes de la extensión."""
    p = dst_dir / nombre
    if not p.exists():
        return p
    i = 1
    while True:
        cand = dst_dir / f"{p.stem}-{i}{p.suffix}"
        if not cand.exists():
            return cand
        i += 1


def mover(src: Path, dst_dir: Path, nombre: str | None = None) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = destino_libre(dst_dir, nombre or src.name)
    shutil.move(str(src), str(dst))
    return dst


def copiar(src: Path, dst_dir: Path, nombre: str | None = None) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = destino_libre(dst_dir, nombre or src.name)
    shutil.copy2(src, dst)
    return dst
