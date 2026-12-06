//! bookai desktop : une fenêtre native (Tauri 2) qui lance le backend Python
//! (`bookai-server`, sidecar PyInstaller) sur un port libre, attend qu'il
//! réponde, puis navigue vers http://127.0.0.1:<port>/ où le backend sert
//! l'API et la GUI compilée. À la fermeture, le sidecar est arrêté.
//!
//! La fenêtre principale est créée ici (pas dans tauri.conf.json) pour intercepter
//! `window.open` : une adresse du backend (volet détaché du lecteur, PDF…) ouvre une
//! fenêtre native de plus ; une adresse extérieure s'ouvre dans le navigateur par
//! défaut. Fermer la fenêtre principale quitte l'application (et ses fenêtres).
//!
//! Variables d'environnement : `BOOKS_ROOT` (défaut `~/Mes_Livres`),
//! `BOOKAI_PORT` (défaut : port libre), `WEBKIT_DISABLE_DMABUF_RENDERER`
//! (forcée à 1 sous Linux si absente : WebKitGTK plante à l'ouverture sous
//! Wayland avec les pilotes NVIDIA, « Error 71 dispatching to Wayland display »).

use std::net::{SocketAddr, TcpListener, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent, Wry};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

struct Sidecar(Mutex<Option<CommandChild>>);

fn books_root() -> String {
    if let Ok(v) = std::env::var("BOOKS_ROOT") {
        if !v.is_empty() {
            return v;
        }
    }
    let home = std::env::var("HOME").unwrap_or_else(|_| ".".into());
    format!("{home}/Mes_Livres")
}

fn pick_port() -> u16 {
    if let Ok(v) = std::env::var("BOOKAI_PORT") {
        if let Ok(p) = v.parse::<u16>() {
            return p;
        }
    }
    TcpListener::bind("127.0.0.1:0")
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .unwrap_or(8030)
}

fn wait_port(port: u16, timeout: Duration) -> bool {
    let addr: SocketAddr = format!("127.0.0.1:{port}").parse().expect("adresse");
    let start = Instant::now();
    while start.elapsed() < timeout {
        if TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(250));
    }
    false
}

/// `window.open` d'une page bookai : fenêtre native si l'adresse est celle du backend,
/// navigateur par défaut sinon. La page reçoit `null` (pas de lien `opener`) : les
/// fenêtres se parlent par BroadcastChannel / localStorage, même origine.
fn open_requested(
    app: &AppHandle,
    url: url::Url,
    port: u16,
    counter: Arc<AtomicUsize>,
) -> NewWindowResponse<Wry> {
    let local = url.host_str() == Some("127.0.0.1") && url.port() == Some(port);
    if !local {
        #[allow(deprecated)]
        let _ = app.shell().open(url.as_str(), None);
        return NewWindowResponse::Deny;
    }
    let n = counter.fetch_add(1, Ordering::SeqCst);
    let app2 = app.clone();
    let counter2 = counter.clone();
    let built = WebviewWindowBuilder::new(app, format!("fenetre-{n}"), WebviewUrl::External(url))
        .title("bookai")
        .inner_size(1000.0, 900.0)
        .min_inner_size(360.0, 300.0)
        .on_new_window(move |u, _features| open_requested(&app2, u, port, counter2.clone()))
        .on_document_title_changed(|window, title| {
            let _ = window.set_title(&title);
        })
        .build();
    if let Err(e) = built {
        eprintln!("fenêtre supplémentaire impossible : {e}");
    }
    NewWindowResponse::Deny
}

fn js_escape(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('\'', "\\'")
        .replace('\n', "\\n")
}

pub fn run() {
    #[cfg(target_os = "linux")]
    if std::env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none() {
        std::env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(Sidecar(Mutex::new(None)))
        .setup(|app| {
            let port = pick_port();
            let root = books_root();
            let handle = app.handle().clone();
            let counter = Arc::new(AtomicUsize::new(1));
            let window =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("bookai")
                    .inner_size(1440.0, 920.0)
                    .min_inner_size(900.0, 600.0)
                    .resizable(true)
                    .center()
                    .on_new_window(move |u, _features| {
                        open_requested(&handle, u, port, counter.clone())
                    })
                    .build()?;
            // Fermer la fenêtre principale ferme l'application, volets détachés compris.
            let exit_handle = app.handle().clone();
            window.on_window_event(move |event| {
                if let WindowEvent::Destroyed = event {
                    exit_handle.exit(0);
                }
            });
            // « bookai 1.1.2 » : la version du paquet dans le titre de la fenêtre.
            let _ = window.set_title(&format!("bookai {}", app.package_info().version));

            // BOOKAI_PARENT_PID : le sidecar s'arrête seul si cette fenêtre meurt
            // sans passer par RunEvent::Exit (SIGTERM, plantage).
            let cmd = app
                .shell()
                .sidecar("bookai-server")?
                .args(["serve", "--port", &port.to_string(), "--root", &root])
                .env("BOOKAI_PARENT_PID", std::process::id().to_string());
            let (mut rx, child) = cmd.spawn()?;
            *app.state::<Sidecar>().0.lock().expect("verrou sidecar") = Some(child);

            // Journal du backend sur la sortie d'erreur de l'app (utile en debug),
            // dernières lignes gardées pour les afficher si le démarrage échoue.
            let log: std::sync::Arc<Mutex<Vec<String>>> = Default::default();
            let log_rx = log.clone();
            tauri::async_runtime::spawn(async move {
                while let Some(ev) = rx.recv().await {
                    match ev {
                        CommandEvent::Stdout(l) | CommandEvent::Stderr(l) => {
                            let line = String::from_utf8_lossy(&l).to_string();
                            eprint!("[bookai-server] {line}");
                            let mut g = log_rx.lock().expect("verrou log");
                            g.push(line);
                            if g.len() > 40 {
                                g.remove(0);
                            }
                        }
                        CommandEvent::Terminated(t) => {
                            eprintln!("[bookai-server] terminé : {t:?}");
                        }
                        _ => {}
                    }
                }
            });

            std::thread::spawn(move || {
                if wait_port(port, Duration::from_secs(90)) {
                    let url = url::Url::parse(&format!("http://127.0.0.1:{port}/")).expect("url");
                    if let Err(e) = window.navigate(url) {
                        eprintln!("navigation impossible : {e}");
                    }
                } else {
                    let tail = log.lock().expect("verrou log").join("");
                    let msg = format!(
                        "Le serveur bookai n'a pas démarré sur le port {port}.\\n\\n{}",
                        js_escape(&tail)
                    );
                    let _ = window.eval(&format!(
                        "window.bookaiFailed && window.bookaiFailed('{msg}')"
                    ));
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("construction de l'application bookai")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(child) = app
                    .state::<Sidecar>()
                    .0
                    .lock()
                    .expect("verrou sidecar")
                    .take()
                {
                    let _ = child.kill();
                }
            }
        });
}
