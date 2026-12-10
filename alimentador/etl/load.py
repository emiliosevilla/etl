"""Fase L — admisión humana y carga al vault.

Sobre el ``.md`` sanitizado de ``cuarentena/`` se corre una última pasada de
detección de PII (solo detección, fail-closed):

- si hay alerta → el archivo vuelve a ``sucio/`` con un reporte de alerta;
- si no hay alerta → se mueve a ``limpio/`` y se copia a
  ``archivos/entradas/AAAA-MM-DD_slug.md`` del vault cerebro.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .. import carpetas
from ..anonimizador import core as anon
from ..util import copiar, mover, nombre_entrada


def ultima_pasada(texto: str, include_cp: bool = True) -> int:
    """PII regex residuales que quedarían fuera de placeholders (0 = limpio)."""
    return anon.count_residual_pii(texto, include_cp=include_cp)


def aprobar(
    src: Path,
    entradas: Path,
    datos: Path | None = None,
    fecha: date | None = None,
    include_cp: bool = True,
) -> dict:
    """Última pasada PII sobre un archivo de cuarentena y, si pasa, carga al vault."""
    datos = datos or carpetas.datos_root()
    texto = src.read_text(encoding="utf-8", errors="replace")
    resid = ultima_pasada(texto, include_cp=include_cp)
    if resid > 0:
        sucio = carpetas.carpeta("sucio", datos)
        dst = mover(src, sucio)
        reporte = sucio / f"{src.stem}.reporte-alerta.md"
        reporte.write_text(
            f"# ⚠️ ALERTA PII — {src.name}\n\n"
            f"PII regex residuales detectados en la última pasada: **{resid}**.\n\n"
            "El archivo vuelve a `sucio/` para revisión y reanonimización.\n",
            encoding="utf-8",
        )
        return {"resultado": "alerta", "residuales": resid, "destino": dst, "reporte": reporte}

    limpio = carpetas.carpeta("limpio", datos)
    nombre = nombre_entrada(src.stem, fecha)
    dst_limpio = mover(src, limpio, nombre)
    dst_vault = copiar(dst_limpio, entradas, nombre)
    return {
        "resultado": "admitido",
        "residuales": 0,
        "limpio": dst_limpio,
        "entradas": dst_vault,
    }


def rechazar(src: Path, datos: Path | None = None) -> Path:
    """El humano rechaza el archivo de cuarentena: vuelve a ``sucio/``."""
    datos = datos or carpetas.datos_root()
    return mover(src, carpetas.carpeta("sucio", datos))
