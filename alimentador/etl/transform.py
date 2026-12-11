"""Fase T — transformación multiformato a .md y anonimización hacia cuarentena.

1. ``convertir_a_md`` pasa el archivo de ``sucio/`` a ``transformado/`` como
   ``.md`` usando **kreuzberg** (Rust nativo: PDF, Office, HTML, imágenes con
   OCR, audio…). Así el PII oculto en imágenes, audio, etc. no puede colarse:
   solo sobrevive lo convertible a texto plano.
2. ``anonimizar_md`` corre el motor de anonimización sobre ese ``.md`` y deja
   el producto sanitizado en ``cuarentena/``.

kreuzberg se importa de forma lazy: el módulo carga sin él y, si falta o falla
sobre un formato, se genera un stub de aviso para revisión humana (fail-safe).
"""
from __future__ import annotations

from pathlib import Path

from .. import carpetas
from ..anonimizador import core as anon
from ..util import destino_libre
from .extract import EXT_TEXTO


def _kreuzberg_a_md(src: Path) -> str:
    from kreuzberg import extract_file_sync

    res = extract_file_sync(str(src))
    return res.content or ""


def _convertir_con_libreria(src: Path, ext: str) -> str:
    try:
        return _kreuzberg_a_md(src)
    except ImportError:
        error = "kreuzberg no instalado (pip install kreuzberg)"
    except Exception as e:
        error = f"kreuzberg falló sobre {src.suffix or 'archivo'}: {type(e).__name__}: {e}"
    # Fail-safe: nunca se pierde el archivo — queda como stub para el humano.
    return (
        "# ⚠️ Formato no convertible a texto en modo offline\n\n"
        f"- Archivo: `{src.name}`\n"
        f"- {error}\n"
        "\n> Revisar manualmente en cuarentena antes de admitirlo.\n"
    )


def convertir_a_md(src: Path, dst_dir: Path) -> Path:
    """Convierte ``src`` (cualquier formato) a ``dst_dir/<stem>.md``."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    if ext in EXT_TEXTO:
        texto = src.read_text(encoding="utf-8", errors="replace")
    else:
        texto = _convertir_con_libreria(src, ext)
    dst = destino_libre(dst_dir, src.stem + ".md")
    dst.write_text(texto, encoding="utf-8")
    return dst


def anonimizar_md(src: Path, dst_dir: Path, ner=None, include_cp: bool = True) -> dict:
    """Anonimiza un ``.md`` de ``transformado/`` y lo deja en ``cuarentena/``."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    texto = src.read_text(encoding="utf-8", errors="replace")
    res = anon.analizar_texto(texto, ner=ner, include_cp=include_cp)
    dst = destino_libre(dst_dir, src.name)
    dst.write_text(res.texto_anonimizado, encoding="utf-8")
    return {
        "origen": src,
        "salida": dst,
        "residuales": res.residuales,
        "entidades": res.entidades,
    }


def transformar(src_sucio: Path, datos: Path | None = None, ner=None) -> dict:
    """T completa: ``sucio/`` → ``transformado/`` (.md) → ``cuarentena/`` (sanitizado)."""
    datos = datos or carpetas.datos_root()
    md = convertir_a_md(src_sucio, carpetas.carpeta("transformado", datos))
    res = anonimizar_md(md, carpetas.carpeta("cuarentena", datos), ner=ner)
    res["md"] = md
    return res
