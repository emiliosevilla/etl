//! ETL — alimentador Tauri del vault cerebro.
//!
//! La app abre una webview sobre la GUI Streamlit servida en local por el
//! sidecar `etl-server-<triple>.exe` (PyInstaller, empaquetado como
//! `externalBin`). Al arrancar, lanza el sidecar como proceso hijo con
//! `ETL_DATOS_DIR` apuntando al app-data del usuario, espera a que responda
//! en 127.0.0.1:8501 y al cerrar la ventana mata el sidecar.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, WindowEvent};

const PORT: u16 = 8501;

struct Sidecar(Mutex<Option<Child>>);

/// Localiza el sidecar empaquetado (producción: junto a los recursos del
/// bundle; desarrollo: en src-tauri/binaries).
fn sidecar_path(app: &tauri::AppHandle) -> Option<PathBuf> {
    let names = [
        "etl-server-x86_64-pc-windows-gnu.exe",
        "etl-server-x86_64-pc-windows-msvc.exe",
        "etl-server.exe",
    ];
    let mut dirs: Vec<PathBuf> = vec![PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("binaries")];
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

            let sidecar = sidecar_path(app.handle())
                .ok_or("sidecar etl-server no encontrado en binaries/")?;
            let log = std::fs::File::create(app_data.join("etl-server.log"))?;
            let child = Command::new(sidecar)
                .arg("--port")
                .arg(PORT.to_string())
                .env("ETL_DATOS_DIR", &datos)
                .stdout(Stdio::from(log.try_clone()?))
                .stderr(Stdio::from(log))
                .spawn()?;
            *app.handle().state::<Sidecar>().0.lock().unwrap() = Some(child);

            if !wait_for_server(PORT, Duration::from_secs(90)) {
                eprintln!("El sidecar ETL no respondió en 127.0.0.1:{PORT} (ver etl-server.log)");
            }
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
