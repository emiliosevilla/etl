//! ETL — alimentador Tauri del vault cerebro.
//!
//! La app abre una webview sobre la GUI servida en local por el sidecar
//! `etl-server-<triple>.exe` (PyInstaller, empaquetado como `externalBin`).
//! Al arrancar, elige un **puerto libre dinámico** (para no chocar con sidecars
//! zombie de ejecuciones anteriores), lanza el sidecar con ese puerto y
//! `ETL_DATOS_DIR` apuntando al app-data del usuario, espera a que responda y
//! crea la ventana sobre `http://127.0.0.1:<puerto>`. Al cerrar, mata el sidecar.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent};

struct Sidecar(Mutex<Option<Child>>);

/// Puerto libre en 127.0.0.1 (evita colisiones con procesos previos)."""
fn free_port() -> u16 {
    TcpListener::bind(("127.0.0.1", 0))
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .unwrap_or(8501)
}

/// Nombres de sidecar candidatos, primero el del target de esta build.
fn sidecar_names() -> [&'static str; 3] {
    if cfg!(target_env = "msvc") {
        [
            "etl-server-x86_64-pc-windows-msvc.exe",
            "etl-server-x86_64-pc-windows-gnu.exe",
            "etl-server.exe",
        ]
    } else {
        [
            "etl-server-x86_64-pc-windows-gnu.exe",
            "etl-server-x86_64-pc-windows-msvc.exe",
            "etl-server.exe",
        ]
    }
}

/// Localiza el sidecar empaquetado. En release NUNCA se mira el dir de desarrollo
/// (env!("CARGO_MANIFEST_DIR") queda fijado en el .exe y apuntaría a un sidecar
/// viejo si la carpeta del repo sigue existiendo en la máquina).
fn sidecar_path(app: &tauri::AppHandle) -> Option<PathBuf> {
    let names = sidecar_names();
    let mut dirs: Vec<PathBuf> = vec![];
    if cfg!(debug_assertions) {
        dirs.push(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("binaries"));
    }
    if let Ok(resource_dir) = app.path().resource_dir() {
        dirs.push(resource_dir.join("binaries"));
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            dirs.push(dir.join("binaries"));
            dirs.push(dir.join("resources").join("binaries"));
        }
    }
    for dir in dirs {
        for name in names {
            let candidate = dir.join(name);
            if candidate.is_file() {
                return Some(candidate);
            }
        }
    }
    None
}

fn wait_for_server(port: u16, timeout: Duration) -> bool {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(300));
    }
    false
}

fn main() {
    tauri::Builder::default()
        .manage(Sidecar(Mutex::new(None)))
        .setup(|app| {
            let app_data = app.path().app_data_dir()?;
            std::fs::create_dir_all(&app_data)?;
            let datos = app_data.join("datos");
            std::fs::create_dir_all(&datos)?;

            let port = free_port();
            let sidecar = sidecar_path(app.handle())
                .ok_or("sidecar etl-server no encontrado en binaries/")?;
            let log = std::fs::File::create(app_data.join("etl-server.log"))?;
            let child = Command::new(sidecar)
                .arg("--port")
                .arg(port.to_string())
                .env("ETL_DATOS_DIR", &datos)
                .stdout(Stdio::from(log.try_clone()?))
                .stderr(Stdio::from(log))
                .spawn()?;
            *app.handle().state::<Sidecar>().0.lock().unwrap() = Some(child);

            if !wait_for_server(port, Duration::from_secs(90)) {
                eprintln!("El sidecar ETL no respondió en 127.0.0.1:{port} (ver etl-server.log)");
            }

            let url = format!("http://127.0.0.1:{port}")
                .parse()
                .map_err(|e| format!("url no válida: {e}"))?;
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
                .title("ETL — Alimentador de cerebro")
                .inner_size(1440.0, 900.0)
                .build()?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::Destroyed = event {
                let state = window.app_handle().state::<Sidecar>();
                let mut guard = state.0.lock().unwrap();
                if let Some(child) = guard.as_mut() {
                    let _ = child.kill();
                    let _ = child.wait();
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error al ejecutar la app ETL");
}
