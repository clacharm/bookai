//! bookai desktop : une fenêtre native (Tauri 2) qui lance le backend Python
//! (`bookai-server`, PyInstaller en dossier, dans les ressources de l'app) sur un
//! port libre, attend qu'il réponde, puis navigue vers http://127.0.0.1:<port>/ où
//! le backend sert l'API et la GUI compilée. À la fermeture, le backend est arrêté.
//!
//! Démarrage surveillé : la sortie du backend est écrite dans `serveur.log`
//! (`~/Library/Logs/bookai/` sous macOS, `$XDG_STATE_HOME/bookai/` ou
//! `~/.local/state/bookai/` sous Linux ; le journal précédent reste en `.1`). Un
//! backend qui s'arrête avant d'être prêt est relancé une fois, sur un autre port ;
//! au second échec, la fenêtre affiche l'erreur et la fin du journal tout de suite.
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

use std::fs::{File, OpenOptions};
use std::io::Write;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU16, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent, Wry};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

/// Backend en cours et drapeau de fermeture (un backend arrêté par la fermeture
/// de l'app n'est pas relancé).
struct Sidecar {
    child: Mutex<Option<CommandChild>>,
    exiting: AtomicBool,
}

/// Essais de démarrage du backend avant d'afficher l'erreur.
const ATTEMPTS: u32 = 2;
/// Délai maximal d'attente du port, tous essais confondus.
const READY_TIMEOUT: Duration = Duration::from_secs(120);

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
    free_port()
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .unwrap_or(8030)
}

fn port_open(port: u16) -> bool {
    let addr: SocketAddr = format!("127.0.0.1:{port}").parse().expect("adresse");
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

/// Dossier du journal du backend (créé au besoin).
fn log_dir() -> PathBuf {
    let home = PathBuf::from(std::env::var("HOME").unwrap_or_else(|_| ".".into()));
    let dir = if cfg!(target_os = "macos") {
        home.join("Library/Logs/bookai")
    } else {
        match std::env::var("XDG_STATE_HOME") {
            Ok(v) if !v.is_empty() => PathBuf::from(v).join("bookai"),
            _ => home.join(".local/state/bookai"),
        }
    };
    let _ = std::fs::create_dir_all(&dir);
    dir
}

/// `serveur.log` neuf à chaque lancement de l'app ; le précédent devient `serveur.log.1`.
fn open_log() -> (PathBuf, Option<File>) {
    let path = log_dir().join("serveur.log");
    let _ = std::fs::rename(&path, path.with_extension("log.1"));
    let file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .ok();
    (path, file)
}

/// Horodatage UTC « 2026-12-10 14:02:05 UTC » (sans dépendance de date).
fn utc_now() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let (days, rem) = ((secs / 86_400) as i64, secs % 86_400);
    // Jours depuis 1970 -> date civile (algorithme de H. Hinnant).
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02} {:02}:{:02}:{:02} UTC",
        rem / 3600,
        rem / 60 % 60,
        rem % 60
    )
}

/// Journal du backend : fichier, sortie d'erreur de l'app, et dernières lignes
/// gardées pour les afficher si le démarrage échoue.
#[derive(Clone)]
struct ServerLog {
    file: Arc<Mutex<Option<File>>>,
    tail: Arc<Mutex<Vec<String>>>,
}

impl ServerLog {
    fn write(&self, line: &str) {
        eprint!("[bookai-server] {line}");
        if let Some(f) = self.file.lock().expect("verrou journal").as_mut() {
            let _ = f.write_all(line.as_bytes());
            let _ = f.flush();
        }
        let mut tail = self.tail.lock().expect("verrou journal");
        tail.push(line.to_string());
        if tail.len() > 40 {
            tail.remove(0);
        }
    }

    fn note(&self, msg: &str) {
        self.write(&format!("--- {} : {msg}\n", utc_now()));
    }

    fn tail(&self) -> String {
        self.tail.lock().expect("verrou journal").join("")
    }
}

/// Exécutable du backend : `server/bookai-server` dans les ressources de l'app
/// (PyInstaller en dossier : rien à décompresser au lancement). `server/` et non
/// `bookai-server/` : l'ancien sidecar en un seul fichier portait ce nom dans target/.
fn server_exe(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .resource_dir()
        .map_err(|e| format!("ressources introuvables : {e}"))?;
    let exe = dir.join("server").join("bookai-server");
    if exe.is_file() {
        Ok(exe)
    } else {
        Err(format!("backend absent : {}", exe.display()))
    }
}

/// Lance le backend et suit sa sortie ; le relance une fois s'il s'arrête avant
/// d'être prêt. `failed` passe à vrai quand tous les essais ont échoué.
fn supervise(
    app: AppHandle,
    port: Arc<AtomicU16>,
    root: String,
    log: ServerLog,
    ready: Arc<AtomicBool>,
    failed: Arc<AtomicBool>,
) {
    tauri::async_runtime::spawn(async move {
        let version = app.package_info().version.to_string();
        for attempt in 1..=ATTEMPTS {
            if attempt > 1 {
                port.store(free_port(), Ordering::SeqCst); // le port était peut-être pris
            }
            let p = port.load(Ordering::SeqCst);
            log.note(&format!(
                "bookai {version}, essai {attempt}/{ATTEMPTS}, port {p}, racine {root}, PATH={}",
                std::env::var("PATH").unwrap_or_default()
            ));
            let spawned = server_exe(&app).and_then(|exe| {
                app.shell()
                    .command(exe)
                    .args(["serve", "--port", &p.to_string(), "--root", &root])
                    .env("BOOKAI_PARENT_PID", std::process::id().to_string())
                    .spawn()
                    .map_err(|e| format!("lancement impossible : {e}"))
            });
            let (mut rx, child) = match spawned {
                Ok(pair) => pair,
                Err(e) => {
                    log.note(&e);
                    continue;
                }
            };
            log.note(&format!("backend lancé (pid {})", child.pid()));
            *app.state::<Sidecar>().child.lock().expect("verrou sidecar") = Some(child);
            while let Some(ev) = rx.recv().await {
                match ev {
                    CommandEvent::Stdout(l) | CommandEvent::Stderr(l) => {
                        log.write(&String::from_utf8_lossy(&l));
                    }
                    CommandEvent::Error(e) => log.note(&format!("erreur : {e}")),
                    CommandEvent::Terminated(t) => {
                        log.note(&format!(
                            "backend arrêté : code {:?}, signal {:?}",
                            t.code, t.signal
                        ));
                        break;
                    }
                    _ => {}
                }
            }
            if ready.load(Ordering::SeqCst) || app.state::<Sidecar>().exiting.load(Ordering::SeqCst)
            {
                return; // arrêt après le démarrage, ou fermeture de l'app : pas de relance
            }
        }
        failed.store(true, Ordering::SeqCst);
    });
}

/// `window.open` d'une page bookai : fenêtre native si l'adresse est celle du backend,
/// navigateur par défaut sinon. La page reçoit `null` (pas de lien `opener`) : les
/// fenêtres se parlent par BroadcastChannel / localStorage, même origine.
fn open_requested(
    app: &AppHandle,
    url: url::Url,
    port: Arc<AtomicU16>,
    counter: Arc<AtomicUsize>,
) -> NewWindowResponse<Wry> {
    let local =
        url.host_str() == Some("127.0.0.1") && url.port() == Some(port.load(Ordering::SeqCst));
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
        .on_new_window(move |u, _features| open_requested(&app2, u, port.clone(), counter2.clone()))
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
        .manage(Sidecar {
            child: Mutex::new(None),
            exiting: AtomicBool::new(false),
        })
        .setup(|app| {
            let port = Arc::new(AtomicU16::new(pick_port()));
            let root = books_root();
            let handle = app.handle().clone();
            let counter = Arc::new(AtomicUsize::new(1));
            let window_port = port.clone();
            let window =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("bookai")
                    .inner_size(1440.0, 920.0)
                    .min_inner_size(900.0, 600.0)
                    .resizable(true)
                    .center()
                    .on_new_window(move |u, _features| {
                        open_requested(&handle, u, window_port.clone(), counter.clone())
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

            let (log_path, file) = open_log();
            let log = ServerLog {
                file: Arc::new(Mutex::new(file)),
                tail: Default::default(),
            };
            let ready = Arc::new(AtomicBool::new(false));
            let failed = Arc::new(AtomicBool::new(false));
            // BOOKAI_PARENT_PID (posé par supervise) : le backend s'arrête seul si cette
            // fenêtre meurt sans passer par RunEvent::Exit (SIGTERM, plantage).
            supervise(
                app.handle().clone(),
                port.clone(),
                root,
                log.clone(),
                ready.clone(),
                failed.clone(),
            );

            std::thread::spawn(move || {
                let start = Instant::now();
                while start.elapsed() < READY_TIMEOUT && !failed.load(Ordering::SeqCst) {
                    let p = port.load(Ordering::SeqCst);
                    if port_open(p) {
                        ready.store(true, Ordering::SeqCst);
                        let url = url::Url::parse(&format!("http://127.0.0.1:{p}/")).expect("url");
                        if let Err(e) = window.navigate(url) {
                            eprintln!("navigation impossible : {e}");
                        }
                        return;
                    }
                    std::thread::sleep(Duration::from_millis(250));
                }
                let msg = format!(
                    "Le serveur bookai n'a pas démarré.\nJournal : {}\n\n{}",
                    log_path.display(),
                    log.tail()
                );
                let _ = window.eval(format!(
                    "window.bookaiFailed && window.bookaiFailed('{}')",
                    js_escape(&msg)
                ));
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("construction de l'application bookai")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                let state = app.state::<Sidecar>();
                state.exiting.store(true, Ordering::SeqCst);
                let child = state.child.lock().expect("verrou sidecar").take();
                if let Some(child) = child {
                    let _ = child.kill();
                }
            }
        });
}
