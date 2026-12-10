"""Registro de trabajos del alimentador.

Cada acción de la GUI (extraer, transformar, anonimizar, aprobar, rechazar) se
registra como un trabajo con estado ``en_curso | ok | error``. La GUI lee la
lista en vivo para mostrar qué se está haciendo, y cada cierre se anota en
``datos/trabajos.jsonl`` (bitácora local, no versionada).
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import carpetas


@dataclass
class Trabajo:
    id: str
    tipo: str
    archivo: str
    estado: str = "en_curso"
    inicio: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    fin: str | None = None
    detalle: str = ""


class Trabajos:
    def __init__(self, datos: Path | None = None):
        self._datos = datos or carpetas.datos_root()
        self._lock = threading.Lock()
        self._trabajos: list[Trabajo] = []
        self._log = self._datos / "trabajos.jsonl"

    def iniciar(self, tipo: str, archivo) -> Trabajo:
        t = Trabajo(id=uuid.uuid4().hex[:8], tipo=tipo, archivo=str(archivo))
        with self._lock:
            self._trabajos.append(t)
        return t

    def cerrar(self, t: Trabajo, estado: str, detalle: str = "") -> None:
        t.estado = estado
        t.fin = datetime.now().isoformat(timespec="seconds")
        t.detalle = detalle
        try:
            self._datos.mkdir(parents=True, exist_ok=True)
            with self._lock, self._log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(t), ensure_ascii=False) + "\n")
        except OSError:
            pass  # la bitácora nunca debe romper el flujo ETL

    def listar(self) -> list[dict]:
        with self._lock:
            return [asdict(t) for t in reversed(self._trabajos)]

    def en_curso(self, tipo: str | None = None, archivo: str | None = None) -> bool:
        with self._lock:
            return any(
                t.estado == "en_curso"
                and (tipo is None or t.tipo == tipo)
                and (archivo is None or t.archivo == archivo)
                for t in self._trabajos
            )

    def ejecutar_async(self, tipo: str, archivo, fn, *args, **kwargs) -> Trabajo:
        """Lanza ``fn(*args, **kwargs)`` en un hilo y registra el trabajo."""
        t = self.iniciar(tipo, archivo)

        def run():
            try:
                r = fn(*args, **kwargs)
                self.cerrar(t, "ok", str(r) if r else "")
            except Exception as e:
                self.cerrar(t, "error", f"{type(e).__name__}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return t

    def ejecutar(self, tipo: str, archivo, fn, *args, **kwargs) -> Trabajo:
        """Versión síncrona (útil en tests y CLI)."""
        t = self.iniciar(tipo, archivo)
        try:
            r = fn(*args, **kwargs)
            self.cerrar(t, "ok", str(r) if r else "")
        except Exception as e:
            self.cerrar(t, "error", f"{type(e).__name__}: {e}")
            raise
        return t


# Singleton usado por la GUI (el módulo sobrevive entre reruns de Streamlit).
trabajos = Trabajos()
