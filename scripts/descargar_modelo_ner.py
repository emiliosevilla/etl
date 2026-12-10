#!/usr/bin/env python3
"""Descarga el modelo NER piily-large (ONNX, ~309 MB) para anonimización offline.

Destino: ``alimentador/anonimizador/models/piily-large/``

Requiere el extra NER instalado::

    pip install -e .[ner]
    python scripts/descargar_modelo_ner.py

Sin el modelo, el alimentador funciona solo con regex (ver
``alimentador/anonimizador/core.py``).
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "alimentador" / "anonimizador" / "models" / "piily-large"
REPO_ID = "Jwuthrich/piily-large"
PIILY_ONNX_URL = "https://raw.githubusercontent.com/Jwuthrich/piily/main/piily_onnx.py"


def main() -> int:
    from huggingface_hub import snapshot_download

    print(f"Descargando {REPO_ID} -> {DEST}")
    snapshot_download(REPO_ID, local_dir=DEST)

    helper = DEST / "piily_onnx.py"
    if not helper.exists():
        print("Descargando helper piily_onnx.py")
        urllib.request.urlretrieve(PIILY_ONNX_URL, helper)

    onnx_dir = DEST / "onnx"
    modelos = sorted(p.name for p in onnx_dir.glob("*.onnx")) if onnx_dir.is_dir() else []
    print("Modelos ONNX disponibles:", modelos or "NINGUNO")
    if not modelos:
        print("[error] No se encontró ningún .onnx en el repositorio descargado.")
        return 1
    print("OK. El NER local se activará automáticamente en la próxima ejecución.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
