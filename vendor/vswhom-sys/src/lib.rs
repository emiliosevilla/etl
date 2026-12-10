//! Stub en Rust puro de `vswhom-sys` (API idéntica, sin C++).
//!
//! El crate original compila `ext/vswhom.cpp` con cl.exe/clang-cl para localizar
//! Visual Studio/SDK en build time (tauri-winres). En builds sin VS instalado
//! (xwin) ese C++ no se puede compilar; como con `bundle.icon = []` tauri-winres
//! no llega a llamar a estas funciones, devolvemos "no encontrado".

use libc::{c_int, wchar_t};

#[repr(C)]
pub struct Find_Result {
    /// Zero if no Windows SDK found.
    pub windows_sdk_version: c_int,

    pub windows_sdk_root: *mut wchar_t,
    pub windows_sdk_um_library_path: *mut wchar_t,
    pub windows_sdk_ucrt_library_path: *mut wchar_t,

    pub vs_exe_path: *mut wchar_t,
    pub vs_library_path: *mut wchar_t,
}

#[no_mangle]
pub extern "C" fn vswhom_find_visual_studio_and_windows_sdk() -> Find_Result {
    Find_Result {
        windows_sdk_version: 0,
        windows_sdk_root: std::ptr::null_mut(),
        windows_sdk_um_library_path: std::ptr::null_mut(),
        windows_sdk_ucrt_library_path: std::ptr::null_mut(),
        vs_exe_path: std::ptr::null_mut(),
        vs_library_path: std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "C" fn vswhom_free_resources(_result: *mut Find_Result) {}
