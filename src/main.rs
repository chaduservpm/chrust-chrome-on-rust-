#![cfg_attr(windows, windows_subsystem = "windows")]
mod download;
mod network;
mod profile;
use pyo3::{prelude::*, types::PyDict};
use url::Url;

fn destination(input: &str) -> Option<Url> {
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
    Some(Url::parse_with_params("https://duckduckgo.com/", [("q", s)]).unwrap())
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
                page.call_method0("deleteLater")?;
                if tabs.call_method0("count")?.extract::<usize>()? == 0 {
                    ui.call_method0("close")?;
                }
            }
        }
        "go" => {
            let input = address.call_method0("text")?.extract::<String>()?;
            if let Some(url) = destination(&input) {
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
        globals.set_item("endpoint", wrap_pyfunction!(network::endpoint, py)?)?;
        globals.set_item("diagnosis", wrap_pyfunction!(network::diagnosis, py)?)?;
        globals.set_item("filename", wrap_pyfunction!(download::filename, py)?)?;
        globals.set_item("progress", wrap_pyfunction!(download::progress, py)?)?;
        globals.set_item("Profile", py.get_type::<profile::Profile>())?;
        globals.set_item("action", wrap_pyfunction!(action, py)?)?;
        py.run(
            &std::ffi::CString::new(include_str!("ui.py")).unwrap(),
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
        assert_eq!(destination(input).unwrap().as_str(), expected);
    }
}
#[test]
fn search() {
    assert_eq!(
        destination("кот & пёс")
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
        assert!(destination(input).is_none());
    }
}
