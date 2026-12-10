"""Tests de la API HTTP ligera: flujo E-T-L real sobre un servidor en vivo."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.datos = tmp / "datos"
        cls.vault = tmp / "cerebro"
        (cls.vault / "archivos" / "entradas").mkdir(parents=True)
        os.environ["ETL_DATOS_DIR"] = str(cls.datos)
        os.environ["ETL_VAULT_PATH"] = str(cls.vault)
        from alimentador import api

        cls.api = api
        cls.httpd = api.servir(0)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls._tmp.cleanup()

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as r:
            return json.loads(r.read().decode("utf-8"))

    def _post(self, path: str, obj: dict) -> dict:
        data = json.dumps(obj).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read().decode("utf-8"))

    def _esperar(self, tipo: str, timeout: float = 60) -> None:
        for _ in range(int(timeout * 10)):
            trabajos = self._get("/api/trabajos")
            if any(t["tipo"] == tipo and t["estado"] in ("ok", "error") for t in trabajos):
                return
            time.sleep(0.1)
        self.fail(f"el trabajo {tipo!r} no terminó en {timeout}s")

    def test_flujo_completo_via_api(self):
        cfg = self._post("/api/config", {"vault_path": str(self.vault)})
        self.assertTrue(cfg["vault_ok"])

        r = self._post(
            "/api/extraer",
            {"nombre": "nota prueba.md", "texto": "# Hola\nDNI 12.345.678-A, tel 600 123 456\n"},
        )
        self.assertTrue(r["ok"])

        carpetas = self._get("/api/carpetas")
        nombres_sucio = [f["nombre"] for f in carpetas["sucio"]]
        self.assertIn("nota-prueba.md", nombres_sucio)
        nombre = "nota-prueba.md"

        a = self._get(f"/api/archivo?carpeta=sucio&nombre={urllib.parse.quote(nombre)}")
        self.assertIn("12.345.678-A", a["texto"])

        self._post("/api/transformar", {"nombre": nombre})
        self._esperar("transformar")
        carpetas = self._get("/api/carpetas")
        self.assertIn("nota-prueba.md", [f["nombre"] for f in carpetas["transformado"]])
        cn = "nota-prueba.md"
        self.assertIn(cn, [f["nombre"] for f in carpetas["cuarentena"]])
        texto = self._get(f"/api/archivo?carpeta=cuarentena&nombre={urllib.parse.quote(cn)}")["texto"]
        self.assertIn("[DNI-1]", texto)
        self.assertIn("[TEL-1]", texto)

        self._post("/api/aprobar", {"nombre": cn})
        self._esperar("aprobar")
        carpetas = self._get("/api/carpetas")
        self.assertTrue(any(f["nombre"].endswith("nota-prueba.md") for f in carpetas["limpio"]))
        self.assertNotIn(cn, [f["nombre"] for f in carpetas["cuarentena"]])
        entradas = [p.name for p in (self.vault / "archivos" / "entradas").iterdir()]
        self.assertTrue(any(n.endswith("nota-prueba.md") for n in entradas), entradas)
        for n in entradas:
            self.assertRegex(n, r"^\d{4}-\d{2}-\d{2}_.*\.md$")

    def test_extraer_binario_y_ruta_peligrosa_rechazada(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/extraer",
            data=b"contenido binario",
            headers={"Content-Type": "application/octet-stream", "X-Nombre-Archivo": "bin.dat"},
        )
        with urllib.request.urlopen(req) as r:
            self.assertTrue(json.loads(r.read().decode())["ok"])
        carpetas = self._get("/api/carpetas")
        nombres = [f["nombre"] for f in carpetas["sucio"]]
        self.assertIn("bin.dat", nombres)

        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._get("/api/archivo?carpeta=sucio&nombre=" + urllib.parse.quote("../../pyproject.toml"))
        self.assertEqual(cm.exception.code, 400)

    def test_index_html_se_sirve(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as r:
            html = r.read().decode("utf-8")
        self.assertIn("ETL", html)


if __name__ == "__main__":
    unittest.main()
