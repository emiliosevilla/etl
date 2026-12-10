#!/usr/bin/env python3
"""Empaqueta el alimentador como ETL.exe con PyInstaller.

Uso:
    python scripts/build_exe.py [--clean] [--console]

Salida: ``dist/ETL.exe`` (un solo archivo, sin consola por defecto).
En la primera ejecución, el .exe crea automáticamente la carpeta ``datos/``
(sucio, transformado, cuarentena, limpio) junto a sí mismo.

Requisitos previos:
    pip install -e .[build]        # pyinstaller
    pip install -e .[pdf,ner]      # opcional: docling y modelo NER
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LAUNCHER = '''"""Lanzador del ETL.exe: arranca la GUI Streamlit empaquetada."""
import os
import sys

from streamlit.web import cli as stcli

if getattr(sys, "frozen", False):
    app = os.path.join(sys._MEIPASS, "alimentador", "app.py")
else:
    app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alimentador", "app.py")

sys.argv = [
    "streamlit", "run", app,
    "--server.headless=true",
    "--browser.gatherUsageStats=false",
    "--server.port=8501",
]
raise SystemExit(stcli.main())
'''


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clean", action="store_true", help="Borra build/ y dist/ antes de compilar")
    ap.add_argument("--console", action="store_true", help="Muestra consola (útil para depurar)")
    args = ap.parse_args()

    if args.clean:
        for d in ("build", "dist"):
            shutil.rmtree(ROOT / d, ignore_errors=True)

    launcher = ROOT / "scripts" / "_launcher.py"
    launcher.write_text(LAUNCHER, encoding="utf-8")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--name", "ETL",
        "--add-data", f"{ROOT / 'alimentador'}{os.pathsep}alimentador",
        "--collect-all", "streamlit",
    ]
    if not args.console:
        cmd.append("--windowed")
    for pkg in ("markitdown", "docling"):
        try:
            __import__(pkg)
            cmd += ["--collect-all", pkg]
        except ImportError:
            print(f"[aviso] {pkg} no está instalado: el .exe lo tratará como no convertible offline")
    cmd.append(str(launcher))

    print(" ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    print(f"\nOK: {ROOT / 'dist' / 'ETL.exe'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
