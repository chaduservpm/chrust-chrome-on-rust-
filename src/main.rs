#![cfg_attr(windows, windows_subsystem = "windows")]
mod activation;
mod clipboard;
mod connection;
mod consent;
mod dialogs;
mod download;
mod download_guard;
mod drag;
mod home;
mod launchpad;
mod library;
mod memory;
mod motion;
mod network;
mod page_events;
mod palette;
mod password_csv;
mod passwords;
mod preferences;
mod profile;
mod quick;
mod security;
mod settings_actions;
mod shell;
mod tabs;
mod theme;
mod toolbar;
mod vault;
mod vpn;
mod vpn_panel;
mod windows;
mod workspace;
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
        "reopen" => {
            let closed = ui.getattr("closed_tabs")?;
            if let Some(url) = closed.call_method0("pop")?.extract::<Option<String>>()? {
                ui.call_method1("open_url", (url,))?;
            }
        }
        "next" | "previous" => {
            let count = tabs.call_method0("count")?.extract::<i32>()?;
            if count > 0 {
                let position = tabs.call_method0("currentIndex")?.extract::<i32>()?;
                let step = if command == "next" { 1 } else { -1 };
                tabs.call_method1("setCurrentIndex", ((position + step).rem_euclid(count),))?;
            }
        }
        "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" => {
            let count = tabs.call_method0("count")?.extract::<i32>()?;
            let number = i32::from(command.as_bytes()[0] - b'0');
            let target = if number == 9 { count - 1 } else { number - 1 };
            if target >= 0 && target < count {
                tabs.call_method1("setCurrentIndex", (target,))?;
            }
        }
        "close" => {
            let i = if index < 0 {
                tabs.call_method0("currentIndex")?.extract()?
            } else {
                index
            };
            let page = tabs.call_method1("widget", (i,))?;
            if !page.is_none() {
                if ui
                    .getattr("network")?
                    .getattr("values")?
                    .get_item("history")?
                    .is_truthy()?
                {
                    let url = page.call_method0("url")?.call_method0("toString")?;
                    ui.getattr("closed_tabs")?
                        .call_method1("remember", (url,))?;
                }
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

// These sources remain in the binary's read-only mapping until requested.
// Avoid allocating and compiling the optional VPN and test modules at startup.
macro_rules! script {
    ($file:literal) => {
        std::ffi::CStr::from_bytes_with_nul(concat!(include_str!($file), "\0").as_bytes())
            .expect("embedded Python source")
    };
}
#[pyfunction]
fn load_vpn(scope: &Bound<'_, PyDict>) -> PyResult<()> {
    if !scope.contains("vpn_tab")? {
        scope.py().run(script!("vpn.py"), Some(scope), None)?;
    }
    Ok(())
}

#[pyfunction]
fn load_passwords(scope: &Bound<'_, PyDict>) -> PyResult<()> {
    if !scope.contains("password_manager")? {
        scope
            .py()
            .run(script!("password_ui.py"), Some(scope), None)?;
    }
    Ok(())
}
fn main() -> PyResult<()> {
    #[cfg(windows)]
    std::env::set_current_dir(std::env::current_exe()?.parent().unwrap())?;
    Python::with_gil(|py| {
        let globals = PyDict::new(py);
        globals.set_item(
            "private_copy",
            wrap_pyfunction!(clipboard::private_copy, py)?,
        )?;
        globals.set_item("expire_copy", wrap_pyfunction!(clipboard::expire_copy, py)?)?;
        globals.set_item("LOGIN_HINT", include_str!("login_hint.js"))?;
        globals.set_item("Consent", py.get_type::<consent::Consent>())?;
        globals.set_item(
            "apply_settings",
            wrap_pyfunction!(settings_actions::apply_settings, py)?,
        )?;
        globals.set_item(
            "clear_data",
            wrap_pyfunction!(settings_actions::clear_data, py)?,
        )?;
        globals.set_item(
            "data_controls",
            wrap_pyfunction!(settings_actions::data_controls, py)?,
        )?;
        globals.set_item(
            "change_route",
            wrap_pyfunction!(settings_actions::change_route, py)?,
        )?;
        globals.set_item(
            "direct_connection",
            wrap_pyfunction!(settings_actions::direct_connection, py)?,
        )?;
        globals.set_item(
            "page_lifecycle",
            wrap_pyfunction!(page_events::page_lifecycle, py)?,
        )?;
        globals.set_item(
            "loading_line",
            wrap_pyfunction!(page_events::loading_line, py)?,
        )?;
        globals.set_item("page_event", wrap_pyfunction!(page_events::page_event, py)?)?;
        globals.set_item("bind_page", wrap_pyfunction!(page_events::bind_page, py)?)?;
        globals.set_item("select_page", wrap_pyfunction!(workspace::select_page, py)?)?;
        globals.set_item("sweep_all", wrap_pyfunction!(workspace::sweep_all, py)?)?;
        globals.set_item("find_action", wrap_pyfunction!(workspace::find_action, py)?)?;
        globals.set_item(
            "render_connection",
            wrap_pyfunction!(connection::render_connection, py)?,
        )?;
        globals.set_item("drop_tab", wrap_pyfunction!(drag::drop_tab, py)?)?;
        globals.set_item("drag_to", wrap_pyfunction!(drag::drag_to, py)?)?;
        globals.set_item("change_link", wrap_pyfunction!(quick::change_link, py)?)?;
        globals.set_item("validate_link", wrap_pyfunction!(quick::validate_link, py)?)?;
        globals.set_item("quick_links", wrap_pyfunction!(quick::quick_links, py)?)?;
        globals.set_item("draw_switch", wrap_pyfunction!(motion::draw_switch, py)?)?;
        globals.set_item("slide_switch", wrap_pyfunction!(motion::slide_switch, py)?)?;
        globals.set_item("focus_glow", wrap_pyfunction!(motion::focus_glow, py)?)?;
        globals.set_item("fade", wrap_pyfunction!(motion::fade, py)?)?;
        globals.set_item("edit_login", wrap_pyfunction!(dialogs::edit_login, py)?)?;
        globals.set_item(
            "confirm_logins",
            wrap_pyfunction!(dialogs::confirm_logins, py)?,
        )?;
        globals.set_item(
            "vault_buttons",
            wrap_pyfunction!(dialogs::vault_buttons, py)?,
        )?;
        globals.set_item(
            "vault_results",
            wrap_pyfunction!(dialogs::vault_results, py)?,
        )?;
        globals.set_item("vault_dialog", wrap_pyfunction!(dialogs::vault_dialog, py)?)?;
        globals.set_item(
            "vault_message",
            wrap_pyfunction!(dialogs::vault_message, py)?,
        )?;
        globals.set_item("Palette", py.get_type::<palette::Palette>())?;
        globals.set_item("tab_menu", wrap_pyfunction!(shell::tab_menu, py)?)?;
        globals.set_item("page_control", wrap_pyfunction!(shell::page_control, py)?)?;
        globals.set_item(
            "prepare_download",
            wrap_pyfunction!(download_guard::prepare_download, py)?,
        )?;
        globals.set_item(
            "select_download",
            wrap_pyfunction!(download_guard::select_download, py)?,
        )?;
        globals.set_item(
            "settings_shell",
            wrap_pyfunction!(preferences::settings_shell, py)?,
        )?;
        globals.set_item(
            "loading_status",
            wrap_pyfunction!(network::loading_status, py)?,
        )?;
        globals.set_item(
            "fullscreen_request",
            wrap_pyfunction!(security::fullscreen_request, py)?,
        )?;
        globals.set_item(
            "handle_permission",
            wrap_pyfunction!(security::handle_permission, py)?,
        )?;
        globals.set_item("build_chrome", wrap_pyfunction!(shell::build_chrome, py)?)?;
        globals.set_item("PasswordBook", py.get_type::<passwords::PasswordBook>())?;
        globals.set_item("load_passwords", wrap_pyfunction!(load_passwords, py)?)?;
        globals.set_item(
            "ensure_downloads",
            wrap_pyfunction!(download::ensure_downloads, py)?,
        )?;
        globals.set_item(
            "download_row",
            wrap_pyfunction!(download::download_row, py)?,
        )?;
        globals.set_item(
            "update_download",
            wrap_pyfunction!(download::update_download, py)?,
        )?;
        globals.set_item("VERSION", env!("CARGO_PKG_VERSION"))?;
        globals.set_item(
            "profile_folder",
            wrap_pyfunction!(profile::profile_folder, py)?,
        )?;
        globals.set_item("reclaim", wrap_pyfunction!(memory::reclaim, py)?)?;
        globals.set_item("show_find", wrap_pyfunction!(workspace::show_find, py)?)?;
        globals.set_item(
            "refresh_navigation",
            wrap_pyfunction!(workspace::refresh_navigation, py)?,
        )?;
        globals.set_item("load_vpn", wrap_pyfunction!(load_vpn, py)?)?;
        globals.set_item(
            "populate_library",
            wrap_pyfunction!(library::populate_library, py)?,
        )?;
        globals.set_item("TabIndex", py.get_type::<library::TabIndex>())?;
        globals.set_item("style_home", wrap_pyfunction!(launchpad::style_home, py)?)?;
        globals.set_item(
            "render_links",
            wrap_pyfunction!(launchpad::render_links, py)?,
        )?;
        globals.set_item("vpn_panel", wrap_pyfunction!(vpn_panel::vpn_panel, py)?)?;
        globals.set_item("build_home", wrap_pyfunction!(home::build_home, py)?)?;
        globals.set_item("release_home", wrap_pyfunction!(home::release_home, py)?)?;
        globals.set_item("ClosedTabs", py.get_type::<tabs::ClosedTabs>())?;
        globals.set_item(
            "detach_window",
            wrap_pyfunction!(windows::detach_window, py)?,
        )?;
        globals.set_item(
            "outside_strip",
            wrap_pyfunction!(windows::outside_strip, py)?,
        )?;
        globals.set_item("transfer_tab", wrap_pyfunction!(windows::transfer_tab, py)?)?;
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
        let run = || -> PyResult<()> {
            py.run(script!("ui.py"), Some(&globals), None)?;
            if std::env::var_os("CHRUST_TEST").is_some_and(|v| !v.is_empty()) {
                load_vpn(&globals)?;
                py.run(script!("smoke.py"), Some(&globals), None)?;
            }
            py.run(script!("event_loop.py"), Some(&globals), None)
        };
        run().map_err(|e| {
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
