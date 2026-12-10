"""ETL — Alimentador de cerebro. GUI principal (Streamlit).

Flujo ETL human-in-the-loop, 100% local:

- **E** ingesta guiada → ``datos/sucio/``
- **T** markitdown/docling → ``datos/transformado/`` (.md)
  anonimización (regex + NER local opcional) → ``datos/cuarentena/``
- **L** aprobación humana → última pasada PII → ``datos/limpio/`` y copia a
  ``archivos/entradas/`` del vault; si la última pasada alerta, vuelve a ``sucio/``

Desarrollo:  ``streamlit run alimentador/app.py``  (o ``etl`` tras ``pip install -e .``)
Producción:  la app Tauri (``src-tauri/``) sirve esta GUI desde el sidecar
PyInstaller en ``http://127.0.0.1:8501`` (ver ``scripts/build_sidecar.py``).
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

from alimentador import carpetas
from alimentador.etl import extract, load, transform
from alimentador.trabajos import trabajos

st.set_page_config(page_title="ETL — Alimentador de cerebro", layout="wide")

MAX_PREVIEW = 4000


@st.cache_resource
def modelo_ner():
    """Carga el NER local (piily-large ONNX) una sola vez; None si no está disponible."""
    from alimentador.anonimizador import core as anon

    return anon.load_ner()


def lanzar(tipo: str, archivo: Path, fn, *args) -> None:
    """Lanza una fase ETL en segundo plano registrándola como trabajo."""
    if trabajos.en_curso(tipo, str(archivo)):
        st.warning(f"Ya hay un trabajo «{tipo}» en curso para {archivo.name}.")
        return
    trabajos.ejecutar_async(tipo, archivo, fn, *args)
    st.toast(f"Lanzado «{tipo}» sobre {archivo.name}")
    st.rerun()


def vista_previa(p: Path) -> None:
    try:
        texto = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        st.caption("(sin vista previa de texto)")
        return
    st.code(texto[:MAX_PREVIEW], language="markdown")
    if len(texto) > MAX_PREVIEW:
        st.caption(f"... ({len(texto)} caracteres en total)")


def main() -> None:
    st.title("ETL — Alimentador de cerebro")
    st.caption(
        "E: sucio → T: transformado + anonimizado → cuarentena "
        "→ L: limpio → entradas del vault (última pasada PII, fail-closed)"
    )

    ner = modelo_ner()

    with st.sidebar:
        st.header("Configuración")
        cfg = carpetas.cargar_config()
        ruta_vault = st.text_input(
            "Ruta del vault cerebro",
            value=cfg.get("vault_path") or str(carpetas.candidatos_vault()[0]),
            help="Carpeta del vault Obsidian; debe contener archivos/entradas/. "
            "También se puede fijar con la variable de entorno ETL_VAULT_PATH.",
        )
        if st.button("Guardar ruta del vault"):
            carpetas.guardar_config({"vault_path": ruta_vault})
            st.success("Guardada en datos/config.json")
        vault = carpetas.resolver_vault(ruta_vault)
        if vault:
            st.success(f"Vault OK: {vault}")
        else:
            st.error("Vault no localizado: indica una ruta válida que contenga archivos/entradas/.")
        if ner:
            st.caption("NER local activo (piily-large ONNX)")
        else:
            st.caption(
                "NER no disponible (solo regex). Actívalo con "
                "`pip install -e .[ner]` + `python scripts/descargar_modelo_ner.py`"
            )

    with st.expander("Ingesta guiada (E) — soltar documentación o pegar texto", expanded=True):
        archivos = st.file_uploader(
            "Archivos a enviar a datos/sucio/", accept_multiple_files=True
        )
        texto = st.text_area("O pegar texto directamente (se guarda como .md en sucio/)")
        col1, col2 = st.columns(2)
        if col1.button("Extraer archivos → sucio/") and archivos:
            sucio = carpetas.carpeta("sucio")
            for f in archivos:
                dst = extract.extraer_bytes(f.getvalue(), f.name, sucio)
                st.write(f"- {f.name} → `datos/sucio/{dst.name}`")
            st.rerun()
        if col2.button("Extraer texto → sucio/") and texto.strip():
            dst = extract.extraer_texto(texto, "pegado.md", carpetas.carpeta("sucio"))
            st.write(f"- texto pegado → `datos/sucio/{dst.name}`")
            st.rerun()

    entradas = carpetas.entradas_vault(vault) if vault else None

    columnas = st.columns(4)
    for col, nombre in zip(columnas, carpetas.NOMBRES_CARPETAS):
        with col:
            st.subheader(f"datos/{nombre}/")
            lista = carpetas.listar(nombre)
            if not lista:
                st.caption("vacía")
            for p in lista:
                st.write(f"**{p.name}**")
                st.caption(
                    f"{p.stat().st_size} B · "
                    f"{datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d %H:%M}"
                )
                with st.expander("Ver contenido"):
                    vista_previa(p)
                if nombre == "sucio":
                    if st.button("▶ Transformar (T)", key=f"t-{nombre}-{p.name}"):
                        lanzar("transformar", p, transform.transformar, p, None, ner)
                elif nombre == "transformado":
                    if st.button("▶ Anonimizar → cuarentena", key=f"a-{nombre}-{p.name}"):
                        lanzar(
                            "anonimizar",
                            p,
                            transform.anonimizar_md,
                            p,
                            carpetas.carpeta("cuarentena"),
                            ner,
                        )
                elif nombre == "cuarentena":
                    if entradas is not None and st.button(
                        "✔ Aprobar (L) → limpio + entradas", key=f"ok-{nombre}-{p.name}"
                    ):
                        lanzar("aprobar", p, load.aprobar, p, entradas, None)
                    if st.button("✖ Rechazar → sucio", key=f"no-{nombre}-{p.name}"):
                        lanzar("rechazar", p, load.rechazar, p, None)
                elif nombre == "limpio":
                    st.caption("Admitido: copia en archivos/entradas/ del vault.")

    st.divider()
    if st.button("Refrescar estado de trabajos"):
        st.rerun()
    st.subheader("Trabajos")
    lista_trabajos = trabajos.listar()
    if lista_trabajos:
        st.dataframe(lista_trabajos, use_container_width=True)
    else:
        st.caption("Sin trabajos todavía.")


def cli() -> None:
    """Entrada de consola (``etl``): arranca esta GUI con streamlit."""
    from streamlit.web import cli as stcli

    app_path = str(Path(__file__).resolve())
    sys.argv = ["streamlit", "run", app_path, "--browser.gatherUsageStats=false"]
    raise SystemExit(stcli.main())


if __name__ == "__main__":
    main()
