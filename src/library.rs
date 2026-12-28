use pyo3::prelude::*;
use url::Url;

fn menu_action(menu: &Bound<'_, PyAny>, label: &str, handler: Bound<'_, PyAny>) -> PyResult<()> {
    let item = menu.call_method1("addAction", (label,))?;
    item.getattr("triggered")?
        .call_method1("connect", (handler,))?;
    Ok(())
}
#[pyfunction]
pub fn populate_library(window: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    let menu = window.getattr("library")?;
    let data = window.getattr("data")?;
    menu.call_method0("clear")?;
    for (name, ru, eng) in [
        ("new_window", "Новое окно\tCtrl+N", "New window\tCtrl+N"),
        (
            "find_tab",
            "Поиск по вкладкам\tCtrl+Shift+A",
            "Search tabs\tCtrl+Shift+A",
        ),
        (
            "reopen",
            "Вернуть вкладку\tCtrl+Shift+T",
            "Reopen closed tab\tCtrl+Shift+T",
        ),
    ] {
        let handler = if name == "reopen" {
            window.call_method1("callback", (name,))?
        } else {
            window.getattr(name)?
        };
        menu_action(&menu, if en { eng } else { ru }, handler)?;
    }
    menu_action(
        &menu,
        if en {
            "Find on page\tCtrl+F"
        } else {
            "Найти на странице\tCtrl+F"
        },
        window.getattr("begin_find")?,
    )?;
    menu_action(
        &menu,
        if en {
            "Free memory\tCtrl+Shift+M"
        } else {
            "Освободить память\tCtrl+Shift+M"
        },
        window.getattr("free_memory")?,
    )?;
    menu_action(
        &menu,
        if en {
            "Password manager"
        } else {
            "Менеджер паролей"
        },
        window.getattr("manage_passwords")?,
    )?;
    menu_action(
        &menu,
        if en {
            "Autofill\tCtrl+Shift+L"
        } else {
            "Автозаполнение\tCtrl+Shift+L"
        },
        window.getattr("fill_password")?,
    )?;
    menu.call_method0("addSeparator")?;
    for (field, ru, eng) in [
        ("bookmarks", "Закладки", "Bookmarks"),
        ("history", "История", "History"),
    ] {
        let group = menu.call_method1("addMenu", (if en { eng } else { ru },))?;
        let entries = data.getattr(field)?.extract::<Vec<(String, String)>>()?;
        if entries.is_empty() {
            group
                .call_method1("addAction", (if en { "Empty" } else { "Пока пусто" },))?
                .call_method1("setEnabled", (false,))?;
        }
        for (link, title) in entries {
            let host = Url::parse(&link)
                .ok()
                .and_then(|u| u.host_str().map(str::to_owned))
                .unwrap_or_default();
            let text = if title.is_empty() {
                link.as_str()
            } else {
                title.as_str()
            };
            let label = format!("{host}  ·  {text}")
                .chars()
                .take(72)
                .collect::<String>()
                .replace('&', "&&");
            let item = group.call_method1("addAction", (label,))?;
            item.call_method1("setStatusTip", (&link,))?;
            let handler = window.call_method1("open_callback", (link,))?;
            item.getattr("triggered")?
                .call_method1("connect", (handler,))?;
        }
    }
    let previous = menu.call_method1(
        "addAction",
        (if en {
            "Restore previous tabs"
        } else {
            "Открыть вкладки прошлого сеанса"
        },),
    )?;
    previous.call_method1("setEnabled", (data.getattr("has_session")?,))?;
    previous
        .getattr("triggered")?
        .call_method1("connect", (window.getattr("restore")?,))?;
    menu_action(
        &menu,
        if en {
            "Clear history and previous session"
        } else {
            "Очистить историю и прошлый сеанс"
        },
        window.getattr("clear")?,
    )?;
    menu.call_method0("addSeparator")?;
    menu_action(
        &menu,
        if en { "Settings" } else { "Настройки" },
        window.getattr("edit_preferences")?,
    )?;
    let version = menu.call_method1(
        "addAction",
        (concat!("chrust  ", env!("CARGO_PKG_VERSION")),),
    )?;
    version.call_method1("setEnabled", (false,))?;
    Ok(())
}

struct Entry {
    label: String,
    host: String,
    title: String,
    location: String,
    window: usize,
    index: usize,
}
impl Entry {
    fn rank(&self, words: &[&str]) -> Option<usize> {
        let mut total = 0;
        for word in words {
            total += if self.host == *word || self.title == *word {
                0
            } else if self.host.starts_with(word) || self.title.starts_with(word) {
                1
            } else if self.title.contains(word) || self.host.contains(word) {
                2
            } else if self.location.contains(word) {
                3
            } else {
                return None;
            };
        }
        Some(total)
    }
}

/// A short-lived snapshot stores searchable strings only. It never requests
/// a WebEngine page, including for URLs pending lazy session restoration.
#[pyclass]
pub struct TabIndex(Vec<Entry>);
#[pymethods]
impl TabIndex {
    #[new]
    pub fn new(windows: &Bound<'_, PyAny>, en: bool) -> PyResult<Self> {
        let mut entries = Vec::new();
        for window in 0..windows.len()? {
            let owner = windows.get_item(window)?;
            let tabs = owner.getattr("tabs")?;
            let bar = owner.getattr("strip")?;
            let count = tabs.call_method0("count")?.extract::<usize>()?;
            for index in 0..count {
                let page = tabs.call_method1("widget", (index,))?;
                let url = page.call_method0("url")?;
                let host = url.call_method0("host")?.extract::<String>()?;
                let title = bar
                    .call_method1("tabText", (index,))?
                    .extract::<String>()?
                    .replace("&&", "&");
                let location = url.call_method0("toString")?.extract::<String>()?;
                let context = if en { "Window" } else { "Окно" };
                let suffix = if host.is_empty() {
                    String::new()
                } else {
                    format!("   ·   {host}")
                };
                let label = format!("{title}{suffix}   ·   {context} {}", window + 1);
                entries.push(Entry {
                    label,
                    host: host.to_lowercase(),
                    title: title.to_lowercase(),
                    location: location
                        .chars()
                        .take(2048)
                        .collect::<String>()
                        .to_lowercase(),
                    window,
                    index,
                });
            }
        }
        Ok(Self(entries))
    }
    pub fn matches(&self, query: &str) -> Vec<(usize, usize, String)> {
        let input = query.to_lowercase();
        let words = input.split_whitespace().collect::<Vec<_>>();
        let mut found = self
            .0
            .iter()
            .filter_map(|row| row.rank(&words).map(|score| (score, row)))
            .collect::<Vec<_>>();
        found.sort_by_key(|(score, row)| (*score, row.window, row.index));
        found
            .into_iter()
            .map(|(_, entry)| (entry.window, entry.index, entry.label.clone()))
            .collect()
    }
}
