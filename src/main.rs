#![cfg_attr(windows, windows_subsystem = "windows")]
mod activation;
mod download;
mod memory;
mod network;
mod preferences;
mod profile;
mod tabs;
mod theme;
mod toolbar;
mod vault;
mod vpn;
use pyo3::{prelude::*, types::PyDict};
use url::Url;

fn destination(input: &str, provider: &str) -> Option<Url> {
    let s = input.trim();
    if s.is_empty() {
        return None;
    }
    let explicit = s.starts_with("https://") || s.starts_with("http://");
    let host = s.split(['/', '?', '#', ':']).next()?;
    if explicit
        || (!s.contains(char::is_whitespace)
            && (host.contains('.') || host == "localhost" || s.starts_with('[')))
    {
        let prefix = if explicit {
            ""
        } else if matches!(host, "localhost" | "127.0.0.1") || s.starts_with("[::1]") {
            "http://"
        } else {
            "https://"
        };
        let url = Url::parse(&format!("{prefix}{s}")).ok()?;
        return (url.has_host() && url.username().is_empty() && url.password().is_none())
            .then_some(url);
    }
    if s.contains("://") || s.starts_with("javascript:") || s.starts_with("data:") {
        return None;
    }
    let base = match provider {
        "DuckDuckGo" => "https://duckduckgo.com/",
        "Bing" => "https://www.bing.com/search",
        _ => "https://www.google.com/search",
    };
    Some(Url::parse_with_params(base, [("q", s)]).unwrap())
}

#[pyfunction]
fn action(ui: &Bound<'_, PyAny>, command: &str, index: i32) -> PyResult<()> {
    let tabs = ui.getattr("tabs")?;
    let current = || tabs.call_method0("currentWidget");
    let address = ui.getattr("address")?;
    match command {
        "new" => {
            let page = ui.call_method0("make_page")?;
            tabs.call_method1("addTab", (&page, "Новая вкладка"))?;
            ui.getattr("strip")?
                .call_method1("addTab", (ui.getattr("new_title")?,))?;
            tabs.call_method1("setCurrentWidget", (&page,))?;
            address.call_method0("setFocus")?;
        }
        "close" => {
            let i = if index < 0 {
                tabs.call_method0("currentIndex")?.extract()?
            } else {
                index
            };
            let page = tabs.call_method1("widget", (i,))?;
            if !page.is_none() {
                tabs.call_method1("removeTab", (i,))?;
                ui.getattr("strip")?.call_method1("removeTab", (i,))?;
                ui.getattr("strip")?
                    .call_method1("setCurrentIndex", (tabs.call_method0("currentIndex")?,))?;
                page.call_method0("deleteLater")?;
                if tabs.call_method0("count")?.extract::<usize>()? == 0 {
                    ui.call_method0("close")?;
                }
            }
        }
        "go" => {
            let input = address.call_method0("text")?.extract::<String>()?;
            if let Some(url) = destination(&input, &ui.getattr("provider")?.extract::<String>()?) {
                let page = current()?;
                page.call_method1("setUrl", (ui.getattr("url")?.call1((url.as_str(),))?,))?;
                page.call_method0("setFocus")?;
            } else {
                address.call_method0("selectAll")?;
            }
        }
        "back" | "forward" | "reload" => {
            current()?.call_method0(command)?;
        }
        "focus" => {
            address.call_method0("setFocus")?;
            address.call_method0("selectAll")?;
        }
        _ => unreachable!(),
    }
    Ok(())
}

fn main() -> PyResult<()> {
    #[cfg(windows)]
    std::env::set_current_dir(std::env::current_exe()?.parent().unwrap())?;
    Python::with_gil(|py| {
        let globals = PyDict::new(py);
        globals.set_item(
            "activation_file",
            wrap_pyfunction!(activation::activation_file, py)?,
        )?;
        globals.set_item(
            "verify_confirmation",
            wrap_pyfunction!(activation::verify_confirmation, py)?,
        )?;
        globals.set_item("diagnosis", wrap_pyfunction!(network::diagnosis, py)?)?;
        globals.set_item("filename", wrap_pyfunction!(download::filename, py)?)?;
        globals.set_item("progress", wrap_pyfunction!(download::progress, py)?)?;
        globals.set_item("Servers", py.get_type::<vpn::Servers>())?;
        globals.set_item("theme", wrap_pyfunction!(theme::theme, py)?)?;
        globals.set_item("paint_toolbar", wrap_pyfunction!(theme::paint_toolbar, py)?)?;
        globals.set_item("refresh_star", wrap_pyfunction!(theme::refresh_star, py)?)?;
        globals.set_item(
            "read_settings",
            wrap_pyfunction!(preferences::read_settings, py)?,
        )?;
        globals.set_item(
            "apply_engine",
            wrap_pyfunction!(preferences::apply_engine, py)?,
        )?;
        globals.set_item(
            "build_settings",
            wrap_pyfunction!(preferences::build_settings, py)?,
        )?;
        globals.set_item("reset_form", wrap_pyfunction!(preferences::reset_form, py)?)?;
        globals.set_item(
            "commit_form",
            wrap_pyfunction!(preferences::commit_form, py)?,
        )?;
        globals.set_item("Residency", py.get_type::<memory::Residency>())?;
        globals.set_item("guard_script", wrap_pyfunction!(memory::guard_script, py)?)?;
        globals.set_item("Drag", py.get_type::<tabs::Drag>())?;
        globals.set_item("DomainList", py.get_type::<tabs::DomainList>())?;
        globals.set_item("site", wrap_pyfunction!(tabs::site, py)?)?;
        globals.set_item(
            "restore_session",
            wrap_pyfunction!(tabs::restore_session, py)?,
        )?;
        globals.set_item(
            "build_toolbar",
            wrap_pyfunction!(toolbar::build_toolbar, py)?,
        )?;
        globals.set_item("protect", wrap_pyfunction!(vault::protect, py)?)?;
        globals.set_item("blocked", wrap_pyfunction!(memory::blocked, py)?)?;
        globals.set_item("tab_width", wrap_pyfunction!(tabs::tab_width, py)?)?;
        globals.set_item("Profile", py.get_type::<profile::Profile>())?;
        globals.set_item("action", wrap_pyfunction!(action, py)?)?;
        py.run(
            &std::ffi::CString::new(concat!(include_str!("vpn.py"), "\n", include_str!("ui.py")))
                .unwrap(),
            Some(&globals),
            None,
        )
        .map_err(|e| {
            e.print(py);
            e
        })
    })
}

#[test]
fn navigation() {
    for (input, expected) in [
        (" example.org ", "https://example.org/"),
        ("localhost:9000", "http://localhost:9000/"),
        ("http://example.org/a", "http://example.org/a"),
    ] {
        assert_eq!(destination(input, "Google").unwrap().as_str(), expected);
    }
}
#[test]
fn search() {
    assert_eq!(
        destination("кот & пёс", "Google")
            .unwrap()
            .query_pairs()
            .next()
            .unwrap()
            .1,
        "кот & пёс"
    );
}
#[test]
fn reject() {
    for input in [
        "",
        "file:///tmp/x",
        "javascript:alert(1)",
        "https://user@example.com",
    ] {
        assert!(destination(input, "Google").is_none());
    }
}

#[test]
fn providers() {
    for (provider, host) in [
        ("Google", "www.google.com"),
        ("Bing", "www.bing.com"),
        ("DuckDuckGo", "duckduckgo.com"),
    ] {
        assert_eq!(
            destination("red fox", provider).unwrap().host_str(),
            Some(host)
        );
    }
}
