# ETL — Alimentador de cerebro

Ejecutable local (`.exe`) que alimenta el vault Obsidian **cerebro** con
documentación anonimizada, siguiendo un flujo **ETL human-in-the-loop** y
funcionando 100% en máquina (offline, sin enviar nada a la red).

```
E  ingesta guiada  →  datos/sucio/          (documentación en bruto, multiformato)
T  markitdown+docling → datos/transformado/ (.md)
   anonimización   →  datos/cuarentena/     (.md sanitizado, pendiente de inspección humana)
L  aprobación humana → datos/limpio/  +  archivos/entradas/AAAA-MM-DD_slug.md  (vault)
   última pasada de detección PII (fail-closed): si alerta → vuelta a datos/sucio/
```

La conversión a `.md` en la fase T es deliberada: el PII oculto en imágenes,
audio o maquetas no sobrevive a texto plano, así que solo lo convertible a
texto llega a cuarentena.

## Estructura

```
etl/
├── alimentador/
│   ├── app.py            # GUI principal (Streamlit): botones, carpetas y trabajos en vivo
│   ├── carpetas.py       # datos/{sucio,transformado,cuarentena,limpio} + config del vault
│   ├── trabajos.py       # registro de trabajos (en_curso | ok | error) + datos/trabajos.jsonl
│   ├── util.py           # slugs, nombres AAAA-MM-DD_slug.md, destinos sin colisión
│   ├── etl/
│   │   ├── extract.py    # E: ingesta guiada → sucio/
│   │   ├── transform.py  # T: multiformato → .md → anonimizado → cuarentena/
│   │   └── load.py       # L: última pasada PII → limpio/ + entradas/ del vault
│   └── anonimizador/
│       └── core.py       # motor regex (+NER opcional), derivado del anonimizar.py de cerebro
├── datos/                # companion del vault (se crea solo; solo se versionan los .gitkeep)
├── scripts/build_exe.py  # empaqueta dist/ETL.exe con PyInstaller
└── tests/
```

## Uso en desarrollo

```bash
pip install -e .          # streamlit + markitdown
pip install -e .[pdf]     # opcional: docling (PDFs con layout complejo)
pip install -e .[ner]     # opcional: NER local (models/piily-large) para texto libre

streamlit run alimentador/app.py     # o: etl
```

La ruta del vault se configura en la barra lateral (por defecto la carpeta
hermana `../cerebro`, o la variable de entorno `ETL_VAULT_PATH`) y se guarda
en `datos/config.json`.

## Empaquetar el .exe

```bash
pip install -e .[build,pdf]
python scripts/build_exe.py        # → dist/ETL.exe
```

Al ejecutarse, el `.exe` crea `datos/` junto a sí mismo. `datos/` y los
mapas de anonimización nunca se versionan (ver `.gitignore`).

## Seguridad

- 100% offline: ni la GUI ni el motor de anonimización hacen llamadas de red.
- El anonimizador es fail-closed: la fase L bloquea la admisión si quedan
  PII regex residuales fuera de placeholders.
- Los mapas real↔placeholder (si se generan) son solo locales y gitignored.
- La anonimización se hace fuera del vault, como manda el AGENTS.md de
  cerebro: a `archivos/entradas/` solo llega material ya sanitizado.

## Tests

```bash
python -m unittest discover -s tests -v
```
