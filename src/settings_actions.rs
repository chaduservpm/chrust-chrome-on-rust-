//! Settings actions shared by all windows using the current Qt profile.
use pyo3::{exceptions::PyValueError, prelude::*};
type Widget<'a> = Bound<'a, PyAny>;

fn tunnel_port(endpoint: &str) -> PyResult<u16> {
    endpoint
        .strip_prefix("socks5://127.0.0.1:")
        .filter(|s| s.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|s| s.parse::<u16>().ok())
        .filter(|port| *port != 0)
        .ok_or_else(|| PyValueError::new_err("Invalid local VPN endpoint"))
}

fn configure_route(py: Python<'_>, port: Option<u16>) -> PyResult<()> {
    let network = py.import("PySide6.QtNetwork")?;
    let proxy = network.getattr("QNetworkProxy")?;
    let route = match port {
        None => proxy.call1((proxy.getattr("NoProxy")?,))?,
        Some(port) => proxy.call1((proxy.getattr("Socks5Proxy")?, "127.0.0.1", port))?,
    };
    network
        .getattr("QNetworkProxyFactory")?
        .call_method1("setUseSystemConfiguration", (false,))?;
    proxy.call_method1("setApplicationProxy", (route,))?;
    Ok(())
}

#[pyfunction]
pub fn direct_connection(py: Python<'_>) -> PyResult<()> {
    configure_route(py, None)
}

#[pyfunction]
pub fn change_route(
    settings: &Widget,
    windows: &Widget,
    enabled: bool,
    endpoint: &str,
) -> PyResult<()> {
    let py = settings.py();
    let port = if enabled {
        Some(tunnel_port(endpoint)?)
    } else {
        None
    };
    configure_route(py, port)?;
    settings.setattr("active", enabled)?;
    settings.setattr("raw", if enabled { endpoint } else { "" })?;
    let style = if enabled {
        "color:#13b982; font-weight:700"
    } else {
        ""
    };
    for window in windows.try_iter()? {
        window?
            .getattr("vpn_button")?
            .call_method1("setStyleSheet", (style,))?;
    }
    // Never start WebEngine just to change settings on the launch page.
    let engine = settings.call_method0("parent")?.getattr("_engine")?;
    if engine.is_none() {
        return Ok(());
    }
    let probe = py
        .import("PySide6.QtWebEngineCore")?
        .getattr("QWebEnginePage")?
        .call1((engine, settings))?;
    probe
        .getattr("loadFinished")?
        .call_method1("connect", (probe.getattr("deleteLater")?,))?;
    let url = py
        .import("PySide6.QtCore")?
        .getattr("QUrl")?
        .call1(("http://127.0.0.1:0/",))?;
    probe.call_method1("setUrl", (url,))?;
    Ok(())
}

#[pyfunction]
pub fn data_controls(settings: &Widget, group: &Widget, en: bool) -> PyResult<()> {
    let widgets = settings.py().import("PySide6.QtWidgets")?;
    let row = widgets.getattr("QHBoxLayout")?.call0()?;
    for (handler, ru, eng) in [
        ("clear_cache", "Кэш", "Cache"),
        ("clear_cookies", "Cookies", "Cookies"),
        ("clear_history", "История", "History"),
    ] {
        let button = widgets
            .getattr("QPushButton")?
            .call1((if en { eng } else { ru },))?;
        button
            .getattr("clicked")?
            .call_method1("connect", (settings.getattr(handler)?,))?;
        row.call_method1("addWidget", (button,))?;
    }
    group.call_method1("addLayout", (row,))?;
    Ok(())
}

#[pyfunction]
pub fn clear_data(parent: &Widget, owner: &Widget, kind: &str, en: bool) -> PyResult<()> {
    let (ru, eng) = match kind {
        "history" => (
            "Удалить историю, список закрытых вкладок и прошлый сеанс?",
            "Delete history, recently closed tabs and the previous session?",
        ),
        "cookies" => (
            "Удалить все cookies? На сайтах может потребоваться повторный вход.",
            "Delete all cookies? You may need to sign in again.",
        ),
        "cache" => (
            "Очистить кэш? При следующем открытии сайты могут загружаться дольше.",
            "Clear the cache? Sites may load more slowly on the next visit.",
        ),
        _ => return Err(PyValueError::new_err("Unknown data category")),
    };
    if !crate::security::question(
        parent,
        "chrust",
        if en { eng } else { ru },
        if en { "Delete" } else { "Удалить" },
        if en { "Cancel" } else { "Отмена" },
    )? {
        return Ok(());
    }
    match kind {
        "history" => {
            owner.getattr("closed_tabs")?.call_method0("clear")?;
            owner.call_method1("save", (owner.getattr("data")?.getattr("clear_history")?,))?;
        }
        "cookies" => {
            owner
                .getattr("engine")?
                .call_method0("cookieStore")?
                .call_method0("deleteAllCookies")?;
        }
        "cache" => {
            owner.getattr("engine")?.call_method0("clearHttpCache")?;
        }
        _ => unreachable!(),
    }
    Ok(())
}

#[pyfunction]
pub fn apply_settings(settings: &Widget, windows: &Widget, en: bool) -> PyResult<()> {
    let vpn = settings
        .getattr("sections")?
        .call_method0("currentIndex")?
        .extract::<usize>()?
        == 1;
    if !vpn {
        if !crate::preferences::commit_form(settings)? {
            let warning = if en {
                "Invalid startup URL"
            } else {
                "Проверьте адрес страницы запуска"
            };
            settings
                .py()
                .import("PySide6.QtWidgets")?
                .getattr("QMessageBox")?
                .call_method1("warning", (settings, "chrust", warning))?;
            return Ok(());
        }
        if !settings
            .call_method0("parent")?
            .getattr("_engine")?
            .is_none()
        {
            settings.call_method0("update_engine")?;
        }
        for item in windows.try_iter()? {
            let window = item?;
            window.call_method0("configure")?;
            let index = window.getattr("tabs")?.call_method0("currentIndex")?;
            window.call_method1("selection", (index,))?;
        }
    }
    settings.call_method0("accept")?;
    Ok(())
}
