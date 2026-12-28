use crate::tabs::site;
use pyo3::prelude::*;
type Obj<'a> = Bound<'a, PyAny>;
#[pyfunction]
pub fn quick_links(raw: &str, en: bool) -> Vec<Vec<String>> {
    if let Ok(items) = serde_json::from_str::<Vec<[String; 2]>>(raw) {
        return items
            .into_iter()
            .filter_map(|[label, url]| {
                let label = label.trim();
                if label.is_empty() || label.chars().any(char::is_control) {
                    return None;
                }
                Some(vec![label.chars().take(32).collect(), site(&url)?])
            })
            .collect();
    }
    [
        ("Gmail", "https://mail.google.com/"),
        ("YouTube", "https://www.youtube.com/"),
        (
            if en { "Maps" } else { "Карты" },
            "https://maps.google.com/",
        ),
        (
            if en { "Drive" } else { "Диск" },
            "https://drive.google.com/",
        ),
    ]
    .into_iter()
    .map(|(name, url)| vec![name.to_owned(), url.to_owned()])
    .collect()
}
fn edit_fields(dialog: &Obj, initial: Option<(String, String)>, en: bool) -> PyResult<()> {
    let w = dialog.py().import("PySide6.QtWidgets")?;
    dialog.call_method1("setMinimumWidth", (440,))?;
    dialog.call_method1(
        "setWindowTitle",
        (if en {
            "Website shortcut"
        } else {
            "Ярлык сайта"
        },),
    )?;
    let form = w.getattr("QFormLayout")?.call1((dialog,))?;
    form.call_method1("setContentsMargins", (24, 24, 24, 24))?;
    form.call_method1("setSpacing", (14,))?;
    let line = w.getattr("QLineEdit")?;
    let name = line.call0()?;
    name.call_method1("setMaxLength", (32,))?;
    let domain = line.call0()?;
    domain.call_method1("setPlaceholderText", ("example.org",))?;
    if let Some((label, url)) = initial {
        name.call_method1("setText", (label,))?;
        domain.call_method1("setText", (url,))?;
    }
    form.call_method1("addRow", (if en { "Name" } else { "Название" }, &name))?;
    form.call_method1(
        "addRow",
        (
            if en {
                "Domain or URL"
            } else {
                "Домен или URL"
            },
            &domain,
        ),
    )?;
    let hint = w.getattr("QLabel")?.call0()?;
    hint.call_method1("setObjectName", ("hint",))?;
    hint.call_method1("setWordWrap", (true,))?;
    hint.call_method1(
        "setTextFormat",
        (dialog
            .py()
            .import("PySide6.QtCore")?
            .getattr("Qt")?
            .getattr("PlainText")?,),
    )?;
    form.call_method1("addRow", (&hint,))?;
    let save = w
        .getattr("QPushButton")?
        .call1((if en { "Save" } else { "Сохранить" },))?;
    save.call_method1("setObjectName", ("primary",))?;
    save.call_method1("setDefault", (true,))?;
    save.getattr("clicked")?
        .call_method1("connect", (dialog.getattr("accept")?,))?;
    form.call_method1("addRow", (&save,))?;
    for (field, widget) in [
        ("label", &name),
        ("domain", &domain),
        ("save", &save),
        ("hint", &hint),
    ] {
        dialog.setattr(field, widget)?;
    }
    for field in [&domain, &name] {
        field
            .getattr("textChanged")?
            .call_method1("connect", (dialog.getattr("validate")?,))?;
    }
    dialog.call_method0("validate")?;
    Ok(())
}
#[pyfunction]
pub fn validate_link(dialog: &Obj, en: bool) -> PyResult<Option<Vec<String>>> {
    let name = dialog
        .getattr("label")?
        .call_method0("text")?
        .extract::<String>()?;
    let domain = dialog
        .getattr("domain")?
        .call_method0("text")?
        .extract::<String>()?;
    let url = site(&domain);
    let ok = !name.trim().is_empty() && url.is_some();
    let preview = match &url {
        Some(url) => url.chars().take(65).collect::<String>(),
        None if domain.is_empty() => if en {
            "HTTPS is added automatically."
        } else {
            "HTTPS добавится автоматически."
        }
        .into(),
        None => if en {
            "Check the domain or paste an HTTP(S) URL."
        } else {
            "Проверьте домен или вставьте ссылку HTTP(S)."
        }
        .into(),
    };
    dialog
        .getattr("hint")?
        .call_method1("setText", (preview,))?;
    dialog.getattr("save")?.call_method1("setEnabled", (ok,))?;
    Ok(url.filter(|_| ok).map(|u| vec![name.trim().to_owned(), u]))
}
#[pyfunction]
pub fn change_link(
    tab: &Obj,
    windows: &Obj,
    editor: &Obj,
    en: bool,
    index: Option<usize>,
    pos: Option<&Obj>,
) -> PyResult<()> {
    let net = tab.getattr("browser")?.getattr("network")?;
    let links = net.getattr("quick")?;
    let mut initial = None;
    let mut remove = false;
    if let Some(i) = index {
        if i >= links.len()? {
            return Ok(());
        }
        let py = tab.py();
        let menu = py
            .import("PySide6.QtWidgets")?
            .getattr("QMenu")?
            .call1((tab,))?;
        let edit = menu.call_method1("addAction", (if en { "Edit" } else { "Изменить" },))?;
        let delete = menu.call_method1("addAction", (if en { "Remove" } else { "Удалить" },))?;
        let choice = menu.call_method1("exec", (pos,))?;
        menu.call_method0("deleteLater")?;
        if choice.is(&delete) {
            remove = true
        } else if choice.is(&edit) {
            let current = links.get_item(i)?;
            initial = Some((
                current.get_item(0)?.extract()?,
                current.get_item(1)?.extract()?,
            ));
        } else {
            return Ok(());
        }
    }
    if remove {
        if let Some(i) = index {
            links.call_method1("pop", (i,))?;
        }
    } else {
        let dialog = editor.call1((tab,))?;
        edit_fields(&dialog, initial, en)?;
        let accepted = dialog.call_method0("exec")?.is_truthy()?;
        dialog.call_method0("deleteLater")?;
        if !accepted {
            return Ok(());
        }
        let Some(item) = validate_link(&dialog, en)? else {
            return Ok(());
        };
        if let Some(i) = index {
            links.set_item(i, item)?;
        } else {
            links.call_method1("append", (item,))?;
        }
    }
    let store = net.getattr("store")?;
    if !store.is_none() {
        let data = links.extract::<Vec<Vec<String>>>()?;
        let json = serde_json::to_string(&data)
            .map_err(|_| pyo3::exceptions::PyValueError::new_err("quick09"))?;
        store.call_method1("setValue", ("quick09", json))?;
        store.call_method0("sync")?;
    }
    for window in windows.try_iter()? {
        let window = window?;
        let tabs = window.getattr("tabs")?;
        for i in 0..tabs.call_method0("count")?.extract::<usize>()? {
            let page = tabs.call_method1("widget", (i,))?;
            if !page.getattr("home")?.is_none() {
                crate::launchpad::render_links(&page, en)?;
            }
        }
    }
    Ok(())
}
