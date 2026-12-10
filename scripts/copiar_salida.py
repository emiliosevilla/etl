#!/usr/bin/env python3
"""Copia los artefactos finales del build a ``salida/`` (raíz del repo).

Después de ``npx tauri build`` quedan en:
  - src-tauri/target/release/ETL.exe
  - src-tauri/target/release/bundle/nsis/ETL_0.1.0_x64-setup.exe
  - src-tauri/binaries/etl-server-<triple>.exe   (sidecar suelto, solo zip)

y este script los deja reunidos en ``salida/`` para entregarlos.
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SALIDA = ROOT / "salida"
# Preferimos el build MSVC (el target windows-gnu no arranca en Windows por los
# API-set WinRT); si no existe, caemos al build host.
RELEASE = ROOT / "src-tauri" / "target" / "x86_64-pc-windows-msvc" / "release"
if not (RELEASE / "ETL.exe").is_file():
    RELEASE = ROOT / "src-tauri" / "target" / "release"


def main() -> int:
    SALIDA.mkdir(exist_ok=True)
    copiados = []
    candidatos = [RELEASE / "ETL.exe"]
    nsis = RELEASE / "bundle" / "nsis"
    if nsis.is_dir():
        candidatos += sorted(nsis.glob("*.exe"))
    binaries = ROOT / "src-tauri" / "binaries"
    if binaries.is_dir():
        candidatos += sorted(binaries.glob("etl-server-*.exe"))
    for src in candidatos:
        if src.is_file():
            dst = SALIDA / src.name
            shutil.copy2(src, dst)
            copiados.append(dst)
            print(f"{dst}  ({dst.stat().st_size / 1048576:.1f} MB)")
    if not copiados:
        print("No hay artefactos que copiar: ejecuta antes `npm run build:exe`")
        return 1
    print(f"\nListo en {SALIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
