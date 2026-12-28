use pyo3::prelude::*;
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
            "Не удалось подключиться к серверу. Проверьте настройки VPN.",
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
fn hints() {
    assert!(diagnosis("", 451).1 && diagnosis("", -105).1);
    assert!(!diagnosis("", 404).1 && !diagnosis("CertificateErrorDomain", -201).1);
}

fn english_reason(domain: &str, code: i32) -> &'static str {
    if domain == "CertificateErrorDomain" || (-299..=-200).contains(&code) {
        return "The secure connection could not be verified. Check the hostname and system clock. Do not enter credentials.";
    }
    match code {
        403 => "Access denied. Check your sign-in and site permissions.",
        404 => "Page not found. Check the address or open the site homepage.",
        451 => "The server reports a legal restriction. The source of this restriction is unknown.",
        500..=599 => "The server encountered an error. Try again later.",
        400..=499 => "The server rejected this request. Check the address and permissions.",
        -106 => "No internet connection. Check your network.",
        -105 | -137 => "Could not resolve the hostname. Check the spelling and your DNS settings.",
        -118 | -7 => "The request timed out. Check the connection or try again later.",
        -102 => "Connection refused. Check the address and port.",
        -130 | -111 | -115 | -127 => "Could not reach the server. Check your VPN settings.",
        _ => "Check your connection and the website address.",
    }
}

fn action_button<'py>(
    layout: &Bound<'py, PyAny>,
    label: &str,
    slot: Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let widgets = layout.py().import("PySide6.QtWidgets")?;
    let button = widgets.getattr("QPushButton")?.call1((label,))?;
    button
        .getattr("clicked")?
        .call_method1("connect", (slot,))?;
    layout.call_method1("addWidget", (&button,))?;
    Ok(button)
}

/// Allocate recovery controls only for actual errors. A normal open tab
/// needs no error overlay, hidden form or retry callback.
fn error_panel<'py>(tab: &Bound<'py, PyAny>, en: bool) -> PyResult<Bound<'py, PyAny>> {
    let py = tab.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let panel = widgets.getattr("QWidget")?.call1((tab,))?;
    panel.call_method1("setObjectName", ("networkError",))?;
    panel.call_method1("setAutoFillBackground", (true,))?;
    panel.call_method1("setAttribute", (qt.getattr("WA_StyledBackground")?, true))?;
    let layout = widgets.getattr("QVBoxLayout")?.call1((&panel,))?;
    layout.call_method1("setContentsMargins", (54, 24, 54, 24))?;
    layout.call_method1("setSpacing", (16,))?;
    layout.call_method0("addStretch")?;
    let heading = widgets.getattr("QLabel")?.call1((if en {
        "Page unavailable"
    } else {
        "Не удалось открыть страницу"
    },))?;
    heading.call_method1("setObjectName", ("errorTitle",))?;
    heading.call_method1("setWordWrap", (true,))?;
    layout.call_method1("addWidget", (heading,))?;
    let details = widgets.getattr("QLabel")?.call0()?;
    details.call_method1("setTextFormat", (qt.getattr("PlainText")?,))?;
    details.call_method1("setWordWrap", (true,))?;
    details.call_method1(
        "setTextInteractionFlags",
        (qt.getattr("TextSelectableByMouse")?,),
    )?;
    layout.call_method1("addWidget", (&details,))?;
    let buttons = widgets.getattr("QHBoxLayout")?.call0()?;
    let retry = action_button(
        &buttons,
        if en { "Retry" } else { "Повторить" },
        tab.getattr("retry_page")?,
    )?;
    retry.call_method1("setObjectName", ("primary",))?;
    let offer = action_button(&buttons, "VPN", tab.getattr("error_vpn")?)?;
    let dismiss = action_button(
        &buttons,
        if en {
            "Show site response"
        } else {
            "Показать ответ сайта"
        },
        panel.getattr("hide")?,
    )?;
    buttons.call_method0("addStretch")?;
    layout.call_method1("addLayout", (buttons,))?;
    layout.call_method0("addStretch")?;
    panel.setattr("details", details)?;
    panel.setattr("offer", offer)?;
    panel.setattr("dismiss", dismiss)?;
    tab.setattr("failure", &panel)?;
    Ok(panel)
}

#[pyfunction]
pub fn loading_status(tab: &Bound<'_, PyAny>, info: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    let state = info
        .call_method0("status")?
        .getattr("name")?
        .extract::<String>()?;
    let existing = tab.getattr("failure")?;
    if state == "LoadStartedStatus" {
        if !existing.is_none() {
            existing.call_method0("hide")?;
            existing.call_method0("deleteLater")?;
            tab.setattr("failure", tab.py().None())?;
        }
        return Ok(());
    }
    let code = info.call_method0("errorCode")?.extract::<i32>()?;
    let response = state == "LoadSucceededStatus" && matches!(code, 403 | 451);
    if state != "LoadFailedStatus" && !response {
        return Ok(());
    }
    let url = info.call_method0("url")?;
    let Some(origin) = crate::security::address(&url)? else {
        return Ok(());
    };
    let domain = info
        .call_method0("errorDomain")?
        .getattr("name")?
        .extract::<String>()?;
    let (ru, possible) = diagnosis(&domain, code);
    let secure_error = domain == "CertificateErrorDomain" || (-299..=-200).contains(&code);
    let reason = if en {
        english_reason(&domain, code)
    } else {
        ru
    };
    let mut text = format!("{origin}   ·   {code}\n\n{reason}");
    if possible && !secure_error {
        let listed = tab
            .getattr("browser")?
            .getattr("domains")?
            .call_method1("match", (&url,))?
            .extract::<String>()?;
        if !listed.is_empty() {
            let note = if en {
                "The domain appears on the AntiFilter list. This does not establish the cause of the error."
            } else {
                "Домен есть в списке AntiFilter. Причина ошибки может быть другой."
            };
            text.push_str(&format!("\n\n{listed} · {note}"));
        }
    }
    let panel = if existing.is_none() {
        error_panel(tab, en)?
    } else {
        existing
    };
    panel.setattr("target", url)?;
    panel.getattr("details")?.call_method1("setText", (text,))?;
    panel
        .getattr("offer")?
        .call_method1("setVisible", (possible && !secure_error,))?;
    panel
        .getattr("dismiss")?
        .call_method1("setVisible", (response && !secure_error,))?;
    panel.call_method1("setGeometry", (tab.call_method0("rect")?,))?;
    panel.call_method0("show")?;
    panel.call_method0("raise_")?;
    Ok(())
}
