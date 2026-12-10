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

LAUNCHER = '''"""Lanzador del sidecar ETL: sirve la GUI ligera (stdlib http.server)."""
import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

port = "8501"
args = sys.argv[1:]
if "--port" in args:
    port = args[args.index("--port") + 1]

from alimentador.api import servir

httpd = servir(int(port))
print(f"ETL sirviendo en http://127.0.0.1:{port}")
httpd.serve_forever()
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
    ap.add_argument("--force", action="store_true", help="Recompila aunque el sidecar exista")
    ap.add_argument(
        "--full",
        action="store_true",
        help="Sidecar pesado con docling+torch (~3,5 GB). Solo para distribución "
        "en zip: NSIS no admite archivos >2 GB. Por defecto: light (sin torch/docling)",
    )
    ap.add_argument(
        "--target-triple",
        default=None,
        help="Triple del sidecar (p. ej. x86_64-pc-windows-msvc). Por defecto: host rustc.",
    )
    args = ap.parse_args()

    triple = args.target_triple or target_triple()
    name = f"etl-server-{triple}"
    BINARIES.mkdir(parents=True, exist_ok=True)
    if args.clean:
        shutil.rmtree(ROOT / "build", ignore_errors=True)
        shutil.rmtree(ROOT / "dist", ignore_errors=True)

    dst = BINARIES / f"{name}.exe"
    marker = BINARIES / f".{name}.{'full' if args.full else 'light'}"
    if not args.force and dst.is_file() and marker.is_file():
        fuentes = [ROOT / "alimentador", ROOT / "scripts" / "build_sidecar.py"]
        mtime_fuente = max(
            p.stat().st_mtime for f in fuentes for p in ([f] if f.is_file() else list(f.rglob("*.py")))
        )
        if dst.stat().st_mtime >= mtime_fuente:
            print(f"Sidecar reutilizado (sin cambios): {dst}")
            return 0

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
        # GUI vanilla (estáticos); el paquete alimentador va como módulos congelados
        "--add-data", f"{ROOT / 'alimentador' / 'web'}{os.pathsep}alimentador/web",
    ]
    # Modelo NER: solo el ONNX int8 (el resto: model.onnx/safetensors/fp16 suman >2 GB).
    models = ROOT / "alimentador" / "anonimizador" / "models" / "piily-large"
    if (models / "onnx" / "model_int8.onnx").is_file():
        staging = ROOT / "build" / "ner-model" / "piily-large"
        shutil.rmtree(staging.parent, ignore_errors=True)
        staging.mkdir(parents=True)
        for pattern in ("*.json", "*.txt", "piily_onnx.py"):
            for p in models.glob(pattern):
                shutil.copy2(p, staging / p.name)
        (staging / "onnx").mkdir()
        shutil.copy2(models / "onnx" / "model_int8.onnx", staging / "onnx" / "model_int8.onnx")
        cmd += ["--add-data", f"{staging.parent}{os.pathsep}alimentador/anonimizador/models"]
        print("[info] Modelo NER int8 (staging slim) incluido en el sidecar")
    if args.full:
        for pkg in ("markitdown", "docling", "onnxruntime", "transformers"):
            try:
                __import__(pkg)
                cmd += ["--collect-all", pkg]
            except ImportError:
                print(f"[aviso] {pkg} no instalado: el sidecar funcionará sin él")
    else:
        # Light: fuera docling/torch (CUDA, >2 GB) y la pila pesada de GUI/imagen
        # (streamlit, cv2...). En runtime la fase T hace fallback a markitdown,
        # las imágenes no convertibles generan stub en cuarentena y el NER sí va.
        for mod in (
            "streamlit", "altair", "pyarrow", "tornado", "docling", "torch",
            "tensorboard", "cv2", "speech_recognition", "librosa", "moviepy", "pydub",
        ):
            cmd += ["--exclude-module", mod]
        for pkg in ("markitdown", "onnxruntime", "transformers"):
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
    for m in BINARIES.glob(f".{name}.*"):
        m.unlink()
    (BINARIES / f".{name}.{'full' if args.full else 'light'}").write_text("ok", encoding="utf-8")
    print(f"OK sidecar ({'full' if args.full else 'light'}): {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
