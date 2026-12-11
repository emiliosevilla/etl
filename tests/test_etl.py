"""Tests del núcleo ETL (sin dependencias pesadas: solostdlib + unittest)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alimentador import carpetas, util  # noqa: E402
from alimentador.anonimizador import core as anon  # noqa: E402
from alimentador.etl import extract, load, transform  # noqa: E402
from alimentador.trabajos import Trabajos  # noqa: E402


class TestAnonimizador(unittest.TestCase):
    def test_pii_estructurado_se_anonimiza_sin_residuales(self):
        sample = (
            "Teléfonos: 600123456, +34 600 123 456, 91 234 56 78. "
            "DNIs: 12.345.678-A y X-1234567-A. "
            "IBAN: ES91 2100 0418 4502 0005 1332. "
            "Email: juan.perez@example.com. CP: 28001 y año 2026."
        )
        res = anon.analizar_texto(sample)
        self.assertEqual(res.residuales, 0, f"Residuales en: {res.texto_anonimizado}")
        self.assertIn("[TEL-1]", res.texto_anonimizado)
        self.assertIn("[DNI-1]", res.texto_anonimizado)
        self.assertIn("[IBAN-1]", res.texto_anonimizado)
        self.assertIn("[EMAIL-1]", res.texto_anonimizado)
        self.assertIn("[CP-1]", res.texto_anonimizado)
        self.assertIn("2026", res.texto_anonimizado)  # el año no es CP
        self.assertNotIn("600123456", res.texto_anonimizado)
        self.assertNotIn("juan.perez@example.com", res.texto_anonimizado)

    def test_mapa_determinista(self):
        m = anon.Mapa()
        self.assertEqual(m.placeholder("DNI", "12345678A"), "[DNI-1]")
        self.assertEqual(m.placeholder("DNI", "12345678A"), "[DNI-1]")
        self.assertEqual(m.placeholder("DNI", "87654321B"), "[DNI-2]")

    def test_ultima_pasada_detecta_pii_fuera_de_placeholders(self):
        self.assertEqual(load.ultima_pasada("Contacto: a@b.es"), 1)
        self.assertEqual(load.ultima_pasada("Contacto: [EMAIL-1]"), 0)


class TestKreuzberg(unittest.TestCase):
    def test_html_a_markdown(self):
        try:
            import kreuzberg  # noqa: F401
        except ImportError:
            self.skipTest("kreuzberg no instalado")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "informe.html"
            p.write_text("<h1>Informe</h1><p>Email: a@b.es</p>", encoding="utf-8")
            out = transform.convertir_a_md(p, Path(tmp) / "out")
            texto = out.read_text(encoding="utf-8")
            self.assertIn("Informe", texto)
            self.assertIn("a@b.es", texto)  # el PII queda para la fase de anonimización

    def test_formato_invalido_genera_stub_fail_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "falso.pdf"
            p.write_bytes(b"%PDF-1.4 basura")
            out = transform.convertir_a_md(p, Path(tmp) / "out")
            self.assertIn("no convertible", out.read_text(encoding="utf-8"))


class TestUtil(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(util.slugify("Reunión Àrea — Proyecto Ñoño!"), "reunion-area-proyecto-nono")

    def test_nombre_entrada(self):
        self.assertEqual(
            util.nombre_entrada("Reunión semanal", date(2026, 12, 6)),
            "2026-12-06_reunion-semanal.md",
        )


class TestFlujoETL(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.datos = Path(self._tmp.name) / "datos"
        self.vault = Path(self._tmp.name) / "cerebro"
        carpetas.entradas_vault(self.vault)  # crea archivos/entradas/

    def tearDown(self):
        self._tmp.cleanup()

    def test_carpetas_se_crean_y_listan(self):
        for nombre in carpetas.NOMBRES_CARPETAS:
            self.assertTrue(carpetas.carpeta(nombre, self.datos).is_dir())
        with self.assertRaises(ValueError):
            carpetas.carpeta("otra", self.datos)

    def test_extraer_texto_y_colision_de_nombres(self):
        sucio = carpetas.carpeta("sucio", self.datos)
        a = extract.extraer_texto("hola", "Nota.md", sucio)
        b = extract.extraer_texto("hola de nuevo", "Nota.md", sucio)
        self.assertEqual(a.name, "nota.md")
        self.assertEqual(b.name, "nota-1.md")
        self.assertEqual(len(carpetas.listar("sucio", self.datos)), 2)

    def test_transformar_md_passthrough_y_anonimizar_a_cuarentena(self):
        sucio = carpetas.carpeta("sucio", self.datos)
        src = extract.extraer_texto(
            "# Acta\n\nAsiste Ana, DNI 12.345.678-A, tel 600123456.", "acta.md", sucio
        )
        res = transform.transformar(src, self.datos)
        md = res["md"]
        self.assertEqual(md.parent.name, "transformado")
        self.assertIn("12.345.678-A", md.read_text(encoding="utf-8"))  # el .md bruto conserva PII
        out = res["salida"]
        self.assertEqual(out.parent.name, "cuarentena")
        texto = out.read_text(encoding="utf-8")
        self.assertIn("[DNI-1]", texto)
        self.assertIn("[TEL-1]", texto)
        self.assertEqual(res["residuales"], 0)

    def test_aprobar_admitido_carga_en_vault(self):
        cuarentena = carpetas.carpeta("cuarentena", self.datos)
        src = cuarentena / "acta.md"
        src.write_text("# Acta\n\nTodo anonimizado: [DNI-1].\n", encoding="utf-8")
        entradas = carpetas.entradas_vault(self.vault)
        res = load.aprobar(src, entradas, self.datos, fecha=date(2026, 12, 10))
        self.assertEqual(res["resultado"], "admitido")
        self.assertEqual(res["limpio"].name, "2026-12-10_acta.md")
        self.assertTrue(res["limpio"].parent.name == "limpio")
        self.assertTrue((self.vault / "archivos" / "entradas" / "2026-12-10_acta.md").is_file())
        self.assertFalse(src.exists())  # se movió fuera de cuarentena

    def test_aprobar_con_pii_residual_vuelve_a_sucio_con_reporte(self):
        cuarentena = carpetas.carpeta("cuarentena", self.datos)
        src = cuarentena / "acta.md"
        src.write_text("Quedó un email: juan@example.com\n", encoding="utf-8")
        entradas = carpetas.entradas_vault(self.vault)
        res = load.aprobar(src, entradas, self.datos)
        self.assertEqual(res["resultado"], "alerta")
        self.assertGreater(res["residuales"], 0)
        self.assertEqual(res["destino"].parent.name, "sucio")
        self.assertTrue(res["reporte"].is_file())
        self.assertEqual(list((self.vault / "archivos" / "entradas").iterdir()), [])

    def test_rechazar_vuelve_a_sucio(self):
        cuarentena = carpetas.carpeta("cuarentena", self.datos)
        src = cuarentena / "acta.md"
        src.write_text("borrador", encoding="utf-8")
        dst = load.rechazar(src, self.datos)
        self.assertEqual(dst.parent.name, "sucio")
        self.assertFalse(src.exists())

    def test_datos_root_respeta_variable_entorno(self):
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {"ETL_DATOS_DIR": str(self.datos)}):
            self.assertEqual(carpetas.datos_root(), self.datos)

    def test_trabajos_registra_estados(self):
        t = Trabajos(self.datos)
        trabajo = t.ejecutar("extraer", "x.md", extract.extraer_texto, "datos", "x.md",
                             carpetas.carpeta("sucio", self.datos))
        self.assertEqual(trabajo.estado, "ok")
        self.assertTrue((self.datos / "trabajos.jsonl").is_file())
        self.assertEqual(len(t.listar()), 1)


if __name__ == "__main__":
    unittest.main()
