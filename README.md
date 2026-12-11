# ETL — Alimentador de cerebro

Aplicación de escritorio (`.exe`, **Tauri** — no Electron) que alimenta el vault
Obsidian **cerebro** con documentación anonimizada, siguiendo un flujo
**ETL human-in-the-loop** y funcionando 100% en local (offline).

```
E  ingesta guiada    →  datos/sucio/          documentación en bruto, multiformato
T  kreuzberg         →  datos/transformado/   .md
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
                                    └── sirve en http://127.0.0.1:<puerto libre> una GUI vanilla
                                        (HTML/JS, sin frameworks) + API REST stdlib
                                        └── alimentador/ (núcleo ETL Python)
```

- La **webview Tauri** (`src-tauri/`) solo abre `http://127.0.0.1:<puerto libre>` (elegido dinámicamente) y mata
  el sidecar al cerrarse (`src-tauri/src/main.rs`).
- El **sidecar** (`scripts/build_sidecar.py`) empaqueta con PyInstaller el
  servidor stdlib (`alimentador/api.py`) + la GUI estática (`alimentador/web/`)
  + el núcleo ETL como `src-tauri/binaries/etl-server-<triple>.exe`
  (Tauri lo incluye vía `bundle.externalBin`).
- La GUI ligera (vanilla, sin Streamlit) es la **opción por defecto**; la
  variante Streamlit (`alimentador/app.py`) queda como extra `gui-streamlit`.
- `datos/` vive en el **app-data del usuario** (`ETL_DATOS_DIR`); en desarrollo,
  junto al repo.

```
etl/
├── alimentador/            # núcleo Python
│   ├── api.py              # servidor stdlib (http.server): API REST + sirve la GUI
│   ├── web/                # GUI vanilla (index.html + app.js + style.css, sin frameworks)
│   ├── app.py              # variante GUI Streamlit (extra gui-streamlit, solo desarrollo)
│   ├── carpetas.py         # datos/{sucio,transformado,cuarentena,limpio} + config del vault
│   ├── trabajos.py         # registro de trabajos + datos/trabajos.jsonl
│   ├── util.py             # slugs, nombres AAAA-MM-DD_slug.md, destinos sin colisión
│   ├── etl/                # extract (E) · transform (T) · load (L)
│   └── anonimizador/core.py  # regex (+NER opcional), derivado del anonimizar.py de cerebro
├── scripts/
│   ├── build_sidecar.py    # PyInstaller → src-tauri/binaries/etl-server-<triple>.exe
│   ├── copiar_salida.py    # reúne los artefactos finales en salida/
│   └── descargar_modelo_ner.py  # descarga piily-large ONNX (~309 MB)
├── src-tauri/              # app Tauri v2 (Rust): webview + sidecar (target MSVC)
├── vendor/vswhom-sys/      # stub Rust puro de vswhom-sys (build sin cl.exe)
├── package.json            # @tauri-apps/cli; npm run build:exe
├── datos/                  # companion del vault (solo se versionan los .gitkeep)
├── salida/                 # artefactos del último build (gitignored)
├── dist-portable/          # distribución portable lista para zip/probar (gitignored)
└── tests/
```

## Instalación y uso en desarrollo

```bash
pip install -e .            # kreuzberg (la GUI ligera no necesita nada más)
etl                         # arranca el servidor en http://127.0.0.1:8501 (dev)
# Variante GUI Streamlit (más pesada, solo desarrollo):
pip install -e .[gui-streamlit] && streamlit run alimentador/app.py
```

La ruta del vault se configura en la barra lateral (por defecto la carpeta
hermana `../cerebro`, o la variable de entorno `ETL_VAULT_PATH`) y se guarda
en `datos/config.json`.

## Opcionales

```bash
pip install -e .[ner]       # onnxruntime + transformers + huggingface_hub
python scripts/descargar_modelo_ner.py   # modelo piily-large ONNX (~309 MB, offline)
```

- La conversión multiformato (fase T) usa **kreuzberg** (Rust nativo): PDF,
  Office, HTML, imágenes, audio… sin torch ni dependencias pesadas de Python.
- Sin el modelo NER, la anonimización usa solo regex (DNI/NIE, teléfonos,
  emails, IBAN, matrículas, CP). Con él, además detecta personas, entidades,
  lugares, direcciones y fechas en texto libre.
- Cualquier formato que kreuzberg no pueda convertir genera un **stub de aviso**
  en cuarentena para revisión humana (fail-safe: nunca se pierde el archivo).

## Compilar el .exe (Tauri)

Requisitos: Node.js, Rust y Python con las dependencias instaladas.
El shell Tauri se compila con **target `x86_64-pc-windows-msvc`** (el target
windows-gnu no arranca en Windows; ver ADR-0008). En máquinas con VS Build
Tools basta el toolchain MSVC; sin admin, ver ADR-0008 (cargo-xwin + windres).

```bash
npm install                 # instala @tauri-apps/cli
npm run build:exe           # sidecar PyInstaller + tauri build + copiar a salida/
```

Artefactos resultantes (gitignored):

- **`salida/`** (raíz del repo): `ETL.exe` (~9 MB, MSVC), el instalador NSIS
  `ETL_0.1.0_x64-setup.exe` (~406 MiB) y el sidecar suelto (~402 MB).
- **`dist-portable/`** (raíz del repo): distribución portable lista para probar
  o zippear — `ETL.exe` + `binaries/etl-server-x86_64-pc-windows-msvc.exe` +
  el instalador. **Para probar: `dist-portable\ETL.exe`**.

En desarrollo: `npm run dev`.

El sidecar excluye la pila de la GUI Streamlit (no va en el sidecar); kreuzberg
(Rust nativo) y el NER local (onnxruntime + modelo int8) sí van incluidos.

## Tests

```bash
python -m unittest discover -s tests -v
```

## ADR — Registro de decisiones

Formato seguido: el de `cerebro/referencias/decisiones-sistema.md`
(Estado / Contexto / Decisión / Consecuencias).

### ADR-0001 — Tauri (no Electron) + sidecar PyInstaller para la GUI

- **Estado:** Aceptada
- **Contexto:** Había que entregar un `.exe` de escritorio sencillo, instalable y
  100% local. Electron empaqueta Chromium+Node (~150-200 MB solo de runtime) y
  complica el arranque; Tauri usa la webview del sistema (WebView2) y un binario
  Rust de ~21 MB.
- **Decisión:** App Tauri v2 (`src-tauri/`) cuya webview carga `http://127.0.0.1:<puerto libre>`,
  servido por un **sidecar** PyInstaller (`etl-server-<triple>.exe`, vía
  `bundle.externalBin`) que empaqueta la GUI + el núcleo ETL. Al cerrar
  la ventana, el proceso padre mata el sidecar. (GUI vanilla stdlib por
  ADR-0007; antes era Streamlit.)
- **Consecuencias:** Un único instalador NSIS (`ETL_0.1.0_x64-setup.exe`, ~406 MiB)
  y un `ETL.exe` MSVC de ~9 MB (ADR-0008). El sidecar tarda ~30-60 s en arrancar
  la primera vez (extracción onefile de ~402 MB). Verificado: `ETL.exe` lanza el
  sidecar, 8501 en escucha y la GUI sirviendo.

### ADR-0002 — Flujo ETL en 4 carpetas companion con human-in-the-loop

- **Estado:** Aceptada
- **Contexto:** El AGENTS.md de cerebro exige que la anonimización ocurra **fuera
  del vault** y que a `archivos/entradas/` solo llegue material ya sanitizado.
- **Decisión:** `datos/{sucio, transformado, cuarentena, limpio}` como carpetas
  companion del vault. E: ingesta guiada a `sucio/`. T: kreuzberg → `.md`
  en `transformado/` (así el PII oculto en imágenes/audio no sobrevive a texto
  plano) + anonimización → `cuarentena/`. L: el humano inspecciona en cuarentena,
  última pasada PII fail-closed → `limpio/` + copia a `archivos/entradas/AAAA-MM-DD_slug.md`;
  si la última pasada alerta, el archivo vuelve a `sucio/` con reporte.
- **Consecuencias:** Trazabilidad completa por carpetas; nada entra al vault sin
  doble verificación (anonimización en T + detección en L). Formatos no
  convertibles offline generan stub de aviso en cuarentena (fail-safe).

### ADR-0003 — Motor de anonimización vendored desde cerebro, 100% offline

- **Estado:** Aceptada
- **Contexto:** El `.exe` debe funcionar sin depender del vault en runtime.
- **Decisión:** `alimentador/anonimizador/core.py` es una copia standalone del
  `anonimizar.py` de cerebro (regex: DNI/NIE, tel, email, IBAN, matrícula, CP) +
  NER opcional. Nada de red.
- **Consecuencias:** Si cerebro evoluciona el motor, hay que re-sincronizar la
  copia (anotarlo en el commit). Los mapas real↔placeholder nunca se versionan.

### ADR-0004 — Sidecar "light" por defecto; "--full" solo para zip

- **Estado:** Obsoleta (sustituida por ADR-0009)
- **Contexto:** NSIS no admite archivos >2 GB dentro del instalador. Con
  docling+torch el sidecar pesaba 3,4 GB (model.onnx/safetensors/fp16 del NER
  sumaban 3 GB más hasta caparlos a int8).
- **Decisión (histórica):** Sidecar light sin torch/docling, NER int8 incluido.
- **Consecuencias:** Quedó sustituida por kreuzberg (ADR-0009): ya no hay build
  "full"; el sidecar light con kreuzberg + NER int8 es la única variante.

### ADR-0005 — `datos/` en el app-data del usuario cuando está congelado

- **Estado:** Aceptada
- **Contexto:** Un .exe instalado en `Archivos de programa` no puede escribir junto
  a sí mismo, y los datos reales (sucio/cuarentena) nunca deben ir al repo.
- **Decisión:** En producción, Tauri fija `ETL_DATOS_DIR=<app-data>/datos`; en
  desarrollo `datos/` cuelga de la raíz del repo. `.gitignore` excluye todo
  `datos/**` salvo los `.gitkeep`.
- **Consecuencias:** Cada usuario tiene su propio pipeline aislado; el repo solo
  contiene código y estructura.

### ADR-0006 — NER local piily-large ONNX int8, solo clases de alto valor

- **Estado:** Aceptada
- **Contexto:** El regex cubre PII estructurado; el texto libre (nombres, entidades,
  lugares) necesita NER. Debía ser offline, CPU y con pocos falsos positivos.
- **Decisión:** `Jwuthrich/piily-large` (Apache-2.0, ~309 MB int8, corre con
  onnxruntime en CPU). Solo se mapean PERSON/ORG/LOCATION/ADDRESS/DATE; el resto
  de clases (VEHICLE_ID, TAX_ID...) se ignoran porque regex ya cubre los
  estructurados. Descarga: `python scripts/descargar_modelo_ner.py`.
- **Consecuencias:** Sin el modelo descargado, el sistema funciona solo con
  regex (la GUI lo indica en la barra lateral). Verificado: `María González` →
  `[PERSONA-1]`, 0 residuales.

### ADR-0007 — GUI vanilla stdlib como opción por defecto (variante ligera)

- **Estado:** Aceptada
- **Contexto:** El sidecar con GUI Streamlit pesaba ~517 MB porque su árbol de
  dependencias (pandas, pyarrow, altair, tornado…) suma ~250 MB. El núcleo ETL
  no necesita nada de eso.
- **Decisión:** La GUI por defecto es HTML/JS vanilla servido por
  `alimentador/api.py` (stdlib `http.server`, API REST) desde
  `alimentador/web/`. Streamlit queda como extra opcional `gui-streamlit`
  (`alimentador/app.py`) solo para desarrollo. En el sidecar light se excluyen
  además la pila pesada de la GUI Streamlit; los formatos que kreuzberg no
  convierte generan stub en cuarentena (fail-safe).
- **Consecuencias:** El sidecar light queda en ~250-300 MB (frente a ~542 MB
  con Streamlit+markitdown). El NER int8 sí va incluido.

### ADR-0009 — kreuzberg como conversor multiformato de la fase T

- **Estado:** Aceptada
- **Contexto:** markitdown resultaba endeble con formatos reales (PDFs con layout,
  Office) y docling arrastra torch (CUDA, >2 GB) que hinchaba el sidecar hasta
  3,4 GB e impedía el instalador NSIS.
- **Decisión:** `kreuzberg` (biblioteca Rust con binding Python, `pip install
  kreuzberg`): PDF (pdfium), Office, HTML, imágenes, audio… sin torch. La fase
  T pasa a `kreuzberg.extract_file_sync`; si un formato falla, se genera un
  stub de aviso en cuarentena (fail-safe). markitdown y docling quedan fuera
  de `pyproject.toml` y del sidecar.
- **Consecuencias:** El sidecar baja de ~402 MB a ~250-300 MB (sin pandas,
  pyarrow, cv2 ni torch). Verificado: HTML → markdown correcto; PDF inválido →
  stub fail-safe.

### ADR-0008 — Build del shell Tauri con target MSVC (no GNU) vía xwin sin admin

- **Estado:** Aceptada
- **Contexto:** El primer build salió con el target `x86_64-pc-windows-gnu` (había
  toolchain GNU + mingw en la máquina, sin MSVC) y el `ETL.exe` resultante **no
  arrancaba** en Windows: `error while loading shared libraries:
  api-ms-win-core-winrt-error-l1-1-0.dll` (los API-set WinRT no resuelven con el
  loader mingw). Tauri en Windows requiere MSVC. La máquina no es admin, así que
  no se podían instalar VS Build Tools ni crear symlinks.
- **Decisión:** Compilar con `cargo build --release --target x86_64-pc-windows-msvc`
  usando host GNU + [`cargo-xwin`](https://github.com/Jake-Shadle/cargo-xwin) para
  descargar CRT/SDK, `rust-lld` copiado como `lld-link.exe`, y un
  `.cargo/config.toml` local (gitignored) con `-L` a las libs del SDK
  (`sdk/lib/um/x86_64`, `sdk/lib/ucrt/x86_64`, `crt/lib/x86_64`). Para el recurso
  Windows (tauri-winres necesita `rc.exe`) se usa `windres` de MinGW vía
  `RC=<ruta windres>`. Además `vswhom-sys` (que exige cl.exe) se sustituye por un
  stub en Rust puro en `vendor/vswhom-sys` vía `[patch.crates-io]`, y
  `bundle.icon` va vacío para no compilar `.rc` de icono.
- **Consecuencias:** `ETL.exe` MSVC de ~9 MB que arranca y sirve la GUI
  (verificado: 8501 en escucha, API OK). En máquinas con VS Build Tools basta
  `npx tauri build` sin nada de esto. El sidecar se nombra
  `etl-server-x86_64-pc-windows-msvc.exe` (`--target-triple`).

## Seguridad

- 100% offline: ni la GUI ni el motor de anonimización hacen llamadas de red.
- El anonimizador es fail-closed: la fase L bloquea la admisión si quedan PII
  regex residuales fuera de placeholders.
- `datos/`, `salida/`, `dist-portable/`, los mapas real↔placeholder y el modelo
  NER descargado nunca se versionan (ver `.gitignore`).
- La anonimización se hace fuera del vault, como manda el AGENTS.md de
  cerebro: a `archivos/entradas/` solo llega material ya sanitizado.
