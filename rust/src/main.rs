//! Final Tester - testy końcowe laptopa (Windows i Linux) z raportem PDF. Port z tester.py, bez kamery.
#![cfg_attr(windows, windows_subsystem = "windows")]
mod hw;

use hw::{Adapter, R, Res, TESTS};
use iced::keyboard::key::{Code, Code::*, Physical};
use iced::keyboard::{self, Event as KeyEv};
use iced::widget::{button, canvas, center, checkbox, column, container, mouse_area, row, scrollable, space, text, text_input};
use iced::{Center, Color, Element, Fill, Point, Rectangle, Renderer, Size, Subscription, Task, Theme, mouse, window};
use std::collections::{BTreeSet, HashSet, VecDeque};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

fn main() -> iced::Result {
    iced::application(App::new, App::update, App::view)
        .title("Final Tester")
        .subscription(App::subscription)
        .settings(iced::Settings { default_text_size: 18.into(), ..Default::default() })
        .window(window::Settings {
            size: Size::new(1150.0, 740.0),
            icon: window::icon::from_rgba(include_bytes!("../assets/icon64.rgba").to_vec(), 64, 64).ok(),
            ..Default::default()
        })
        .run()
}

// ---------------------------------------------------------------- układ klawiatury ANSI (US)
// (etykieta, klawisz fizyczny, szerokość, wysokość) w jednostkach klawisza; None = przerwa.
type K = (&'static str, Option<Code>, f32, f32);
const fn k(l: &'static str, c: Code) -> K { (l, Some(c), 1.0, 1.0) }
const fn kw(l: &'static str, c: Code, w: f32) -> K { (l, Some(c), w, 1.0) }
const fn gap(w: f32) -> K { ("", None, w, 1.0) }

#[derive(Clone)]
pub struct Key { label: &'static str, code: Code, x: f32, y: f32, w: f32, h: f32 }

fn lay(mut x: f32, y: f32, row: &[K]) -> Vec<Key> {
    let mut out = vec![];
    for &(label, code, w, h) in row {
        if let Some(code) = code {
            out.push(Key { label, code, x, y, w, h });
        }
        x += w;
    }
    out
}

const RY: [f32; 6] = [0.0, 1.25, 2.25, 3.25, 4.25, 5.25]; // y rzędów; odstęp pod F-ami

fn main_keys() -> Vec<Key> {
    let f = [F1, F2, F3, F4, F5, F6, F7, F8, F9, F10, F11, F12];
    let fl = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12"];
    let fk = |i: usize| k(fl[i], f[i]);
    [
        lay(0.0, RY[0], &[k("Esc", Escape), gap(1.0), fk(0), fk(1), fk(2), fk(3), gap(0.5), fk(4), fk(5), fk(6), fk(7),
            gap(0.5), fk(8), fk(9), fk(10), fk(11)]),
        lay(0.0, RY[1], &[k("`", Backquote), k("1", Digit1), k("2", Digit2), k("3", Digit3), k("4", Digit4), k("5", Digit5),
            k("6", Digit6), k("7", Digit7), k("8", Digit8), k("9", Digit9), k("0", Digit0), k("-", Minus), k("=", Equal),
            kw("Backspace", Backspace, 2.0)]),
        lay(0.0, RY[2], &[kw("Tab", Tab, 1.5), k("Q", KeyQ), k("W", KeyW), k("E", KeyE), k("R", KeyR), k("T", KeyT),
            k("Y", KeyY), k("U", KeyU), k("I", KeyI), k("O", KeyO), k("P", KeyP), k("[", BracketLeft), k("]", BracketRight),
            kw("\\", Backslash, 1.5)]),
        lay(0.0, RY[3], &[kw("Caps Lock", CapsLock, 1.75), k("A", KeyA), k("S", KeyS), k("D", KeyD), k("F", KeyF),
            k("G", KeyG), k("H", KeyH), k("J", KeyJ), k("K", KeyK), k("L", KeyL), k(";", Semicolon), k("'", Quote),
            kw("Enter", Enter, 2.25)]),
        lay(0.0, RY[4], &[kw("Shift", ShiftLeft, 2.25), k("Z", KeyZ), k("X", KeyX), k("C", KeyC), k("V", KeyV),
            k("B", KeyB), k("N", KeyN), k("M", KeyM), k(",", Comma), k(".", Period), k("/", Slash),
            kw("Shift", ShiftRight, 2.75)]),
        // Fn nie dociera do systemu - pomijamy
        lay(0.0, RY[5], &[kw("Ctrl", ControlLeft, 1.5), gap(1.0), kw("Win", SuperLeft, 1.25), kw("Alt", AltLeft, 1.25),
            kw("Spacja", Space, 5.5), kw("Alt", AltRight, 1.25), kw("Win", SuperRight, 1.25), gap(1.0),
            kw("Ctrl", ControlRight, 1.5)]),
        lay(15.5, RY[0], &[k("PrtSc", PrintScreen), k("ScrLk", ScrollLock), k("Pause", Pause)]),
        lay(15.5, RY[1], &[k("Ins", Insert), k("Home", Home), k("PgUp", PageUp)]),
        lay(15.5, RY[2], &[k("Del", Delete), k("End", End), k("PgDn", PageDown)]),
        lay(16.5, RY[4], &[k("↑", ArrowUp)]),
        lay(15.5, RY[5], &[k("←", ArrowLeft), k("↓", ArrowDown), k("→", ArrowRight)]),
    ]
    .concat()
}

fn numpad_keys() -> Vec<Key> {
    [
        lay(19.0, RY[1], &[k("Num", NumLock), k("/", NumpadDivide), k("*", NumpadMultiply), k("-", NumpadSubtract)]),
        lay(19.0, RY[2], &[k("7", Numpad7), k("8", Numpad8), k("9", Numpad9), ("+", Some(NumpadAdd), 1.0, 2.0)]),
        lay(19.0, RY[3], &[k("4", Numpad4), k("5", Numpad5), k("6", Numpad6)]),
        lay(19.0, RY[4], &[k("1", Numpad1), k("2", Numpad2), k("3", Numpad3), ("Enter", Some(NumpadEnter), 1.0, 2.0)]),
        lay(19.0, RY[5], &[kw("0", Numpad0, 2.0), k(".", NumpadDecimal)]),
    ]
    .concat()
}

// ---------------------------------------------------------------- stan
#[derive(Debug, Clone)]
enum Msg {
    Win(Option<window::Id>),
    Operator(String),
    Repair(String),
    Toggle(&'static str, bool),
    ToggleAll(bool),
    RunOne(&'static str),
    RunAll,
    RunPending,
    Pdf,
    Ask(Act),
    Key(KeyEv),
    Pad(bool),
    Finish(bool), // true = "Zakończ test", false = "uszkodzony" / anuluj
    Tp(TpEv),
    Next,
    Answer(bool),
    PollBtn(bool), // true = przerwij / błąd, false = "Port nie działa"
    UsbN(String),
    UsbStart,
    Tick,
    CloseInfo,
    Monitor(Option<Size>),
    Scale(f32),
}

#[derive(Debug, Clone, Copy)]
enum Act { Run, Skip, Stop }
#[derive(Debug, Clone, Copy)]
enum TpEv { Move(usize, usize), L, R, S }

enum View {
    Main,
    Ask(&'static str),
    Kbd { hit: HashSet<Code>, pad: bool },
    Tp { hit: HashSet<(usize, usize)>, acts: [bool; 3] },
    Screen(usize),
    Busy(std::thread::JoinHandle<R>),
    Confirm(String, Then),
    Poll(&'static str, String, Poll),
    UsbCount(String),
    Info(String),
}

/// Co zrobić z odpowiedzią Tak/Nie.
enum Then {
    Screen,
    Sound(#[allow(dead_code)] rodio::MixerDeviceSink), // gra, dopóki żyje
    Mic(hw::Mic),
    Kbd(Vec<&'static str>),
    Tp(Vec<String>),
    Charge(String, f32),
}

enum Poll {
    Usb { n: usize, i: usize, inserted: bool, res: Vec<bool>, base: BTreeSet<String> },
    Charge { phase: u8, t: Instant },
    Lan { probe: LanProbe, t: Option<Instant> },
}

/// Odpytuje karty LAN w tle (PowerShell trwa ~1 s, GUI nie może na to czekać); kończy się z Drop.
struct LanProbe { latest: Arc<Mutex<Option<Vec<Adapter>>>>, stop: Arc<AtomicBool> }
impl LanProbe {
    fn new() -> Self {
        let p = LanProbe { latest: Default::default(), stop: Default::default() };
        let (latest, stop) = (p.latest.clone(), p.stop.clone());
        std::thread::spawn(move || {
            while !stop.load(Ordering::Relaxed) {
                *latest.lock().unwrap() = Some(hw::lan_adapters());
                std::thread::sleep(Duration::from_millis(500));
            }
        });
        p
    }
}
impl Drop for LanProbe {
    fn drop(&mut self) { self.stop.store(true, Ordering::Relaxed); }
}

const COLORS: [Color; 6] = [
    Color::from_rgb(1.0, 0.0, 0.0), Color::from_rgb(0.0, 1.0, 0.0), Color::from_rgb(0.0, 0.0, 1.0),
    Color::WHITE, Color::BLACK, Color::from_rgb(0.5, 0.5, 0.5),
];
const GREEN: Color = Color::from_rgb(0.30, 0.80, 0.30);
const TP_COLS: usize = 4;
const TP_ROWS: usize = 3;
const TP_W: f32 = 170.0;
const TP_H: f32 = 130.0;
const TP_ACTS: [&str; 3] = ["lewy klik", "prawy klik", "przewijanie"];
const U: f32 = 46.0; // px na jednostkę klawisza

struct App {
    win: Option<window::Id>,
    info: Vec<(String, String)>,
    operator: String,
    repair: String,
    on: BTreeSet<&'static str>,
    results: Res,
    queue: VecDeque<&'static str>,
    serial: bool,
    current: &'static str,
    view: View,
    keys: Vec<Key>,
    pad_keys: Vec<Key>,
    monitor: (Option<Size>, f32),
}

fn chosen_path() -> std::path::PathBuf { hw::out_dir().join("wybrane_testy.json") }

impl App {
    fn new() -> (Self, Task<Msg>) {
        let _ = std::fs::create_dir_all(hw::out_dir());
        let saved: Option<Vec<String>> =
            std::fs::read_to_string(chosen_path()).ok().and_then(|s| serde_json::from_str(&s).ok());
        let on = match saved {
            Some(v) => TESTS.iter().map(|t| t.1).filter(|id| v.iter().any(|s| s == id)).collect(),
            None => TESTS.iter().map(|t| t.1).collect(),
        };
        let app = App {
            win: None,
            info: hw::sysinfo(),
            operator: String::new(),
            repair: String::new(),
            on,
            results: Res::new(),
            queue: VecDeque::new(),
            serial: false,
            current: "",
            view: View::Main,
            keys: main_keys(),
            pad_keys: numpad_keys(),
            monitor: (None, 1.0),
        };
        (app, window::latest().map(Msg::Win))
    }

    fn choose(&mut self, on: BTreeSet<&'static str>) {
        self.on = on;
        let _ = std::fs::write(chosen_path(), serde_json::to_string(&self.on).unwrap_or_default());
    }

    fn update(&mut self, msg: Msg) -> Task<Msg> {
        match msg {
            Msg::Win(w) => self.win = w,
            Msg::Operator(s) => self.operator = s,
            Msg::Repair(s) => self.repair = s,
            Msg::Toggle(id, b) => {
                let mut on = self.on.clone();
                if b { on.insert(id); } else { on.remove(id); }
                self.choose(on);
            }
            Msg::ToggleAll(b) => self.choose(if b { TESTS.iter().map(|t| t.1).collect() } else { BTreeSet::new() }),
            Msg::RunOne(id) => {
                self.serial = false;
                return self.start(id);
            }
            Msg::RunAll => return self.run_all(TESTS.iter().map(|t| t.1).filter(|id| self.on.contains(id)).collect()),
            Msg::RunPending => return self.run_all(hw::pending(&self.results, &self.on)),
            Msg::Pdf => return self.pdf(),
            Msg::Ask(a) => {
                let View::Ask(id) = self.view else { return Task::none() };
                match a {
                    Act::Run => return self.start(id),
                    Act::Skip => {
                        self.results.insert(hw::name(id), (None, "pominięty przez operatora".into()));
                        return self.advance();
                    }
                    Act::Stop => {
                        self.queue.clear();
                        self.serial = false;
                        self.view = View::Main;
                    }
                }
            }
            Msg::Key(ev) => return self.key(ev),
            Msg::Pad(b) => {
                if let View::Kbd { hit, pad } = &mut self.view {
                    *pad = b;
                    if !b {
                        hit.retain(|c| !self.pad_keys.iter().any(|k| k.code == *c));
                    }
                }
            }
            Msg::Finish(normal) => return self.finish_button(normal),
            Msg::Tp(ev) => {
                if let View::Tp { hit, acts } = &mut self.view {
                    match ev {
                        TpEv::Move(c, r) if c < TP_COLS && r < TP_ROWS => { hit.insert((c, r)); }
                        TpEv::Move(..) => {}
                        TpEv::L => acts[0] = true,
                        TpEv::R => acts[1] = true,
                        TpEv::S => acts[2] = true,
                    }
                }
            }
            Msg::Next => return self.next_color(),
            Msg::Answer(yes) => return self.answer(yes),
            Msg::Tick => {
                if let View::Busy(h) = &self.view {
                    if h.is_finished() {
                        let View::Busy(h) = std::mem::replace(&mut self.view, View::Main) else { unreachable!() };
                        return self.done(h.join().unwrap_or((false, "Błąd wykonania testu".into())));
                    }
                }
                return self.poll(None);
            }
            Msg::PollBtn(abort) => return self.poll(Some(abort)),
            Msg::UsbN(s) => {
                if let View::UsbCount(v) = &mut self.view { *v = s; }
            }
            Msg::UsbStart => {
                if let View::UsbCount(v) = &self.view {
                    if let Ok(n @ 1..=10) = v.trim().parse::<usize>() {
                        let base = hw::removable();
                        let msg = format!("Włóż pendrive do portu 1/{n}");
                        self.view = View::Poll("Test portów USB", msg, Poll::Usb { n, i: 0, inserted: false, res: vec![], base });
                    }
                }
            }
            Msg::CloseInfo => self.view = View::Main,
            Msg::Monitor(s) => self.monitor.0 = s,
            Msg::Scale(f) => self.monitor.1 = f,
        }
        Task::none()
    }

    fn run_all(&mut self, ids: Vec<&'static str>) -> Task<Msg> {
        if ids.is_empty() {
            self.view = View::Info("Brak testów do uruchomienia.".into());
            return Task::none();
        }
        self.queue = ids.into();
        self.serial = true;
        self.advance()
    }

    /// Następny test w trybie seryjnym (okno Start / Pomiń / Przerwij), a na końcu raport.
    fn advance(&mut self) -> Task<Msg> {
        self.view = View::Main;
        if self.serial {
            if let Some(id) = self.queue.pop_front() {
                self.view = View::Ask(id);
                return Task::none();
            }
            self.serial = false;
            return self.pdf();
        }
        Task::none()
    }

    fn done(&mut self, (ok, det): R) -> Task<Msg> {
        self.results.insert(hw::name(self.current), (Some(ok), det));
        self.advance()
    }

    fn start(&mut self, id: &'static str) -> Task<Msg> {
        self.current = id;
        self.view = match id {
            "kbd" => View::Kbd { hit: HashSet::new(), pad: true },
            "tp" => View::Tp { hit: HashSet::new(), acts: [false; 3] },
            "scr" => {
                self.view = View::Screen(0);
                let Some(w) = self.win else { return Task::none() };
                return Task::batch([
                    window::set_mode(w, window::Mode::Fullscreen),
                    window::monitor_size(w).map(Msg::Monitor),
                    window::scale_factor(w).map(Msg::Scale),
                ]);
            }
            "snd" => match hw::play_loop() {
                Ok(h) => View::Confirm(
                    "Odtwarzam próbkę w pętli (lewy / prawy kanał).\n\n\
                     Czy dźwięk jest słyszalny z OBU głośników, bez trzasków?"
                        .into(),
                    Then::Sound(h),
                ),
                Err(e) => return self.done((false, format!("Błąd odtwarzania: {e}"))),
            },
            "mic" => match hw::mic() {
                Ok(m) => View::Confirm(
                    "Mów do mikrofonu, głos jest na żywo podawany na głośniki.\n(Przy sprzężeniu ścisz głośniki.)\n\n\
                     Czy słychać głos wyraźnie, bez szumów i trzasków?"
                        .into(),
                    Then::Mic(m),
                ),
                Err(e) => return self.done((false, format!("Błąd mikrofonu: {e}"))),
            },
            "usb" => View::UsbCount("3".into()),
            "chg" => {
                if hw::battery().is_none() {
                    return self.done((false, "Nie wykryto baterii".into()));
                }
                View::Poll("Test ładowania", "Odłącz zasilacz".into(), Poll::Charge { phase: 0, t: Instant::now() })
            }
            "lan" => View::Poll("Test LAN", "Szukam karty LAN…".into(), Poll::Lan { probe: LanProbe::new(), t: None }),
            _ => {
                let f: fn() -> R = match id {
                    "ram" => hw::test_ram,
                    "cpu" => || hw::test_cpu(20),
                    "wifi" => hw::test_wifi,
                    "bat" => hw::test_battery,
                    _ => || hw::test_disk(512),
                };
                View::Busy(std::thread::spawn(f))
            }
        };
        Task::none()
    }

    fn active_keys(&self, pad: bool) -> impl Iterator<Item = &Key> {
        self.keys.iter().chain(self.pad_keys.iter().filter(move |_| pad))
    }

    fn key(&mut self, ev: KeyEv) -> Task<Msg> {
        let (code, pressed) = match &ev {
            KeyEv::KeyPressed { physical_key: Physical::Code(c), .. } => (*c, true),
            KeyEv::KeyReleased { physical_key: Physical::Code(c), .. } => (*c, false),
            _ => return Task::none(),
        };
        match &self.view {
            // Start dopiero przy puszczeniu klawisza, żeby puszczenie nie trafiło do testu klawiatury
            View::Ask(id) if !pressed && matches!(code, Enter | NumpadEnter | Space) => return self.start(id),
            View::Kbd { pad, .. } => {
                // także puszczenie: PrtSc w Windows przychodzi tylko jako puszczenie
                let known = self.active_keys(*pad).any(|k| k.code == code);
                if let (true, View::Kbd { hit, .. }) = (known, &mut self.view) {
                    hit.insert(code);
                }
            }
            View::Screen(_) if pressed && code == Space => return self.next_color(),
            View::Screen(_) if pressed && code == Escape => return self.end_screen(),
            _ => {}
        }
        Task::none()
    }

    fn next_color(&mut self) -> Task<Msg> {
        let View::Screen(i) = &mut self.view else { return Task::none() };
        *i += 1;
        if *i >= COLORS.len() { self.end_screen() } else { Task::none() }
    }

    fn end_screen(&mut self) -> Task<Msg> {
        self.view = View::Confirm("Czy ekran jest bez martwych pikseli, plam i przebarwień?".into(), Then::Screen);
        self.win.map_or(Task::none(), |w| window::set_mode(w, window::Mode::Windowed))
    }

    fn finish_button(&mut self, normal: bool) -> Task<Msg> {
        let r = match &self.view {
            View::Kbd { hit, pad } => {
                let missing: Vec<&'static str> =
                    self.active_keys(*pad).filter(|k| !hit.contains(&k.code)).map(|k| k.label).collect();
                if normal && !missing.is_empty() {
                    let q = format!("Nie wciśnięto: {}\n\nUznać test za zaliczony?", missing.join(", "));
                    self.view = View::Confirm(q, Then::Kbd(missing));
                    return Task::none();
                }
                (normal, if normal { "Działa".into() } else if missing.is_empty() { "Nie działa".into() } else {
                    format!("Nie działają: {}", missing.join(", "))
                })
            }
            View::Tp { hit, acts } => {
                let cells = TP_COLS * TP_ROWS;
                let mut missing = vec![];
                if hit.len() < cells { missing.push(format!("{} pól", cells - hit.len())); }
                missing.extend((0..3).filter(|&i| !acts[i]).map(|i| TP_ACTS[i].to_string()));
                if normal && !missing.is_empty() {
                    let q = format!("Nie sprawdzono: {}\n\nUznać test za zaliczony?", missing.join(", "));
                    self.view = View::Confirm(q, Then::Tp(missing));
                    return Task::none();
                }
                (normal, tp_text(&missing))
            }
            View::UsbCount(_) => (false, "Test przerwany".into()),
            _ => return Task::none(),
        };
        self.done(r)
    }

    fn answer(&mut self, yes: bool) -> Task<Msg> {
        let View::Confirm(_, then) = std::mem::replace(&mut self.view, View::Main) else { return Task::none() };
        let ocena = if yes { "OK" } else { "błąd" };
        let r = match then {
            Then::Screen => {
                let (size, scale) = self.monitor;
                let res = size.map_or("?".into(), |s| format!("{:.0}x{:.0}", s.width * scale, s.height * scale));
                (yes, format!("Rozdzielczość {res}, {} kolorów, ocena operatora: {ocena}", COLORS.len()))
            }
            Then::Sound(h) => {
                drop(h);
                (yes, format!("Próbka audioLR.mp3 w pętli, ocena operatora: {ocena}"))
            }
            Then::Mic(m) => {
                let db = *m.peak.lock().unwrap();
                let name = m.name.split(" (").next().unwrap_or("").to_string();
                drop(m);
                (yes && db >= hw::MIN_MIC_DB, format!(
                    "Urządzenie: {name}. Szczytowy poziom {db:.0} dBFS (próg {:.0}), ocena operatora: {ocena}",
                    hw::MIN_MIC_DB
                ))
            }
            Then::Kbd(missing) => (yes, if yes { "Działa".into() } else { format!("Nie działają: {}", missing.join(", ")) }),
            Then::Tp(missing) => (yes, tp_text(&missing)),
            Then::Charge(det, pct) => (yes, format!(
                "Wykryto odłączenie i podłączenie zasilacza, {det}, ocena operatora: {}, naładowanie {pct:.0}%",
                if yes { "ładuje" } else { "nie ładuje" }
            )),
        };
        self.done(r)
    }

    /// Okna z odpytywaniem co 0,3 s (USB, ładowanie, LAN). abort: Some(true) = przerwij/błąd, Some(false) = "Port nie działa".
    fn poll(&mut self, abort: Option<bool>) -> Task<Msg> {
        let View::Poll(_, msg, p) = &mut self.view else { return Task::none() };
        let r: R = match p {
            Poll::Usb { n, i, inserted, res, base } => {
                let n = *n;
                if abort == Some(false) && !*inserted {
                    res.push(false);
                    *i += 1;
                } else if abort == Some(true) {
                    res.resize(n, false);
                    *inserted = false;
                } else {
                    let new = hw::removable().difference(base).next().is_some();
                    if *inserted && !new {
                        *inserted = false;
                        *i += 1;
                    } else if !*inserted && new {
                        *inserted = true;
                        res.push(true);
                    }
                }
                if res.len() < n || *inserted {
                    *msg = if *inserted { format!("Port {}/{n}: wyjmij pendrive", *i + 1) } else {
                        format!("Włóż pendrive do portu {}/{n}", *i + 1)
                    };
                    return Task::none();
                }
                let bad: Vec<String> = res.iter().enumerate().filter(|r| !r.1).map(|r| (r.0 + 1).to_string()).collect();
                let tail = if bad.is_empty() { String::new() } else { format!(", nie działa: {}", bad.join(", ")) };
                (bad.is_empty(), format!("Działa {}/{n} portów{tail}", n - bad.len()))
            }
            Poll::Charge { phase, t } => {
                if abort.is_some() {
                    let why = ["Nie wykryto odłączenia zasilacza", "Nie wykryto podłączenia zasilacza", "Przerwano"];
                    (false, why[*phase as usize].into())
                } else {
                    let ac = hw::ac_online();
                    match *phase {
                        0 if !ac => *phase = 1,
                        1 if ac => (*phase, *t) = (2, Instant::now()),
                        _ => {}
                    }
                    *msg = ["Odłącz zasilacz", "Podłącz zasilacz", "Sprawdzam ładowanie…"][*phase as usize].into();
                    // system odświeża stan baterii z opóźnieniem
                    if *phase < 2 || t.elapsed() < Duration::from_secs(5) {
                        return Task::none();
                    }
                    let Some(b) = hw::battery() else { return self.done((false, "Nie wykryto baterii".into())) };
                    let pct = hw::percent(&b);
                    let w = b.energy_rate().get::<starship_battery::units::power::watt>();
                    match hw::charge_state(b.state(), w, pct) {
                        (Some(ok), det) => (ok, format!("Wykryto odłączenie i podłączenie zasilacza, {det}, naładowanie {pct:.0}%")),
                        (None, det) => {
                            let q = "System nie potwierdził ładowania.\n\nCzy dioda ładowania świeci / ikona baterii pokazuje ładowanie?";
                            self.view = View::Confirm(q.into(), Then::Charge(det, pct));
                            return Task::none();
                        }
                    }
                }
            }
            Poll::Lan { probe, t } => {
                let ads = probe.latest.lock().unwrap().clone();
                match (ads, abort) {
                    (Some(a), _) if a.is_empty() => (false, "Nie wykryto karty LAN".into()),
                    (a, Some(_)) => {
                        let names: Vec<String> = a.unwrap_or_default().into_iter().map(|a| a.desc).collect();
                        (false, format!("{}: brak linku", names.join(", ")))
                    }
                    (None, None) => return Task::none(),
                    (Some(a), None) => match hw::lan_link(&a) {
                        None => {
                            *t = None;
                            *msg = "Podłącz kabel sieciowy do portu LAN".into();
                            return Task::none();
                        }
                        // DHCP potrzebuje kilku sekund po podłączeniu
                        Some((ad, ip)) if ip.is_some() || t.get_or_insert_with(Instant::now).elapsed() > Duration::from_secs(10) => {
                            (true, format!("{}: link {} Mb/s, DHCP: {}", ad.desc, ad.mbps, if ip.is_some() { "OK" } else { "brak odpowiedzi" }))
                        }
                        Some((ad, _)) => {
                            *msg = format!("Link {} Mb/s, czekam na DHCP…", ad.mbps);
                            return Task::none();
                        }
                    },
                }
            }
        };
        self.done(r)
    }

    fn pdf(&mut self) -> Task<Msg> {
        let names: Vec<&str> = TESTS.iter().filter(|t| self.on.contains(t.1)).map(|t| t.0).collect();
        self.view = View::Info(match hw::report(&self.info, &self.operator, self.repair.trim(), &self.results, &names) {
            Ok(p) => {
                hw::open(&p.to_string_lossy());
                format!("Zapisano:\n{}", p.display())
            }
            Err(e) => format!("Błąd raportu: {e}"),
        });
        Task::none()
    }

    fn subscription(&self) -> Subscription<Msg> {
        let mut subs = vec![keyboard::listen().map(Msg::Key)];
        if matches!(self.view, View::Busy(_) | View::Poll(..)) {
            subs.push(iced::time::every(Duration::from_millis(300)).map(|_| Msg::Tick));
        }
        Subscription::batch(subs)
    }

    // ------------------------------------------------------------ widoki
    fn view(&self) -> Element<'_, Msg> {
        let big = |s: String| text(s).size(20).align_x(Center);
        let buttons = |b: Vec<(&'static str, Msg)>| {
            row(b.into_iter().map(|(t, m)| button(t).on_press(m).into())).spacing(10)
        };
        let dialog = |title: String, body: String, b: Vec<(&'static str, Msg)>| -> Element<'_, Msg> {
            center(column![text(title).size(16), big(body), buttons(b)].spacing(20).align_x(Center).max_width(700)).into()
        };
        match &self.view {
            View::Main => self.main_view(),
            View::Ask(id) => dialog(
                "Następny test".into(),
                hw::name(id).into(),
                vec![("Start (Enter)", Msg::Ask(Act::Run)), ("Pomiń", Msg::Ask(Act::Skip)), ("Przerwij", Msg::Ask(Act::Stop))],
            ),
            View::Kbd { hit, pad } => {
                let n = self.active_keys(*pad).count();
                center(
                    column![
                        text("Test klawiatury - naciśnij każdy klawisz"),
                        canvas(KbdCanvas { keys: self.active_keys(*pad).collect(), hit }).width(23.0 * U).height(6.25 * U),
                        checkbox(*pad).label("Klawiatura ma blok numeryczny (włącz NumLock)").on_toggle(Msg::Pad),
                        text(format!("Przetestowano {}/{n}", hit.len())),
                        buttons(vec![("Zakończ test", Msg::Finish(true)), ("Klawiatura uszkodzona", Msg::Finish(false))]),
                    ]
                    .spacing(10)
                    .align_x(Center),
                )
                .into()
            }
            View::Tp { hit, acts } => {
                let status = (0..3).map(|i| format!("{} {}", if acts[i] { "✔" } else { "✘" }, TP_ACTS[i])).collect::<Vec<_>>();
                center(
                    column![
                        text("Test touchpada - odłącz mysz USB. Przeciągnij palcem po wszystkich polach, \
                              kliknij lewym i prawym przyciskiem, przewiń dwoma palcami."),
                        canvas(TpCanvas { hit }).width(TP_COLS as f32 * TP_W).height(TP_ROWS as f32 * TP_H),
                        text(format!("Pola {}/{}  |  {}", hit.len(), TP_COLS * TP_ROWS, status.join("  "))),
                        buttons(vec![("Zakończ test", Msg::Finish(true)), ("Touchpad uszkodzony", Msg::Finish(false))]),
                    ]
                    .spacing(10)
                    .align_x(Center),
                )
                .into()
            }
            View::Screen(i) => {
                let label: Element<Msg> = if *i == 0 {
                    container(text("Klik / Spacja = następny kolor, Esc = koniec. Szukaj martwych pikseli i przebarwień.").color(Color::WHITE))
                        .style(|_| container::background(Color::BLACK))
                        .into()
                } else {
                    space().into()
                };
                let c = COLORS[*i];
                mouse_area(container(label).width(Fill).height(Fill).center_x(Fill).style(move |_| container::background(c)))
                    .on_press(Msg::Next)
                    .interaction(mouse::Interaction::Hidden)
                    .into()
            }
            View::Busy(_) => dialog("Test w toku".into(), format!("{}…", hw::name(self.current)), vec![]),
            View::Confirm(q, _) => dialog(hw::name(self.current).into(), q.clone(), vec![("Tak", Msg::Answer(true)), ("Nie", Msg::Answer(false))]),
            View::Poll(title, msg, p) => {
                let b = match p {
                    Poll::Usb { .. } => vec![("Port nie działa", Msg::PollBtn(false)), ("Przerwij", Msg::PollBtn(true))],
                    Poll::Charge { .. } => vec![("Nie wykrywa - błąd", Msg::PollBtn(true))],
                    Poll::Lan { .. } => vec![("Brak połączenia - błąd", Msg::PollBtn(true))],
                };
                dialog(title.to_string(), msg.clone(), b)
            }
            View::UsbCount(v) => center(
                column![
                    big("Ile portów USB ma laptop (z USB-C)?".into()),
                    text_input("3", v).on_input(Msg::UsbN).on_submit(Msg::UsbStart).width(80),
                    buttons(vec![("OK", Msg::UsbStart), ("Anuluj", Msg::Finish(false))]),
                ]
                .spacing(20)
                .align_x(Center),
            )
            .into(),
            View::Info(s) => dialog(String::new(), s.clone(), vec![("OK", Msg::CloseInfo)]),
        }
    }

    fn main_view(&self) -> Element<'_, Msg> {
        let info = text(self.info.iter().map(|(k, v)| format!("{k}: {v}")).collect::<Vec<_>>().join("\n"));
        let form = row![
            text("Operator:"),
            text_input("", &self.operator).on_input(Msg::Operator).width(250),
            text("Nr naprawy:"),
            text_input("", &self.repair).on_input(Msg::Repair).width(180),
        ]
        .spacing(8)
        .align_y(Center);
        let head = row![
            checkbox(self.on.len() == TESTS.len()).on_toggle(Msg::ToggleAll).width(30),
            text("Test").width(120),
            text("Wynik").width(110),
            text("Szczegóły").width(Fill),
        ]
        .spacing(8)
        .padding(4);
        let rows = column(TESTS.iter().map(|&(name, id)| {
            let (wynik, det, bg) = match self.results.get(name) {
                Some((Some(true), d)) => ("OK", d.as_str(), Some(Color::from_rgb8(0xcc, 0xff, 0xcc))),
                Some((Some(false), d)) => ("BŁĄD", d.as_str(), Some(Color::from_rgb8(0xff, 0xcc, 0xcc))),
                Some((None, d)) => (hw::SKIP, d.as_str(), Some(Color::from_rgb8(0xff, 0xff, 0xcc))),
                None => ("-", "", None),
            };
            container(
                row![
                    checkbox(self.on.contains(id)).on_toggle(move |b| Msg::Toggle(id, b)).width(30),
                    text(name).width(120),
                    text(wynik).width(110),
                    text(det).width(Fill).size(15),
                    button(text("Uruchom").size(17)).padding([3, 14]).on_press(Msg::RunOne(id)),
                ]
                .spacing(8)
                .align_y(Center),
            )
            .padding([1, 4])
            .style(move |_| bg.map_or_else(container::Style::default, container::background))
            .into()
        }))
        .spacing(2)
        .padding(iced::Padding::ZERO.right(14)); // miejsce na pasek przewijania
        column![
            info,
            form,
            head,
            scrollable(rows).height(Fill),
            text("Zaznacz testy w kolumnie po lewej (nagłówek = wszystkie/żaden). „Uruchom” przy teście = tylko ten test."),
            row![
                button("Uruchom wybrane").on_press(Msg::RunAll),
                button("Uruchom niezaliczone").on_press(Msg::RunPending),
                space().width(Fill),
                button("Generuj raport PDF").on_press(Msg::Pdf),
            ]
            .spacing(8),
        ]
        .spacing(10)
        .padding(10)
        .into()
    }
}

fn tp_text(missing: &[String]) -> String {
    if missing.is_empty() { "Ruch, klik L/P i przewijanie OK".into() } else { format!("Nie sprawdzono: {}", missing.join(", ")) }
}

// ---------------------------------------------------------------- rysowanie klawiatury i touchpada
struct KbdCanvas<'a> { keys: Vec<&'a Key>, hit: &'a HashSet<Code> }

impl canvas::Program<Msg> for KbdCanvas<'_> {
    type State = ();
    fn draw(&self, _: &(), renderer: &Renderer, _: &Theme, bounds: Rectangle, _: mouse::Cursor) -> Vec<canvas::Geometry> {
        let mut f = canvas::Frame::new(renderer, bounds.size());
        for k in &self.keys {
            let (x, y, w, h) = (k.x * U + 2.0, k.y * U + 2.0, k.w * U - 4.0, k.h * U - 4.0);
            let c = if self.hit.contains(&k.code) { GREEN } else { Color::from_rgb8(0xdd, 0xdd, 0xdd) };
            f.fill_rectangle(Point::new(x, y), Size::new(w, h), c);
            f.fill_text(canvas::Text {
                content: k.label.into(),
                position: Point::new(x + w / 2.0, y + h / 2.0),
                size: 12.into(),
                align_x: iced::widget::text::Alignment::Center,
                align_y: iced::alignment::Vertical::Center,
                ..Default::default()
            });
        }
        vec![f.into_geometry()]
    }
}

struct TpCanvas<'a> { hit: &'a HashSet<(usize, usize)> }

impl canvas::Program<Msg> for TpCanvas<'_> {
    type State = ();
    fn update(&self, _: &mut (), event: &iced::Event, bounds: Rectangle, cursor: mouse::Cursor) -> Option<canvas::Action<Msg>> {
        let p = cursor.position_in(bounds)?;
        let ev = match event {
            iced::Event::Mouse(mouse::Event::CursorMoved { .. }) => TpEv::Move((p.x / TP_W) as usize, (p.y / TP_H) as usize),
            iced::Event::Mouse(mouse::Event::ButtonPressed(mouse::Button::Left)) => TpEv::L,
            iced::Event::Mouse(mouse::Event::ButtonPressed(mouse::Button::Right)) => TpEv::R,
            iced::Event::Mouse(mouse::Event::WheelScrolled { .. }) => TpEv::S,
            _ => return None,
        };
        Some(canvas::Action::publish(Msg::Tp(ev)))
    }

    fn draw(&self, _: &(), renderer: &Renderer, _: &Theme, bounds: Rectangle, _: mouse::Cursor) -> Vec<canvas::Geometry> {
        let mut f = canvas::Frame::new(renderer, bounds.size());
        for c in 0..TP_COLS {
            for r in 0..TP_ROWS {
                let col = if self.hit.contains(&(c, r)) { GREEN } else { Color::from_rgb8(0xdd, 0xdd, 0xdd) };
                f.fill_rectangle(Point::new(c as f32 * TP_W + 2.0, r as f32 * TP_H + 2.0), Size::new(TP_W - 4.0, TP_H - 4.0), col);
            }
        }
        vec![f.into_geometry()]
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn keyboard_layout() {
        let all: Vec<_> = super::main_keys().into_iter().chain(super::numpad_keys()).map(|k| k.code).collect();
        let uniq: std::collections::HashSet<_> = all.iter().collect();
        assert_eq!((all.len(), uniq.len()), (103, 103));
    }
}
