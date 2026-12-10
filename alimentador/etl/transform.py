"""Fase T — transformación multiformato a .md y anonimización hacia cuarentena.

1. ``convertir_a_md`` pasa el archivo de ``sucio/`` a ``transformado/`` como
   ``.md`` usando docling (PDF) o markitdown (resto). Así el PII oculto en
   imágenes, audio, etc. no puede colarse: solo sobrevive lo convertible a
   texto plano.
2. ``anonimizar_md`` corre el motor de anonimización sobre ese ``.md`` y deja
   el producto sanitizado en ``cuarentena/``.

Las librerías pesadas (markitdown, docling) se importan de forma lazy: el
módulo carga sin ellas y solo falla si se intenta convertir un formato que
las necesita.
"""
from __future__ import annotations

from pathlib import Path

from .. import carpetas
from ..anonimizador import core as anon
from ..util import destino_libre
from .extract import EXT_TEXTO


def _markitdown_a_md(src: Path) -> str:
    from markitdown import MarkItDown

    res = MarkItDown().convert(str(src))
    return res.text_content or ""


def _docling_a_md(src: Path) -> str:
    from docling.document_converter import DocumentConverter

    res = DocumentConverter().convert(str(src))
    return res.document.export_to_markdown()


def _convertir_con_libreria(src: Path, ext: str) -> str:
    errores: list[str] = []
    if ext == ".pdf":
        try:
            return _docling_a_md(src)
        except ImportError:
            errores.append("docling no instalado (instala el extra 'pdf')")
        except Exception as e:
            errores.append(f"docling falló: {e}")
    try:
        return _markitdown_a_md(src)
    except ImportError:
        errores.append("markitdown no instalado")
    except Exception as e:
        errores.append(f"markitdown falló: {e}")
    # Fail-safe: nunca se pierde el archivo — queda como stub para el humano.
    return (
        "# ⚠️ Formato no convertible a texto en modo offline\n\n"
        f"- Archivo: `{src.name}`\n"
        + "\n".join(f"- {e}" for e in errores)
        + "\n\n> Revisar manualmente en cuarentena antes de admitirlo.\n"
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
