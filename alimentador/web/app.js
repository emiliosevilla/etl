/* ETL — GUI vanilla (sin dependencias). Habla con /api/* del sidecar. */
"use strict";

const CARPETAS = ["sucio", "transformado", "cuarentena", "limpio"];
const ACCIONES = {
  sucio: [{ tipo: "transformar", etiqueta: "▶ Transformar (T)" }],
  transformado: [{ tipo: "anonimizar", etiqueta: "▶ Anonimizar → cuarentena" }],
  cuarentena: [
    { tipo: "aprobar", etiqueta: "✔ Aprobar (L) → limpio + entradas" },
    { tipo: "rechazar", etiqueta: "✖ Rechazar → sucio" },
  ],
  limpio: [],
};

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
const post = (path, obj) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) });

async function cargarConfig() {
  const c = await api("/api/config");
  document.getElementById("vault").value = c.vault_path || "";
  document.getElementById("build").textContent = `v${c.version} · build ${c.build}`;
  pintarVault(c);
}
function pintarVault(c) {
  const el = document.getElementById("vaultEstado");
  el.textContent = c.vault_ok ? `Vault OK: ${c.vault}` : "Vault no localizado";
  el.className = c.vault_ok ? "ok" : "error";
}

async function cargarCarpetas() {
  const data = await api("/api/carpetas");
  const cont = document.getElementById("columnas");
  cont.innerHTML = "";
  for (const c of CARPETAS) {
    const col = document.createElement("section");
    col.className = "columna";
    let html = `<h2>datos/${c}/</h2>`;
    const lista = data[c] || [];
    if (!lista.length) html += `<p class="vacia">vacía</p>`;
    col.innerHTML = html;
    for (const f of lista) {
      const div = document.createElement("div");
      div.className = "archivo";
      const d = new Date(f.mtime * 1000).toLocaleString("es-ES");
      div.innerHTML = `
        <div class="nombre" title="${esc(f.nombre)}">${esc(f.nombre)}</div>
        <div class="meta">${f.size} B · ${d}</div>
        <div class="acciones"></div>`;
      const acciones = div.querySelector(".acciones");
      const ver = document.createElement("button");
      ver.textContent = "Ver contenido";
      ver.onclick = () => verArchivo(c, f.nombre);
      acciones.appendChild(ver);
      for (const a of ACCIONES[c] || []) {
        const b = document.createElement("button");
        b.textContent = a.etiqueta;
        b.onclick = () => accion(a.tipo, f.nombre);
        acciones.appendChild(b);
      }
      col.appendChild(div);
    }
    cont.appendChild(col);
  }
}

async function cargarTrabajos() {
  const t = await api("/api/trabajos");
  const tb = document.querySelector("#tablaTrabajos tbody");
  tb.innerHTML = "";
  for (const j of t) {
    const tr = document.createElement("tr");
    tr.className = j.estado;
    tr.innerHTML = `<td>${esc(j.id)}</td><td>${esc(j.tipo)}</td><td>${esc(j.archivo)}</td>
      <td>${esc(j.estado)}</td><td>${esc(j.inicio)}</td><td>${esc(j.fin || "")}</td><td>${esc(j.detalle || "")}</td>`;
    tb.appendChild(tr);
  }
}

async function verArchivo(carpeta, nombre) {
  const a = await api(`/api/archivo?carpeta=${encodeURIComponent(carpeta)}&nombre=${encodeURIComponent(nombre)}`);
  document.getElementById("visorTitulo").textContent = `${carpeta}/${a.nombre}`;
  document.getElementById("visorTexto").textContent = a.texto;
  document.getElementById("visor").classList.remove("oculto");
}

async function accion(tipo, nombre) {
  try {
    await post(`/api/${tipo}`, { nombre });
  } catch (e) {
    alert(e.message);
  }
  refrescar();
}

async function extraerArchivos() {
  const input = document.getElementById("files");
  for (const f of input.files) {
    await fetch("/api/extraer", {
      method: "POST",
      headers: { "Content-Type": f.type || "application/octet-stream", "X-Nombre-Archivo": f.name },
      body: f,
    });
  }
  input.value = "";
  refrescar();
}

async function extraerTexto() {
  const texto = document.getElementById("texto").value;
  if (!texto.trim()) return;
  await post("/api/extraer", { nombre: "pegado.md", texto });
  document.getElementById("texto").value = "";
  refrescar();
}

async function guardarConfig() {
  const c = await post("/api/config", { vault_path: document.getElementById("vault").value });
  pintarVault(c);
  refrescar();
}

async function refrescar() {
  try {
    await cargarCarpetas();
    await cargarTrabajos();
  } catch (e) {
    console.error(e);
  }
}

document.getElementById("btnExtraer").onclick = extraerArchivos;
document.getElementById("btnTexto").onclick = extraerTexto;
document.getElementById("guardarCfg").onclick = guardarConfig;
document.getElementById("cerrarVisor").onclick = () =>
  document.getElementById("visor").classList.add("oculto");

cargarConfig();
refrescar();
setInterval(refrescar, 2000);
