#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::{
    env,
    error::Error,
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::{Duration, Instant},
};
use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
struct RuntimeBootstrap {
    mode: String,
    api_base_url: String,
    session_token: String,
}

struct SidecarState {
    child: Mutex<Child>,
}

fn stop_child(child: &mut Child) {
    #[cfg(unix)]
    unsafe {
        let _ = libc::kill(child.id() as i32, libc::SIGTERM);
    }
    #[cfg(windows)]
    {
        let _ = child.kill();
    }

    let deadline = Instant::now() + Duration::from_secs(5);
    while Instant::now() < deadline {
        match child.try_wait() {
            Ok(Some(_)) => return,
            Ok(None) => thread::sleep(Duration::from_millis(50)),
            Err(_) => break,
        }
    }
    let _ = child.kill();
    let _ = child.wait();
}

impl Drop for SidecarState {
    fn drop(&mut self) {
        if let Ok(child) = self.child.get_mut() {
            stop_child(child);
        }
    }
}

fn sidecar_command(resource_dir: &Path) -> Result<Command, Box<dyn Error>> {
    let binary_name = if cfg!(windows) {
        "geomindlite-sidecar.exe"
    } else {
        "geomindlite-sidecar"
    };
    let packaged = resource_dir.join("sidecar").join(binary_name);
    if packaged.is_file() {
        return Ok(Command::new(packaged));
    }

    if !cfg!(debug_assertions) {
        return Err(format!(
            "Packaged Python sidecar is missing: {}",
            packaged.display()
        )
        .into());
    }

    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .ok_or("Cannot resolve repository root")?
        .to_path_buf();
    let python = env::var("GEOMINDLITE_PYTHON").unwrap_or_else(|_| {
        if cfg!(windows) {
            "python".to_string()
        } else {
            "python3".to_string()
        }
    });
    let mut command = Command::new(python);
    command
        .args(["-m", "geomindlite.server.sidecar"])
        .current_dir(&root)
        .env("PYTHONPATH", root.join("src"));
    Ok(command)
}

fn start_sidecar(resource_dir: &Path) -> Result<(Child, RuntimeBootstrap), Box<dyn Error>> {
    let mut command = sidecar_command(resource_dir)?;
    command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .env(
            "GEOMINDLITE_CORS_ORIGINS",
            "tauri://localhost,http://tauri.localhost",
        );
    let mut child = command.spawn()?;
    let stdout = child.stdout.take().ok_or("Sidecar stdout was not piped")?;
    let (sender, receiver) = mpsc::channel();

    thread::spawn(move || {
        let mut line = String::new();
        let result = BufReader::new(stdout).read_line(&mut line).map(|_| line);
        let _ = sender.send(result);
    });

    let line = match receiver.recv_timeout(Duration::from_secs(30)) {
        Ok(Ok(line)) if !line.trim().is_empty() => line,
        Ok(Ok(_)) => {
            let _ = child.kill();
            return Err("Sidecar exited before readiness handshake".into());
        }
        Ok(Err(error)) => {
            let _ = child.kill();
            return Err(error.into());
        }
        Err(error) => {
            let _ = child.kill();
            return Err(format!("Sidecar startup timed out: {error}").into());
        }
    };

    let bootstrap: RuntimeBootstrap = match serde_json::from_str(line.trim()) {
        Ok(value) => value,
        Err(error) => {
            let _ = child.kill();
            return Err(format!("Invalid sidecar readiness message: {error}").into());
        }
    };
    if bootstrap.mode != "desktop"
        || !bootstrap.api_base_url.starts_with("http://127.0.0.1:")
        || bootstrap.session_token.len() < 32
    {
        let _ = child.kill();
        return Err("Sidecar returned an invalid runtime bootstrap".into());
    }
    Ok((child, bootstrap))
}

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let resource_dir = app.path().resource_dir()?;
            let (child, bootstrap) = start_sidecar(&resource_dir)
                .map_err(|error| std::io::Error::other(error.to_string()))?;
            app.manage(SidecarState {
                child: Mutex::new(child),
            });

            let script = format!(
                "window.__GEOMINDLITE_RUNTIME__ = {};",
                serde_json::to_string(&bootstrap)?
            );
            WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::App("index.html".into()),
            )
            .title("GeoMindLite")
            .inner_size(1440.0, 900.0)
            .min_inner_size(960.0, 640.0)
            .initialization_script(&script)
            .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build GeoMindLite desktop shell");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = handle.try_state::<SidecarState>() {
                if let Ok(mut child) = state.child.lock() {
                    stop_child(&mut child);
                }
            }
        }
    });
}
