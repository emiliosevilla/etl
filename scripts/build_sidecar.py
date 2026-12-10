#!/usr/bin/env python3
"""Compila el sidecar del servidor ETL (PyInstaller) para la app Tauri.

Genera ``src-tauri/binaries/etl-server-<target-triple>.exe``: un ejecutable
autocontenido que sirve la GUI Streamlit en ``127.0.0.1`` (puerto por defecto
8501, configurable con ``--port``). La app Tauri lo lanza como proceso hijo y
carga la interfaz en su webview.

Uso:
    python scripts/build_sidecar.py [--clean]

Se ejecuta automáticamente como ``beforeBuildCommand`` de Tauri
(``src-tauri/tauri.conf.json``) al hacer ``npx tauri build``.
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARIES = ROOT / "src-tauri" / "binaries"

LAUNCHER = '''"""Lanzador del sidecar ETL: sirve la GUI Streamlit en 127.0.0.1."""
import os
import sys

from streamlit.web import cli as stcli

port = "8501"
args = sys.argv[1:]
if "--port" in args:
    port = args[args.index("--port") + 1]

if getattr(sys, "frozen", False):
    app = os.path.join(sys._MEIPASS, "alimentador", "app.py")
else:
    app = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "alimentador", "app.py"
    )

sys.argv = [
    "streamlit", "run", app,
    "--server.headless=true",
    "--server.address=127.0.0.1",
    f"--server.port={port}",
    "--browser.gatherUsageStats=false",
]
raise SystemExit(stcli.main())
'''


def target_triple() -> str:
    """Target triple del host Rust (p. ej. x86_64-pc-windows-gnu)."""
    try:
        out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if line.startswith("host:"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    machine = platform.machine().upper()
    if sys.platform == "win32":
        return f"{machine.lower()}-pc-windows-msvc"
    return f"{machine.lower()}-unknown-linux-gnu"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clean", action="store_true", help="Borra build/ y dist/ antes")
    args = ap.parse_args()

    triple = target_triple()
    name = f"etl-server-{triple}"
    BINARIES.mkdir(parents=True, exist_ok=True)
    if args.clean:
        shutil.rmtree(ROOT / "build", ignore_errors=True)
        shutil.rmtree(ROOT / "dist", ignore_errors=True)

    launcher = ROOT / "scripts" / "_launcher_sidecar.py"
    launcher.write_text(LAUNCHER, encoding="utf-8")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", name,
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--add-data", f"{ROOT / 'alimentador'}{os.pathsep}alimentador",
        "--collect-all", "streamlit",
    ]
    models = ROOT / "alimentador" / "anonimizador" / "models"
    if models.is_dir() and any(models.rglob("*.onnx")):
        cmd += ["--add-data", f"{models}{os.pathsep}alimentador/anonimizador/models"]
        print("[info] Modelo NER incluido en el sidecar")
    for pkg in ("markitdown", "docling", "onnxruntime", "transformers"):
        try:
            __import__(pkg)
            cmd += ["--collect-all", pkg]
        except ImportError:
            print(f"[aviso] {pkg} no instalado: el sidecar funcionará sin él")
    cmd.append(str(launcher))

    print(" ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)

    src = ROOT / "dist" / f"{name}.exe"
    dst = BINARIES / f"{name}.exe"
    shutil.copy2(src, dst)
    print(f"OK sidecar: {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
