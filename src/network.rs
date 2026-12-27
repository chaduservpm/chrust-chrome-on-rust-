use pyo3::prelude::*;
use url::Url;

#[pyfunction]
pub fn endpoint(raw: &str) -> Option<(String, String, u16)> {
    let raw = raw.trim();
    let (scheme, authority) = raw.split_once("://")?;
    if !matches!(scheme, "http" | "socks5")
        || authority.contains(['@', '/', '?', '#', '\\'])
        || raw.contains(char::is_whitespace)
    {
        return None;
    }
    let u = Url::parse(raw).ok()?;
    let port = u.port_or_known_default()?;
    let host = u.host_str()?.trim_matches(['[', ']']);
    (port > 0 && !host.is_empty()).then(|| (scheme.into(), host.into(), port))
}

#[pyfunction]
pub fn diagnosis(domain: &str, code: i32) -> (&'static str, bool) {
    match code {
        451 => (
            "Сервер сообщил о правовом ограничении доступа. Источник ограничения неизвестен.",
            true,
        ),
        403 => (
            "Сайт отказал в доступе. Проверьте авторизацию. Возможны ограничения по региону или правила сайта.",
            true,
        ),
        404 => (
            "Страница не найдена. Проверьте адрес или откройте главную страницу сайта.",
            false,
        ),
        500..=599 => ("Ошибка сервера. Попробуйте позже.", false),
        400..=499 => (
            "Сайт отклонил запрос. Проверьте адрес и права доступа.",
            false,
        ),
        -130 | -111 | -115 | -127 => (
            "Не удалось подключиться через прокси. Проверьте адрес, порт и доступность сервера.",
            true,
        ),
        -106 => (
            "Нет подключения к интернету. Проверьте Wi-Fi или кабель.",
            false,
        ),
        -105 | -137 => (
            "Не удалось определить IP-адрес. Проверьте написание домена и настройки DNS.",
            true,
        ),
        -7 | -118 => (
            "Истекло время ожидания. Возможны перегрузка сайта или неполадки в сети.",
            true,
        ),
        -102 => ("Сервер отклонил соединение. Проверьте адрес и порт.", true),
        _ if domain == "CertificateErrorDomain" || (-299..=-200).contains(&code) => (
            "Ошибка сертификата. Проверьте дату и адрес сайта. Не вводите личные данные.",
            false,
        ),
        _ => (
            "Соединение прервано. Проверьте интернет и доступность других сайтов.",
            true,
        ),
    }
}
#[test]
fn validate() {
    assert_eq!(endpoint("socks5://127.0.0.1:1080").unwrap().2, 1080);
    for s in [
        "http://user@host:80",
        "socks5://host:0",
        "http://host/path",
        "https://host:80",
    ] {
        assert!(endpoint(s).is_none());
    }
}
#[test]
fn hints() {
    assert!(diagnosis("", 451).1 && diagnosis("", -105).1);
    assert!(!diagnosis("", 404).1 && !diagnosis("CertificateErrorDomain", -201).1);
}
