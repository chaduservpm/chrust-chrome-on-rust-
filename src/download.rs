use pyo3::prelude::*;

#[pyfunction]
pub fn filename(s: &str) -> String {
    let base = s.rsplit(['/', '\\']).next().unwrap_or("");
    let clean: String = base
        .chars()
        .filter(|c| {
            !c.is_control() && !matches!(*c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
        })
        .collect();
    let name = clean.trim().trim_start_matches('.');
    if name.is_empty() || name.len() > 240 {
        "download".into()
    } else {
        name.into()
    }
}

#[pyfunction]
pub fn progress(received: i64, total: i64) -> String {
    let bytes = received.max(0);
    if total <= 0 {
        return format!("{bytes} Б");
    }
    format!(
        "{}% · {bytes} / {total} Б",
        (bytes as i128 * 100 / total as i128).min(100)
    )
}

#[test]
fn names() {
    assert_eq!(filename("../.folder/данные.csv"), "данные.csv");
    assert_eq!(filename(".."), "download");
    assert_eq!(filename("x\u{202e}test"), "xtest");
}
#[test]
fn sizes() {
    assert_eq!(progress(5, -1), "5 Б");
    assert_eq!(progress(5, 10), "50% · 5 / 10 Б");
}

/// Build the dock contents only when the user requests them. A browser
/// window which never downloads doesn't need a scroll area or viewport.
#[pyfunction]
pub fn ensure_downloads(dock: &Bound<'_, PyAny>, english: bool) -> PyResult<()> {
    if dock.hasattr("rows")? {
        return Ok(());
    }
    let widgets = dock.py().import("PySide6.QtWidgets")?;
    let scroll = widgets.getattr("QScrollArea")?.call0()?;
    scroll.call_method1("setWidgetResizable", (true,))?;
    let body = widgets.getattr("QWidget")?.call0()?;
    let rows = widgets.getattr("QVBoxLayout")?.call1((&body,))?;
    rows.call_method1("setContentsMargins", (14, 8, 14, 8))?;
    rows.call_method1("setSpacing", (8,))?;
    let empty = widgets.getattr("QLabel")?.call1((if english {
        "No downloads yet"
    } else {
        "Загрузок пока нет"
    },))?;
    rows.call_method1("addWidget", (&empty,))?;
    rows.call_method0("addStretch")?;
    scroll.call_method1("setWidget", (body,))?;
    dock.call_method1("setWidget", (scroll,))?;
    dock.setattr("rows", rows)?;
    dock.setattr("empty", empty)?;
    Ok(())
}

#[pyfunction]
pub fn download_row<'py>(
    dock: &Bound<'py, PyAny>,
    job: &Bound<'py, PyAny>,
    name: &str,
    path: &str,
    english: bool,
) -> PyResult<(Bound<'py, PyAny>, Bound<'py, PyAny>)> {
    ensure_downloads(dock, english)?;
    let py = dock.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let row = widgets.getattr("QHBoxLayout")?.call0()?;
    let label = widgets.getattr("QLabel")?.call0()?;
    label.call_method1("setTextFormat", (qt.getattr("PlainText")?,))?;
    label.call_method1("setText", (name,))?;
    label.call_method1("setToolTip", (path,))?;
    label.call_method1(
        "setTextInteractionFlags",
        (qt.getattr("TextSelectableByMouse")?,),
    )?;
    let state = widgets.getattr("QLabel")?.call0()?;
    state.call_method1("setTextFormat", (qt.getattr("PlainText")?,))?;
    state.call_method1("setObjectName", ("downloadStatus",))?;
    let cancel = widgets.getattr("QPushButton")?.call1((if english {
        "Cancel"
    } else {
        "Отменить"
    },))?;
    cancel
        .getattr("clicked")?
        .call_method1("connect", (job.getattr("cancel")?,))?;
    row.call_method1("addWidget", (label, 1))?;
    row.call_method1("addWidget", (&state,))?;
    row.call_method1("addWidget", (&cancel,))?;
    dock.getattr("rows")?
        .call_method1("insertLayout", (0, row))?;
    dock.getattr("empty")?.call_method0("hide")?;
    dock.call_method0("show")?;
    Ok((state, cancel))
}

fn units(bytes: i64, en: bool) -> String {
    let bytes = bytes.max(0);
    let labels = if en {
        ["B", "KiB", "MiB", "GiB"]
    } else {
        ["Б", "КиБ", "МиБ", "ГиБ"]
    };
    let mut value = bytes as f64;
    let mut index = 0;
    while value >= 1024.0 && index < 3 {
        value /= 1024.0;
        index += 1;
    }
    if index == 0 {
        format!("{bytes} {}", labels[0])
    } else {
        format!("{value:.1} {}", labels[index])
    }
}

#[pyfunction]
pub fn update_download(
    job: &Bound<'_, PyAny>,
    label: &Bound<'_, PyAny>,
    cancel: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<bool> {
    let state = job
        .call_method0("state")?
        .getattr("name")?
        .extract::<String>()?;
    let mut finished = true;
    let text = match state.as_str() {
        "DownloadCompleted" => (if en { "Done" } else { "Готово" }).to_owned(),
        "DownloadCancelled" => (if en { "Cancelled" } else { "Отменено" }).to_owned(),
        "DownloadInterrupted" => {
            let reason = job
                .call_method0("interruptReasonString")?
                .extract::<String>()?;
            format!("{} · {reason}", if en { "Error" } else { "Ошибка" })
        }
        _ => {
            finished = false;
            let current = job.call_method0("receivedBytes")?.extract::<i64>()?;
            let total = job.call_method0("totalBytes")?.extract::<i64>()?;
            if total > 0 {
                let percent = (current.max(0) as i128 * 100 / total as i128).min(100);
                format!("{percent}%   {} / {}", units(current, en), units(total, en))
            } else {
                units(current, en)
            }
        }
    };
    if finished {
        cancel.call_method0("hide")?;
    }
    if label.call_method0("text")?.extract::<String>()? != text {
        label.call_method1("setText", (text,))?;
    }
    Ok(finished)
}
