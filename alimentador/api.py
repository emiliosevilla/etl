"""Servidor HTTP ligero (solo stdlib) que expone el alimentador ETL como API
REST y sirve la GUI vanilla de ``alimentador/web/``.

Endpoints:

- ``GET  /``                 GUI (index.html) + estáticos (app.js, style.css)
- ``GET  /api/carpetas``     ``{carpeta: [{nombre, size, mtime}, ...]}``
- ``GET  /api/archivo?carpeta=&nombre=``  contenido de texto del archivo
- ``GET  /api/trabajos``     lista de trabajos (en_curso | ok | error)
- ``GET  /api/config``       ``{vault_path, vault_ok, vault}``
- ``POST /api/config``       ``{vault_path}``
- ``POST /api/extraer``      JSON ``{nombre, texto}`` o binario con header
                             ``X-Nombre-Archivo`` → ``sucio/``
- ``POST /api/transformar``  ``{nombre}`` (en sucio/)     → T completa
- ``POST /api/anonimizar``   ``{nombre}`` (en transformado/)
- ``POST /api/aprobar``      ``{nombre}`` (en cuarentena/) → L
- ``POST /api/rechazar``     ``{nombre}`` (en cuarentena/) → sucio/

Las fases largas corren en hilos aparte vía ``trabajos``; la GUI sondea
``/api/trabajos``.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import carpetas
from .etl import extract, load, transform
from .trabajos import Trabajos

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 200 * 1024 * 1024  # 200 MB por archivo subido

trabajos = Trabajos()
_ner_cache = None


def _ner():
    """Carga el NER local una sola vez; None si no está disponible."""
    global _ner_cache
    if _ner_cache is None:
        from .anonimizador import core as anon

        _ner_cache = anon.load_ner() or False
    return _ner_cache or None


def _seguro(nombre: str) -> bool:
    """Solo nombres de archivo planos, sin rutas."""
    return bool(nombre) and Path(nombre).name == nombre and nombre not in (".", "..")


def _buscar(carpeta: str, nombre: str) -> Path:
    if carpeta not in carpetas.NOMBRES_CARPETAS:
        raise ValueError(f"carpeta desconocida: {carpeta}")
    if not _seguro(nombre):
        raise ValueError("nombre de archivo no válido")
    p = carpetas.carpeta(carpeta) / nombre
    if not p.is_file():
        raise FileNotFoundError(f"{carpeta}/{nombre} no existe")
    return p


def _entradas() -> Path | None:
    vault = carpetas.resolver_vault()
    return carpetas.entradas_vault(vault) if vault else None


class Handler(BaseHTTPRequestHandler):
    server_version = "ETL/0.1"

    def log_message(self, *args):  # silencio
        pass

    # ---------- helpers ----------
    def _json(self, obj, code: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, msg: str, code: int = 400) -> None:
        self._json({"error": msg}, code)

    def _estatico(self, path: Path, ctype: str) -> None:
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("body demasiado grande")
        raw = self.rfile.read(n)
        return json.loads(raw.decode("utf-8")) if raw else {}

    # ---------- GET ----------
    def do_GET(self) -> None:
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                return self._estatico(WEB_DIR / "index.html", "text/html; charset=utf-8")
            if u.path == "/app.js":
                return self._estatico(WEB_DIR / "app.js", "text/javascript; charset=utf-8")
            if u.path == "/style.css":
                return self._estatico(WEB_DIR / "style.css", "text/css; charset=utf-8")
            if u.path == "/api/carpetas":
                return self._json(
                    {
                        c: [
                            {"nombre": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime}
                            for p in carpetas.listar(c)
                        ]
                        for c in carpetas.NOMBRES_CARPETAS
                    }
                )
            if u.path == "/api/archivo":
                p = _buscar(q.get("carpeta", [""])[0], q.get("nombre", [""])[0])
                return self._json(
                    {"nombre": p.name, "texto": p.read_text(encoding="utf-8", errors="replace")}
                )
            if u.path == "/api/trabajos":
                return self._json(trabajos.listar())
            if u.path == "/api/config":
                import alimentador

                cfg = carpetas.cargar_config()
                vault = carpetas.resolver_vault()
                return self._json(
                    {
                        "version": alimentador.__version__,
                        "build": getattr(alimentador, "__build__", "dev"),
                        "vault_path": cfg.get("vault_path", ""),
                        "vault_ok": vault is not None,
                        "vault": str(vault) if vault else None,
                    }
                )
            return self._error("no encontrado", 404)
        except FileNotFoundError as e:
            return self._error(str(e), 404)
        except ValueError as e:
            return self._error(str(e), 400)
        except Exception as e:
            return self._error(f"{type(e).__name__}: {e}", 500)

    # ---------- POST ----------
    def do_POST(self) -> None:
        u = urlparse(self.path)
        try:
            if u.path == "/api/extraer":
                if (self.headers.get("Content-Type") or "").startswith("application/json"):
                    body = self._body_json()
                    nombre = body.get("nombre") or "pegado.md"
                    if not _seguro(Path(nombre).name):
                        raise ValueError("nombre no válido")
                    t = trabajos.ejecutar(
                        "extraer", nombre, extract.extraer_texto,
                        body.get("texto", ""), nombre, carpetas.carpeta("sucio"),
                    )
                else:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > MAX_BODY:
                        raise ValueError("archivo demasiado grande")
                    data = self.rfile.read(n)
                    nombre = self.headers.get("X-Nombre-Archivo") or "archivo.bin"
                    if not _seguro(Path(nombre).name):
                        raise ValueError("nombre no válido")
                    t = trabajos.ejecutar(
                        "extraer", nombre, extract.extraer_bytes,
                        data, nombre, carpetas.carpeta("sucio"),
                    )
                return self._json({"ok": True, "trabajo": t.id})

            if u.path == "/api/config":
                body = self._body_json()
                carpetas.guardar_config({"vault_path": body.get("vault_path", "")})
                vault = carpetas.resolver_vault()
                return self._json(
                    {"ok": True, "vault_ok": vault is not None, "vault": str(vault) if vault else None}
                )

            if u.path in ("/api/transformar", "/api/anonimizar", "/api/aprobar", "/api/rechazar"):
                body = self._body_json()
                nombre = body.get("nombre", "")
                if u.path == "/api/transformar":
                    p = _buscar("sucio", nombre)
                    if not trabajos.en_curso("transformar", str(p)):
                        trabajos.ejecutar_async("transformar", p, transform.transformar, p, None, _ner())
                elif u.path == "/api/anonimizar":
                    p = _buscar("transformado", nombre)
                    if not trabajos.en_curso("anonimizar", str(p)):
                        trabajos.ejecutar_async(
                            "anonimizar", p, transform.anonimizar_md,
                            p, carpetas.carpeta("cuarentena"), _ner(),
                        )
                elif u.path == "/api/aprobar":
                    p = _buscar("cuarentena", nombre)
                    entradas = _entradas()
                    if entradas is None:
                        return self._error("vault no configurado (guarda la ruta primero)", 400)
                    if not trabajos.en_curso("aprobar", str(p)):
                        trabajos.ejecutar_async("aprobar", p, load.aprobar, p, entradas, None)
                else:
                    p = _buscar("cuarentena", nombre)
                    if not trabajos.en_curso("rechazar", str(p)):
                        trabajos.ejecutar_async("rechazar", p, load.rechazar, p, None)
                return self._json({"ok": True})

            return self._error("no encontrado", 404)
        except FileNotFoundError as e:
            return self._error(str(e), 404)
        except ValueError as e:
            return self._error(str(e), 400)
        except Exception as e:
            return self._error(f"{type(e).__name__}: {e}", 500)


def servir(port: int = 8501, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    ThreadingHTTPServer.daemon_threads = True
    return ThreadingHTTPServer((host, port), Handler)


def cli() -> None:
    """Entrada de consola (``etl``): arranca el servidor ligero."""
    import argparse

    ap = argparse.ArgumentParser(description="ETL — servidor del alimentador (GUI ligera)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("ETL_PORT", "8501")))
    args = ap.parse_args()
    httpd = servir(args.port)
    print(f"ETL sirviendo en http://127.0.0.1:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    cli()
