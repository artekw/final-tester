//! Testy sprzętu bez GUI, logika wyników i raport PDF (Windows i Linux).
use regex::Regex;
use serde_json::Value;
use sha2::{Digest, Sha256};
use starship_battery::State;
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::path::PathBuf;
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

pub type R = (bool, String);
/// Wynik testu: Some(true) OK, Some(false) BŁĄD, None pominięty.
pub type Res = BTreeMap<&'static str, (Option<bool>, String)>;
pub const WIN: bool = cfg!(windows);

pub const TESTS: [(&str, &str); 13] = [
    ("Klawiatura", "kbd"), ("Touchpad", "tp"), ("Ekran", "scr"), ("Dźwięk", "snd"), ("Mikrofon", "mic"),
    ("Porty USB", "usb"), ("Bateria", "bat"), ("Ładowanie", "chg"), ("Dysk", "disk"), ("RAM", "ram"),
    ("CPU", "cpu"), ("Wi-Fi", "wifi"), ("LAN", "lan"),
];
pub fn name(id: &str) -> &'static str {
    TESTS.iter().find(|t| t.1 == id).map_or("?", |t| t.0)
}

/// Raporty obok programu, nie w folderze roboczym.
pub fn out_dir() -> PathBuf {
    let exe = std::env::current_exe().unwrap_or_default();
    exe.parent().map(PathBuf::from).unwrap_or_default().join("FinalTester Raporty")
}

// ponytail: bez limitu czasu (w Pythonie 30 s), dodać gdy jakieś polecenie zacznie wisieć
pub fn run(cmd: &str, args: &[&str]) -> String {
    let mut c = Command::new(cmd);
    c.args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // bez okna konsoli
    }
    c.output().map(|o| decode(&o.stdout).trim().to_string()).unwrap_or_default()
}

pub fn ps(cmd: &str) -> String {
    run("powershell", &["-NoProfile", "-Command", cmd])
}

#[cfg(windows)]
fn decode(b: &[u8]) -> String {
    // netsh i powershell piszą w stronie kodowej OEM (CP852 dla polskiego Windows)
    use windows_sys::Win32::Globalization::{CP_OEMCP, MultiByteToWideChar};
    if b.is_empty() {
        return String::new();
    }
    unsafe {
        let n = MultiByteToWideChar(CP_OEMCP, 0, b.as_ptr(), b.len() as i32, std::ptr::null_mut(), 0);
        let mut w = vec![0u16; n.max(0) as usize];
        MultiByteToWideChar(CP_OEMCP, 0, b.as_ptr(), b.len() as i32, w.as_mut_ptr(), n);
        String::from_utf16_lossy(&w)
    }
}
#[cfg(not(windows))]
fn decode(b: &[u8]) -> String {
    String::from_utf8_lossy(b).into()
}

/// Otwiera plik lub adres w domyślnym programie.
pub fn open(target: &str) {
    if WIN {
        run("cmd", &["/C", "start", "", target]);
    } else {
        let _ = Command::new("xdg-open").arg(target).spawn();
    }
}

fn read(path: &str) -> String {
    std::fs::read_to_string(path).unwrap_or_default().trim().to_string()
}

pub fn sysinfo() -> Vec<(String, String)> {
    let keys = ["Producent", "Model", "Nr seryjny", "Procesor", "System"];
    let vals: Vec<String> = if WIN {
        let v: Value = serde_json::from_str(&ps(
            "[pscustomobject]@{Producent=(gcim Win32_ComputerSystem).Manufacturer;\
             Model=(gcim Win32_ComputerSystem).Model;'Nr seryjny'=(gcim Win32_BIOS).SerialNumber;\
             Procesor=(gcim Win32_Processor).Name -join ', ';System=(gcim Win32_OperatingSystem).Caption}\
             | ConvertTo-Json",
        ))
        .unwrap_or_default();
        keys.iter().map(|k| s(&v, k)).collect()
    } else {
        let mut sys = sysinfo::System::new().expect("sysinfo");
        sys.refresh_cpu_all();
        let cpu = sys.cpus().first().map(|c| c.brand().to_string()).unwrap_or_default();
        let serial = read("/sys/class/dmi/id/product_serial"); // czytelny tylko dla roota
        vec![
            read("/sys/class/dmi/id/sys_vendor"),
            read("/sys/class/dmi/id/product_name"),
            if serial.is_empty() { "?".into() } else { serial },
            cpu,
            sysinfo::System::long_os_version().unwrap_or_default(),
        ]
    };
    keys.iter().map(|k| k.to_string()).zip(vals).collect()
}

/// Pole JSON jako tekst (bez cudzysłowów), "?" gdy brak.
fn s(v: &Value, k: &str) -> String {
    match v.get(k) {
        Some(Value::String(x)) => x.clone(),
        Some(Value::Null) | None => "?".into(),
        Some(x) => x.to_string(),
    }
}

// ---------------------------------------------------------------- RAM
pub fn test_ram() -> R {
    let mut sys = sysinfo::System::new().expect("sysinfo");
    sys.refresh_memory();
    // ponytail: 1 GB w przestrzeni procesu; pełny test = mdsched.exe / memtest86+
    let size = (1usize << 30).min(sys.available_memory() as usize / 2);
    let mut buf = vec![0u8; size];
    let mut bad = vec![];
    for p in [0x55u8, 0xAA, 0x00, 0xFF] {
        buf.fill(p);
        std::hint::black_box(&mut buf);
        if buf.iter().any(|&b| b != p) {
            bad.push(format!("{p:#04x}"));
        }
    }
    drop(buf);
    let mods = if WIN {
        ps("gcim Win32_PhysicalMemory | % {'{0} GB {1} MHz {2}' -f ($_.Capacity/1GB),$_.Speed,$_.Manufacturer}")
            .replace("\r\n", "; ")
            .replace('\n', "; ")
    } else {
        String::new() // dmidecode wymaga roota
    };
    let det = format!(
        "Pamięć: {:.1} GB. Moduły: {}. Sprawdzono {} MB wzorcami 55/AA/00/FF",
        sys.total_memory() as f64 / (1u64 << 30) as f64,
        if mods.is_empty() { "?" } else { &mods },
        size >> 20
    );
    let tail = if bad.is_empty() { " - OK".into() } else { format!(" - BŁĘDY wzorców {bad:?}") };
    (bad.is_empty(), det + &tail)
}

// ---------------------------------------------------------------- CPU
const CHAIN: usize = 20000;

pub fn chain() -> [u8; 32] {
    let mut h: [u8; 32] = Sha256::digest(b"final-tester").into();
    for _ in 1..CHAIN {
        h = Sha256::digest(h).into();
    }
    h
}

pub fn test_cpu(sec: u64) -> R {
    let n = std::thread::available_parallelism().map_or(1, |n| n.get());
    let expect = chain();
    let end = Instant::now() + Duration::from_secs(sec);
    let workers: Vec<_> = (0..n)
        .map(|_| {
            std::thread::spawn(move || {
                let (mut rounds, mut errors) = (0u64, 0u64);
                while Instant::now() < end {
                    rounds += 1;
                    errors += (chain() != expect) as u64;
                }
                (rounds, errors)
            })
        })
        .collect();
    let mut sys = sysinfo::System::new().expect("sysinfo");
    sys.refresh_cpu_all();
    std::thread::sleep(Duration::from_secs(sec / 2));
    sys.refresh_cpu_all();
    let load = sys.global_cpu_usage();
    let (rounds, errors) = workers
        .into_iter()
        .map(|w| w.join().unwrap_or((0, 1)))
        .fold((0, 0), |a, b| (a.0 + b.0, a.1 + b.1));
    let cores = sysinfo::System::physical_core_count().map_or("?".into(), |c| c.to_string());
    let mhz = sys.cpus().first().map_or(0, |c| c.frequency());
    let det = format!(
        "{cores} rdzeni / {n} wątków, {mhz} MHz. Obciążenie {sec}s: {load:.0}%, wynik {rounds} pkt, błędów obliczeń: {errors}"
    );
    (errors == 0, det)
}

// ---------------------------------------------------------------- Wi-Fi
/// Liczba sieci z 'netsh wlan show networks'; None gdy Windows blokuje dostęp (lokalizacja).
pub fn wifi_nets(out: &str) -> Option<usize> {
    let n = Regex::new(r"(?m)^SSID \d+").unwrap().find_iter(out).count();
    let blocked = Regex::new(r"(?i)privacy-location|location permission|lokalizacj").unwrap();
    if n == 0 && blocked.is_match(out) { None } else { Some(n) }
}

fn internet() -> bool {
    std::net::TcpStream::connect_timeout(&"8.8.8.8:53".parse().unwrap(), Duration::from_secs(3)).is_ok()
}

pub fn test_wifi() -> R {
    let (nets, ssid, sig) = if WIN {
        if matches!(ps("(Get-NetAdapter -Physical | ? NdisPhysicalMedium -eq 9 | measure).Count").as_str(), "" | "0") {
            return (false, "Nie wykryto karty Wi-Fi".into());
        }
        let mut nets = wifi_nets(&run("netsh", &["wlan", "show", "networks"]));
        if nets.is_none() {
            // Win11 24H2+: netsh/WLAN API wymaga zgody na lokalizację; operator ma minutę na włączenie
            open("ms-settings:privacy-location");
            for _ in 0..60 {
                std::thread::sleep(Duration::from_secs(1));
                nets = wifi_nets(&run("netsh", &["wlan", "show", "networks"]));
                if nets.is_some() {
                    break;
                }
            }
        }
        let Some(nets) = nets else {
            return (false, "Windows blokuje skanowanie Wi-Fi: włącz Ustawienia > Prywatność > Lokalizacja \
                (także 'Zezwalaj aplikacjom klasycznym na dostęp do lokalizacji') i powtórz test".into());
        };
        let iface = run("netsh", &["wlan", "show", "interfaces"]);
        let ssid = Regex::new(r"(?m)^\s*SSID\s*:\s*(.+)$").unwrap().captures(&iface).map(|c| c[1].trim().to_string());
        let sig = Regex::new(r"(\d+)%").unwrap().captures(&iface).map(|c| c[1].to_string());
        (nets, ssid, sig)
    } else {
        let has = std::fs::read_dir("/sys/class/net")
            .map(|d| d.flatten().any(|e| e.path().join("wireless").exists()))
            .unwrap_or(false);
        if !has {
            return (false, "Nie wykryto karty Wi-Fi".into());
        }
        let list = run("nmcli", &["-t", "-f", "SSID", "dev", "wifi", "list", "--rescan", "yes"]);
        let nets = list.lines().filter(|l| !l.is_empty()).count();
        let act = run("nmcli", &["-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"]);
        let cur = act.lines().find_map(|l| l.strip_prefix("yes:")).and_then(|l| l.rsplit_once(':'));
        (nets, cur.map(|c| c.0.replace("\\:", ":")), cur.map(|c| c.1.to_string()))
    };
    let det = format!(
        "Widoczne sieci: {nets}. Połączono: {}{}. Internet: {}",
        ssid.as_deref().unwrap_or("nie"),
        sig.map(|s| format!(", sygnał {s}%")).unwrap_or_default(),
        if internet() { "tak" } else { "nie" }
    );
    (nets > 0 || ssid.is_some(), det)
}

// ---------------------------------------------------------------- Bateria i ładowanie
pub const MIN_HEALTH: f32 = 60.0; // % pojemności fabrycznej, poniżej = BŁĄD

pub fn battery() -> Option<starship_battery::Battery> {
    starship_battery::Manager::new().ok()?.batteries().ok()?.flatten().next()
}

pub fn percent(b: &starship_battery::Battery) -> f32 {
    b.state_of_charge().get::<starship_battery::units::ratio::percent>()
}

#[cfg(windows)]
pub fn ac_online() -> bool {
    use windows_sys::Win32::System::Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS};
    let mut s: SYSTEM_POWER_STATUS = unsafe { std::mem::zeroed() };
    unsafe { GetSystemPowerStatus(&mut s) != 0 && s.ACLineStatus == 1 }
}
#[cfg(not(windows))]
pub fn ac_online() -> bool {
    std::fs::read_dir("/sys/class/power_supply").map_or(false, |d| {
        d.flatten().any(|e| {
            let p = e.path();
            let kind = read(&p.join("type").to_string_lossy());
            (kind == "Mains" || kind == "USB") && read(&p.join("online").to_string_lossy()) == "1"
        })
    })
}

pub fn test_battery() -> R {
    use starship_battery::units::energy::watt_hour;
    let Some(b) = battery() else { return (false, "Nie wykryto baterii".into()) };
    let det = format!(
        "Naładowanie {:.0}%, zasilacz: {}",
        percent(&b),
        if ac_online() { "podłączony" } else { "odłączony" }
    );
    let (design, full) = (b.energy_full_design().get::<watt_hour>(), b.energy_full().get::<watt_hour>());
    if design <= 0.0 {
        return (true, det + ". Brak danych o zużyciu");
    }
    let health = 100.0 * full / design;
    let cycles = b.cycle_count().map(|c| format!(", cykle: {c}")).unwrap_or_default();
    (
        health >= MIN_HEALTH,
        format!(
            "{det}. Pojemność {:.0}/{:.0} mWh = {health:.0}% fabrycznej{cycles}",
            full * 1000.0,
            design * 1000.0
        ),
    )
}

/// (Some(true)|None, opis); None = nie wiadomo, czy ładuje.
pub fn charge_state(state: State, watts: f32, percent: f32) -> (Option<bool>, String) {
    match state {
        State::Charging => {
            (Some(true), if watts > 0.0 { format!("ładuje {watts:.1} W") } else { "ładuje".into() })
        }
        _ if state == State::Full || percent >= 97.0 => {
            (Some(true), "bateria pełna, ładowania nie da się potwierdzić".into())
        }
        _ => (None, format!("brak potwierdzenia ładowania (stan {state:?})")),
    }
}

// ---------------------------------------------------------------- Dźwięk i mikrofon
static AUDIO: &[u8] = include_bytes!("../../audioLR.mp3");

/// Próbka L/P w pętli; gra, dopóki zwrócony uchwyt żyje.
pub fn play_loop() -> Result<rodio::MixerDeviceSink, String> {
    let out = rodio::DeviceSinkBuilder::open_default_sink().map_err(|e| e.to_string())?;
    let src = rodio::Decoder::new_looped(std::io::Cursor::new(AUDIO)).map_err(|e| e.to_string())?;
    out.mixer().add(src);
    Ok(out)
}

pub const MIN_MIC_DB: f32 = -40.0; // dBFS (RMS), poniżej = mikrofon martwy/wyciszony

pub fn level_db(x: &[f32]) -> f32 {
    let rms = (x.iter().map(|v| v * v).sum::<f32>() / x.len().max(1) as f32).sqrt();
    20.0 * rms.max(1e-9).log10()
}

/// Mikrofon podawany na żywo na głośniki; mierzy szczytowy poziom.
pub struct Mic {
    _input: cpal::Stream,
    _output: rodio::MixerDeviceSink,
    pub peak: Arc<Mutex<f32>>,
    pub name: String,
}

struct Live {
    q: Arc<Mutex<VecDeque<f32>>>,
    rate: rodio::SampleRate,
}
impl Iterator for Live {
    type Item = f32;
    fn next(&mut self) -> Option<f32> {
        Some(self.q.lock().unwrap().pop_front().unwrap_or(0.0))
    }
}
impl rodio::Source for Live {
    fn current_span_len(&self) -> Option<usize> {
        None
    }
    fn channels(&self) -> rodio::ChannelCount {
        rodio::ChannelCount::new(1).unwrap()
    }
    fn sample_rate(&self) -> rodio::SampleRate {
        self.rate
    }
    fn total_duration(&self) -> Option<Duration> {
        None
    }
}

pub fn mic() -> Result<Mic, String> {
    use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
    let dev = cpal::default_host().default_input_device().ok_or("Brak mikrofonu")?;
    let name = dev.description().map(|d| d.name().to_string()).unwrap_or_default();
    let cfg = dev.default_input_config().map_err(|e| e.to_string())?;
    let (ch, rate) = (cfg.channels() as usize, cfg.sample_rate());
    let q = Arc::new(Mutex::new(VecDeque::new()));
    let peak = Arc::new(Mutex::new(-200.0f32));
    let (q2, p2) = (q.clone(), peak.clone());
    let max_q = rate as usize / 5; // najwyżej 0,2 s opóźnienia
    let feed = move |x: Vec<f32>| {
        let db = level_db(&x);
        let mut p = p2.lock().unwrap();
        *p = p.max(db);
        let mut q = q2.lock().unwrap();
        q.extend(x.chunks(ch).map(|f| f[0]));
        let extra = q.len().saturating_sub(max_q);
        q.drain(..extra);
    };
    let err = |e| eprintln!("mikrofon: {e}");
    let sc = cfg.config();
    let stream = match cfg.sample_format() {
        cpal::SampleFormat::F32 => dev.build_input_stream(sc, move |d: &[f32], _: &_| feed(d.to_vec()), err, None),
        cpal::SampleFormat::I16 => dev.build_input_stream(
            sc,
            move |d: &[i16], _: &_| feed(d.iter().map(|&v| v as f32 / 32768.0).collect()),
            err,
            None,
        ),
        f => return Err(format!("Nieobsługiwany format mikrofonu {f:?}")),
    }
    .map_err(|e| e.to_string())?;
    stream.play().map_err(|e| e.to_string())?;
    let out = rodio::DeviceSinkBuilder::open_default_sink().map_err(|e| e.to_string())?;
    out.mixer().add(Live { q, rate: rodio::SampleRate::new(rate).unwrap() });
    Ok(Mic { _input: stream, _output: out, peak, name })
}

// ---------------------------------------------------------------- Dysk
pub const MAX_DISK_WEAR: i64 = 80; // % zużycia SSD, od tej wartości = BŁĄD
const DISK_PS: &str = "ConvertTo-Json -InputObject @(Get-PhysicalDisk | % { $r = $_ | Get-StorageReliabilityCounter \
    -EA SilentlyContinue; [pscustomobject]@{Nazwa=$_.FriendlyName; Typ=[string]$_.MediaType; \
    GB=[math]::Round($_.Size/1GB); Stan=[string]$_.HealthStatus; Wear=$r.Wear; Godziny=$r.PowerOnHours; \
    Bledy=$r.ReadErrorsUncorrected} })";

pub fn judge_disks(disks: &[Value]) -> R {
    let mut ok = true;
    let mut parts = vec![];
    for d in disks {
        let num = |k| d.get(k).and_then(Value::as_i64);
        let bad = s(d, "Stan") != "Healthy" || num("Wear").unwrap_or(0) >= MAX_DISK_WEAR || num("Bledy").unwrap_or(0) > 0;
        ok &= !bad;
        let mut extra = String::new();
        if let Some(v) = num("Wear") { extra += &format!(", zużycie {v}%"); }
        if let Some(v) = num("Godziny") { extra += &format!(", {v} godz. pracy"); }
        if let Some(v) = num("Bledy") { extra += &format!(", błędy odczytu: {v}"); }
        parts.push(format!("{} ({}, {} GB): stan {}{extra}", s(d, "Nazwa"), s(d, "Typ"), s(d, "GB"), s(d, "Stan")));
    }
    (ok && !disks.is_empty(), if parts.is_empty() { "Nie wykryto dysków".into() } else { parts.join("; ") })
}

/// Linux: lsblk + smartctl (smartctl wymaga roota; bez niego stan nieznany = BŁĄD).
fn linux_disks() -> Vec<Value> {
    let v: Value = serde_json::from_str(&run("lsblk", &["-J", "-d", "-b", "-o", "NAME,MODEL,SIZE,ROTA,TYPE"]))
        .unwrap_or_default();
    let list = v["blockdevices"].as_array().cloned().unwrap_or_default();
    list.iter()
        .filter(|d| d["type"] == "disk" && d["size"].as_u64().unwrap_or(0) > 0)
        .filter(|d| !d["name"].as_str().unwrap_or("").starts_with("zram"))
        .map(|d| {
            let dev = format!("/dev/{}", d["name"].as_str().unwrap_or(""));
            let sm: Value = serde_json::from_str(&run("smartctl", &["-j", "-H", "-A", &dev])).unwrap_or_default();
            let stan = match sm["smart_status"]["passed"].as_bool() {
                Some(true) => "Healthy",
                Some(false) => "Unhealthy",
                None => "nieznany (smartctl wymaga roota)",
            };
            serde_json::json!({
                "Nazwa": d["model"].as_str().unwrap_or(&dev).trim(),
                "Typ": if d["rota"].as_bool().unwrap_or(false) { "HDD" } else { "SSD" },
                "GB": (d["size"].as_f64().unwrap_or(0.0) / 1e9 / 1.073741824).round() as i64,
                "Stan": stan,
                "Wear": sm["nvme_smart_health_information_log"]["percentage_used"],
                "Godziny": sm["power_on_time"]["hours"],
            })
        })
        .collect()
}

pub fn test_disk(mb: usize) -> R {
    let disks: Vec<Value> = if WIN {
        serde_json::from_str(&ps(DISK_PS)).unwrap_or_default()
    } else {
        linux_disks()
    };
    let (ok, det) = judge_disks(&disks);
    // dane pseudolosowe, żeby kompresja dysku/kontrolera nie zawyżała wyniku
    let mut x = 0x9E37_79B9_7F4A_7C15u64;
    let chunk: Vec<u8> = (0..8 << 20)
        .map(|_| {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x as u8
        })
        .collect();
    let path = std::env::temp_dir().join("speedtest.tmp"); // dysk systemowy, nie pendrive z programem
    let t = Instant::now();
    let w = (|| -> std::io::Result<()> {
        use std::io::Write;
        let mut f = std::fs::File::create(&path)?;
        for _ in 0..mb / 8 {
            f.write_all(&chunk)?;
        }
        f.sync_all()
    })();
    let secs = t.elapsed().as_secs_f64();
    let _ = std::fs::remove_file(&path); // bez śladów, także po nieudanym zapisie
    // ponytail: odczyt pomijamy - system poda plik z pamięci podręcznej, wynik byłby fikcyjny
    match w {
        Ok(()) => (ok, format!("{det}. Zapis {mb} MB na dysk systemowy: {:.0} MB/s", mb as f64 / secs)),
        Err(e) => (false, format!("{det}. Zapis próbny nieudany: {e}")),
    }
}

// ---------------------------------------------------------------- USB
pub fn removable() -> BTreeSet<String> {
    let Ok(disks) = sysinfo::Disks::new_with_refreshed_list() else { return BTreeSet::new() };
    disks
        .iter()
        .filter(|d| d.is_removable())
        .map(|d| d.mount_point().to_string_lossy().into_owned())
        .collect()
}

// ---------------------------------------------------------------- LAN
#[derive(Clone, Debug, Default)]
pub struct Adapter {
    pub desc: String,
    pub up: bool,
    pub mbps: i64,
    pub ipv4: Vec<String>,
}

const LAN_PS: &str = "ConvertTo-Json -InputObject @(Get-NetAdapter -Physical | ? NdisPhysicalMedium -eq 14 | \
    % { [pscustomobject]@{Name=$_.Name; Opis=$_.InterfaceDescription; Up=($_.Status -eq 'Up'); \
    Mbps=[int64]($_.ReceiveLinkSpeed/1e6); IP=@(Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 \
    -EA SilentlyContinue | % IPAddress)} })";

/// Przewodowe karty sieciowe ze stanem linku i adresami IPv4.
pub fn lan_adapters() -> Vec<Adapter> {
    if WIN {
        let v: Vec<Value> = serde_json::from_str(&ps(LAN_PS)).unwrap_or_default();
        return v
            .iter()
            .map(|a| Adapter {
                desc: s(a, "Opis"),
                up: a["Up"].as_bool().unwrap_or(false),
                mbps: a["Mbps"].as_i64().unwrap_or(0),
                ipv4: a["IP"].as_array().into_iter().flatten().filter_map(|i| i.as_str().map(String::from)).collect(),
            })
            .collect();
    }
    let Ok(dir) = std::fs::read_dir("/sys/class/net") else { return vec![] };
    dir.flatten()
        .map(|e| e.path())
        .filter(|p| p.join("device").exists() && !p.join("wireless").exists()) // fizyczna, nie Wi-Fi
        .map(|p| {
            let name = p.file_name().unwrap().to_string_lossy().into_owned();
            let f = |k: &str| read(&p.join(k).to_string_lossy());
            let ip = run("ip", &["-4", "-o", "addr", "show", "dev", &name]);
            Adapter {
                desc: name,
                up: f("operstate") == "up",
                mbps: f("speed").parse().unwrap_or(0),
                ipv4: Regex::new(r"inet (\S+)/").unwrap().captures_iter(&ip).map(|c| c[1].to_string()).collect(),
            }
        })
        .collect()
}

/// (karta, IPv4 z DHCP) pierwszej karty z linkiem; None = brak linku.
pub fn lan_link(adapters: &[Adapter]) -> Option<(&Adapter, Option<&str>)> {
    let a = adapters.iter().find(|a| a.up)?;
    Some((a, a.ipv4.iter().map(String::as_str).find(|ip| !ip.starts_with("169.254."))))
}

// ---------------------------------------------------------------- Wynik i raport
pub const SKIP: &str = "POMINIĘTY";

/// Pozytywny, gdy każdy wybrany test wykonano lub pominięto, żaden nie ma błędu i co najmniej jeden przeszedł.
pub fn verdict(results: &Res, names: &[&str]) -> bool {
    let oks: Vec<Option<bool>> = names.iter().filter_map(|n| results.get(n).map(|r| r.0)).collect();
    oks.len() == names.len() && !oks.contains(&Some(false)) && oks.contains(&Some(true))
}

/// Wybrane testy do powtórzenia: z błędem, pominięte i niewykonane.
pub fn pending(results: &Res, chosen: &BTreeSet<&str>) -> Vec<&'static str> {
    TESTS
        .iter()
        .filter(|(n, id)| chosen.contains(id) && results.get(n).map(|r| r.0) != Some(Some(true)))
        .map(|t| t.1)
        .collect()
}

fn font(bold: bool) -> Result<genpdf::fonts::FontData, String> {
    let paths = if bold {
        [r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    } else {
        [r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    };
    let data = paths.iter().find_map(|p| std::fs::read(p).ok()).ok_or("Brak czcionki TTF z polskimi znakami")?;
    genpdf::fonts::FontData::new(data, None).map_err(|e| e.to_string())
}

pub fn report(info: &[(String, String)], operator: &str, repair: &str, results: &Res, names: &[&str]) -> Result<PathBuf, String> {
    use genpdf::{Element, elements::*, style::*};
    let (reg, bold) = (font(false)?, font(true)?);
    let fam = genpdf::fonts::FontFamily { regular: reg.clone(), bold: bold.clone(), italic: reg, bold_italic: bold };
    let mut doc = genpdf::Document::new(fam);
    doc.set_title("Raport z testów końcowych laptopa");
    doc.set_font_size(10);
    let mut deco = genpdf::SimplePageDecorator::new();
    deco.set_margins(10);
    doc.set_page_decorator(deco);
    doc.push(Paragraph::new("Raport z testów końcowych laptopa").styled(Style::new().bold().with_font_size(18)));
    doc.push(Break::new(1));
    let now = chrono::Local::now();
    let cell = |t: &str| Paragraph::new(t).padded(1);
    let mut rows: Vec<(String, String)> = vec![
        ("Data".into(), now.format("%Y-%m-%d %H:%M").to_string()),
        ("Nr naprawy".into(), if repair.is_empty() { "-".into() } else { repair.into() }),
        ("Operator".into(), if operator.is_empty() { "-".into() } else { operator.into() }),
    ];
    rows.extend(info.iter().cloned());
    let mut t = TableLayout::new(vec![40, 150]);
    t.set_cell_decorator(FrameCellDecorator::new(true, true, false));
    for (k, v) in &rows {
        t.row().element(cell(k)).element(cell(v)).push().map_err(|e| e.to_string())?;
    }
    doc.push(t);
    let passed = verdict(results, names);
    let skipped: Vec<&str> = names.iter().copied().filter(|n| matches!(results.get(n), Some((None, _)))).collect();
    let head = format!(
        "WYNIK: {}{}",
        if passed { "POZYTYWNY" } else { "NEGATYWNY" },
        if skipped.is_empty() { String::new() } else { format!(" (pominięto: {})", skipped.join(", ")) }
    );
    doc.push(Break::new(1));
    let color = if passed { Color::Rgb(0, 140, 0) } else { Color::Rgb(200, 0, 0) };
    doc.push(Paragraph::new(head).styled(Style::new().bold().with_font_size(14).with_color(color)));
    doc.push(Break::new(0.5));
    let mut t = TableLayout::new(vec![30, 22, 138]);
    t.set_cell_decorator(FrameCellDecorator::new(true, true, false));
    let b = Style::new().bold();
    t.row()
        .element(cell("Test").styled(b))
        .element(cell("Wynik").styled(b))
        .element(cell("Szczegóły").styled(b))
        .push()
        .map_err(|e| e.to_string())?;
    for n in names {
        let (wynik, det) = match results.get(n) {
            Some((ok, det)) => (match ok { Some(true) => "OK", Some(false) => "BŁĄD", None => SKIP }, det.as_str()),
            None => ("-", "nie wykonano"),
        };
        t.row().element(cell(n)).element(cell(wynik)).element(cell(det)).push().map_err(|e| e.to_string())?;
    }
    doc.push(t);
    let id = if repair.is_empty() {
        info.iter().find(|(k, _)| k == "Nr seryjny").map_or("", |(_, v)| v.as_str())
    } else {
        repair
    };
    let id: String = id.chars().filter(|c| c.is_alphanumeric() || *c == '_').collect();
    let path = out_dir().join(format!(
        "raport_{}_{}.pdf",
        if id.is_empty() { "laptop" } else { &id },
        now.format("%Y%m%d_%H%M%S")
    ));
    doc.render_to_file(&path).map_err(|e| e.to_string())?;
    Ok(path)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn logic() {
        assert!(judge_disks(&[json!({"Stan": "Healthy", "Wear": 3, "Bledy": 0})]).0);
        assert!(!judge_disks(&[json!({"Stan": "Healthy", "Wear": MAX_DISK_WEAR})]).0);
        assert!(!judge_disks(&[json!({"Stan": "Warning"})]).0 && !judge_disks(&[]).0);
        assert_eq!(charge_state(State::Charging, 0.0, 50.0), (Some(true), "ładuje".into()));
        assert_eq!(charge_state(State::Charging, 25.0, 50.0), (Some(true), "ładuje 25.0 W".into()));
        assert_eq!(charge_state(State::Discharging, 9.0, 99.0).0, Some(true));
        assert_eq!(charge_state(State::Discharging, 9.0, 50.0).0, None);
        assert_eq!(charge_state(State::Full, 0.0, 90.0).0, Some(true));

        let names: Vec<&str> = TESTS.iter().map(|t| t.0).collect();
        let ids: BTreeSet<&str> = TESTS.iter().map(|t| t.1).collect();
        let allok: Res = TESTS.iter().map(|t| (t.0, (Some(true), String::new()))).collect();
        assert!(verdict(&allok, &names) && pending(&allok, &ids).is_empty());
        let mut skip = allok.clone();
        skip.insert("Ekran", (None, "pominięty".into()));
        assert!(verdict(&skip, &names) && pending(&skip, &ids) == ["scr"]);
        let mut bad = skip.clone();
        bad.insert("RAM", (Some(false), String::new()));
        assert!(!verdict(&bad, &names) && pending(&bad, &ids) == ["scr", "ram"]);
        assert!(verdict(&bad, &["Ekran", "CPU"]) && pending(&bad, &["ram", "cpu"].into()) == ["ram"]);
        let one: Res = [("Ekran", (Some(true), String::new()))].into();
        assert!(!verdict(&one, &names));
        let skipped: Res = TESTS.iter().map(|t| (t.0, (None, String::new()))).collect();
        assert!(!verdict(&skipped, &names));
        assert_eq!(pending(&Res::new(), &ids).len(), names.len());

        let a = |up, ip: &[&str]| Adapter { up, mbps: 1000, ipv4: ip.iter().map(|s| s.to_string()).collect(), ..Default::default() };
        assert_eq!(lan_link(&[a(true, &["169.254.1.2"])]).unwrap().1, None);
        assert_eq!(lan_link(&[a(true, &["169.254.1.2", "192.168.1.5"])]).unwrap().1, Some("192.168.1.5"));
        assert!(lan_link(&[a(false, &[])]).is_none());

        assert_eq!(wifi_nets("SSID 1 : Dom\n    Network type : Infrastructure\nSSID 2 : Biuro\n"), Some(2));
        assert_eq!(
            wifi_nets("Network shell commands need location permission to access WLAN information. ms-settings:privacy-location"),
            None
        );
        assert!((level_db(&[0.1; 100]) + 20.0).abs() < 0.01 && level_db(&[]) < -170.0);
        assert!(rodio::Decoder::new_looped(std::io::Cursor::new(AUDIO)).is_ok());
    }

    #[test]
    fn pdf() {
        std::fs::create_dir_all(out_dir()).unwrap();
        let info = vec![("Nr seryjny".to_string(), "ABC-123".to_string())];
        let res: Res = [("RAM", (Some(true), "Zażółć gęślą jaźń ".repeat(20)))].into();
        let p = report(&info, "Jan", "", &res, &["RAM", "CPU"]).unwrap();
        assert!(p.file_name().unwrap().to_string_lossy().starts_with("raport_ABC123_"));
        std::fs::remove_file(p).unwrap();
    }
}
