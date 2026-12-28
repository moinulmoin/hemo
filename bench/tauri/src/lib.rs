use std::{fs, io::Write, path::PathBuf};
use tauri::Manager;

fn path(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    if let Some(dir) = std::env::var_os("NOTES_PORTABLE_DIR") {
        return Ok(PathBuf::from(dir).join("notes.json"));
    }
    app.path()
        .app_data_dir()
        .map(|p| p.join("notes.json"))
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn load(app: tauri::AppHandle) -> Result<Option<String>, String> {
    match fs::read_to_string(path(&app)?) {
        Ok(text) => Ok(Some(text)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
fn save(app: tauri::AppHandle, data: String) -> Result<(), String> {
    let file = path(&app)?;
    let dir = file.parent().unwrap();
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let mut tmp = tempfile::NamedTempFile::new_in(dir).map_err(|e| e.to_string())?;
    tmp.write_all(data.as_bytes())
        .and_then(|_| tmp.as_file().sync_all())
        .map_err(|e| e.to_string())?;
    tmp.persist(&file).map_err(|e| e.to_string())?;
    #[cfg(unix)]
    fs::File::open(dir)
        .and_then(|d| d.sync_all())
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let window =
                tauri::WebviewWindowBuilder::from_config(app, &app.config().app.windows[0])?;
            #[cfg(desktop)]
            let window = match std::env::var_os("NOTES_PORTABLE_DIR") {
                Some(dir) => window.data_directory(PathBuf::from(dir).join("webview")),
                None => window,
            };
            window.build()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![load, save])
        .run(tauri::generate_context!())
        .expect("start Notes");
}
