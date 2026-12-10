# ETL — Alimentador de cerebro

Aplicación de escritorio (`.exe`, **Tauri** — no Electron) que alimenta el vault
Obsidian **cerebro** con documentación anonimizada, siguiendo un flujo
**ETL human-in-the-loop** y funcionando 100% en local (offline).

```
E  ingesta guiada    →  datos/sucio/          documentación en bruto, multiformato
T  markitdown+docling → datos/transformado/   .md
   anonimización     →  datos/cuarentena/      .md sanitizado, pendiente de inspección humana
L  aprobación humana →  datos/limpio/  +  archivos/entradas/AAAA-MM-DD_slug.md  (vault)
   última pasada de detección PII (fail-closed): si alerta → vuelta a datos/sucio/
```

La conversión a `.md` en la fase T es deliberada: el PII oculto en imágenes,
audio o maquetas no sobrevive a texto plano.

## Arquitectura

```
ETL.exe (Tauri, Rust + webview)
   └── lanza como proceso hijo → etl-server-<triple>.exe (sidecar PyInstaller)
                                    └── sirve la GUI Streamlit en http://127.0.0.1:8501
                                            └── alimentador/ (núcleo ETL Python)
```

- La **webview Tauri** (`src-tauri/`) solo abre `http://127.0.0.1:8501` y mata
  el sidecar al cerrarse (`src-tauri/src/main.rs`).
- El **sidecar** (`scripts/build_sidecar.py`) empaqueta con PyInstaller la GUI
  Streamlit + el núcleo ETL como `src-tauri/binaries/etl-server-<triple>.exe`
  (Tauri lo incluye vía `bundle.externalBin`).
- `datos/` vive en el **app-data del usuario** (`ETL_DATOS_DIR`); en desarrollo,
  junto al repo.

```
etl/
├── alimentador/            # núcleo Python
│   ├── app.py              # GUI Streamlit: botones por fase, carpetas y trabajos en vivo
│   ├── carpetas.py         # datos/{sucio,transformado,cuarentena,limpio} + config del vault
│   ├── trabajos.py         # registro de trabajos + datos/trabajos.jsonl
│   ├── util.py             # slugs, nombres AAAA-MM-DD_slug.md, destinos sin colisión
│   ├── etl/                # extract (E) · transform (T) · load (L)
│   └── anonimizador/core.py  # regex (+NER opcional), derivado del anonimizar.py de cerebro
├── scripts/
│   ├── build_sidecar.py    # PyInstaller → src-tauri/binaries/etl-server-<triple>.exe
│   └── descargar_modelo_ner.py  # descarga piily-large ONNX (~309 MB)
├── src-tauri/              # app Tauri v2 (Rust): webview + sidecar
├── src-frontend/           # splash mínima (la UI real es la GUI Streamlit)
├── datos/                  # companion del vault (solo se versionan los .gitkeep)
└── tests/
```

## Instalación y uso en desarrollo

```bash
pip install -e .            # streamlit + markitdown
streamlit run alimentador/app.py      # o: etl
```

La ruta del vault se configura en la barra lateral (por defecto la carpeta
hermana `../cerebro`, o la variable de entorno `ETL_VAULT_PATH`) y se guarda
en `datos/config.json`.

## Opcionales

```bash
pip install -e .[pdf]       # docling: PDFs con layout complejo (fase T)
pip install -e .[ner]       # onnxruntime + transformers + huggingface_hub
python scripts/descargar_modelo_ner.py   # modelo piily-large ONNX (~309 MB, offline)
```

- Sin `pdf`, los PDF se convierten con markitdown.
- Sin el modelo NER, la anonimización usa solo regex (DNI/NIE, teléfonos,
  emails, IBAN, matrículas, CP). Con él, además detecta personas, entidades,
  lugares, direcciones y fechas en texto libre.
- Cualquier formato no convertible a texto offline genera un **stub de aviso**
  en cuarentena para revisión humana (fail-safe: nunca si pierde el archivo).

## Compilar el .exe (Tauri)

Requisitos: Node.js, Rust (toolchain `x86_64-pc-windows-gnu` vale) y Python con
las dependencias instaladas.

```bash
npm install                 # instala @tauri-apps/cli
npm run build:exe           # sidecar PyInstaller + npx tauri build
```

Salida: `src-tauri/target/release/ETL.exe` y el instalador NSIS
(`ETL_0.1.0_x64-setup.exe`) en `src-tauri/target/release/bundle/nsis/`.
En desarrollo: `npm run dev`.

El sidecar que se empaqueta es por defecto **light** (sin torch/docling, que
por su tamaño >2 GB harían inviable el instalador NSIS): la fase T usa
markitdown para PDFs y el NER local (onnxruntime + modelo int8, ~309 MB) sí va
incluido. Para un sidecar **full** con docling+torch (~3,5 GB, distribución en
zip, no instalable con NSIS): `python scripts/build_sidecar.py --full`.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Seguridad

- 100% offline: ni la GUI ni el motor de anonimización hacen llamadas de red.
- El anonimizador es fail-closed: la fase L bloquea la admisión si quedan PII
  regex residuales fuera de placeholders.
- `datos/`, los mapas real↔placeholder y el modelo NER descargado nunca asal
  versionan (ver `.gitignore`).
- La anonimización se hace fuera del vault, como manda el AGENTS.md de
  cerebro: a `archivos/entradas/` solo llega material ya sanitizado.
