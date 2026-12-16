fn main() {
    // ikona pliku .exe (na Linuksie plik wykonywalny nie ma ikony, okno dostaje ją z main.rs)
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        winresource::WindowsResource::new().set_icon("assets/icon.ico").compile().expect("ikona exe");
    }
}
