"""Fase E — ingesta guiada de documentación hacia ``datos/sucio/``.

Cualquier material en bruto (docx, pdf, imágenes, audio, texto pegado...)
entra aquí tal cual; la conversión a texto ocurre después, en la fase T.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from ..util import destino_libre, nombre_seguro

EXT_TEXTO = {".md", ".markdown", ".txt"}


def extraer_archivo(src: Path, sucio: Path) -> Path:
    """Copia un archivo local a ``sucio/`` sin pisar uno con el mismo nombre."""
    sucio.mkdir(parents=True, exist_ok=True)
    dst = destino_libre(sucio, nombre_seguro(src.name))
    shutil.copy2(src, dst)
    return dst


def extraer_bytes(data: bytes, nombre: str, sucio: Path) -> Path:
    """Guarda en ``sucio/`` el contenido de un archivo subido por la GUI."""
    sucio.mkdir(parents=True, exist_ok=True)
    dst = destino_libre(sucio, nombre_seguro(nombre))
    dst.write_bytes(data)
    return dst


def extraer_texto(texto: str, nombre: str, sucio: Path) -> Path:
    """Guarda texto pegado en la GUI como ``.md`` en ``sucio/``."""
    sucio.mkdir(parents=True, exist_ok=True)
    nombre = nombre_seguro(nombre)
    if Path(nombre).suffix.lower() not in EXT_TEXTO:
        nombre += ".md"
    dst = destino_libre(sucio, nombre)
    dst.write_text(texto, encoding="utf-8")
    return dst
