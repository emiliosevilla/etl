"""Gestión de las carpetas companion del vault y de la configuración local.

Las cuatro carpetas del flujo viven en ``datos/`` junto al ejecutable (o en la
raíz del repo en desarrollo):

- ``sucio/``        — ingesta guiada (E): documentación en bruto, multiformato.
- ``transformado/`` — (T) resultado de markitdown/docling como ``.md``.
- ``cuarentena/``   — (T) ``.md`` ya anonimizado, a la espera de inspección humana.
- ``limpio/``       — (L) admitido tras la última pasada PII; copia a
                      ``archivos/entradas/`` del vault.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

NOMBRES_CARPETAS = ("sucio", "transformado", "cuarentena", "limpio")
CONFIG_FILE = "config.json"


def ejecutable_root() -> Path:
    """Base de ``datos/``: junto al .exe si está congelado, raíz del repo en desarrollo."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def datos_root() -> Path:
    # ETL_DATOS_DIR (la app Tauri la fija en el app-data del usuario) tiene prioridad.
    env = os.environ.get("ETL_DATOS_DIR")
    if env:
        return Path(env)
    return ejecutable_root() / "datos"


def carpeta(nombre: str, datos: Path | None = None) -> Path:
    """Devuelve (creándola si falta) una de las carpetas companion."""
    if nombre not in NOMBRES_CARPETAS:
        raise ValueError(f"Carpeta desconocida: {nombre!r} (usa una de {NOMBRES_CARPETAS})")
    p = (datos or datos_root()) / nombre
    p.mkdir(parents=True, exist_ok=True)
    return p


def listar(nombre: str, datos: Path | None = None) -> list[Path]:
    """Archivos de una carpeta companion, más recientes primero."""
    d = carpeta(nombre, datos)
    return sorted(
        (p for p in d.iterdir() if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def cargar_config(datos: Path | None = None) -> dict:
    f = (datos or datos_root()) / CONFIG_FILE
    if f.is_file():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def guardar_config(cfg: dict, datos: Path | None = None) -> Path:
    base = datos or datos_root()
    base.mkdir(parents=True, exist_ok=True)
    f = base / CONFIG_FILE
    f.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return f


def candidatos_vault() -> list[Path]:
    """Rutas candidatas del vault cerebro (carpeta hermana del repo por defecto)."""
    root = ejecutable_root()
    return [root.parent / "cerebro", root / "cerebro", root.parent.parent / "cerebro"]


def resolver_vault(ruta: str | None = None, datos: Path | None = None) -> Path | None:
    """Primera ruta candidato que contenga ``archivos/entradas/`` (vault válido)."""
    candidatos: list[Path] = []
    env = os.environ.get("ETL_VAULT_PATH")
    if env:
        candidatos.append(Path(env))
    if ruta:
        candidatos.append(Path(ruta))
    cfg = cargar_config(datos)
    if cfg.get("vault_path"):
        candidatos.append(Path(cfg["vault_path"]))
    candidatos.extend(candidatos_vault())
    for c in candidatos:
        if (c / "archivos" / "entradas").is_dir():
            return c.resolve()
    return None


def entradas_vault(vault: Path) -> Path:
    """Carpeta ``archivos/entradas/`` del vault (destino final de la fase L)."""
    p = vault / "archivos" / "entradas"
    p.mkdir(parents=True, exist_ok=True)
    return p
