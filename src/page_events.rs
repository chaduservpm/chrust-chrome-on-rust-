//! Connect to the page itself so that callbacks follow a tab between windows.
//! Do not retain the original owner in closures.
use pyo3::prelude::*;
type Obj<'a> = Bound<'a, PyAny>;
#[pyfunction]
pub fn bind_page(tab: &Obj) -> PyResult<()> {
    for (signal, slot) in [
        ("iconChanged", "update_icon"),
        ("titleChanged", "update_title"),
        ("urlChanged", "update_address"),
        ("loadFinished", "finish_navigation"),
    ] {
        tab.getattr(signal)?
            .call_method1("connect", (tab.getattr(slot)?,))?;
    }
    Ok(())
}

#[pyfunction]
pub fn page_event(tab: &Obj, kind: &str, value: &Obj) -> PyResult<()> {
    let owner = tab.getattr("browser")?;
    let tabs = owner.getattr("tabs")?;
    let index = tabs.call_method1("indexOf", (tab,))?.extract::<i32>()?;
    if index < 0 {
        return Ok(());
    }
    let bar = owner.getattr("strip")?;
    match kind {
        "icon" => {
            bar.call_method1("setTabIcon", (index, value))?;
        }
        "title" => {
            let text = value.extract::<String>()?;
            let label = if text.trim().is_empty() {
                owner.getattr("new_title")?.extract::<String>()?
            } else {
                text.chars()
                    .filter(|c| !c.is_control())
                    .take(48)
                    .collect::<String>()
                    .replace('&', "&&")
            };
            bar.call_method1("setTabText", (index, label))?;
            let safe = text
                .replace('&', "&amp;")
                .replace('<', "&lt;")
                .replace('>', "&gt;");
            bar.call_method1("setTabToolTip", (index, format!("<qt>{safe}</qt>")))?;
        }
        "finished" | "url" => {
            if kind == "finished" {
                loading_line(tab, 100)?;
                if value.is_truthy()?
                    && owner
                        .getattr("network")?
                        .getattr("values")?
                        .get_item("history")?
                        .is_truthy()?
                {
                    let visit = owner.getattr("data")?.getattr("visit")?;
                    let url = tab.call_method0("url")?.call_method0("toString")?;
                    owner.call_method1("save", (visit, url, tab.call_method0("title")?))?;
                }
            }
            if tabs.call_method0("currentWidget")?.is(tab)
                && !owner
                    .getattr("address")?
                    .call_method0("isModified")?
                    .is_truthy()?
            {
                owner.call_method0("refresh")?;
            }
        }
        _ => {}
    }
    Ok(())
}

/// Only allocate a progress widget on a live web page. Release it and its
/// child animation as soon as the load completes or is interrupted.
#[pyfunction]
pub fn loading_line(tab: &Obj, progress: i32) -> PyResult<()> {
    let py = tab.py();
    let existing = tab
        .getattr("loading_line")
        .ok()
        .filter(|line| !line.is_none());
    if progress >= 100 {
        if let Some(line) = existing {
            line.call_method0("hide")?;
            line.call_method0("deleteLater")?;
            tab.setattr("loading_line", py.None())?;
        }
        return Ok(());
    }
    let line = if let Some(line) = existing {
        line
    } else {
        let widgets = py.import("PySide6.QtWidgets")?;
        let core = py.import("PySide6.QtCore")?;
        let bar = widgets.getattr("QProgressBar")?.call1((tab,))?;
        bar.call_method1(
            "setAttribute",
            (core
                .getattr("Qt")?
                .getattr("WA_TransparentForMouseEvents")?,),
        )?;
        bar.call_method1("setObjectName", ("loadTrack",))?;
        bar.call_method1("setRange", (0, 100))?;
        bar.call_method1("setTextVisible", (false,))?;
        bar.call_method1("setValue", (0,))?;
        if !crate::motion::reduced() {
            let motion = crate::motion::animation(&bar, b"value", 130)?;
            bar.setattr("tween", motion)?;
        }
        tab.setattr("loading_line", &bar)?;
        bar
    };
    line.call_method1("setGeometry", (0, 0, tab.call_method0("width")?, 3))?;
    line.call_method0("show")?;
    line.call_method0("raise_")?;
    let value = progress.clamp(2, 99);
    if line.hasattr("tween")? {
        let motion = line.getattr("tween")?;
        motion.call_method0("stop")?;
        motion.call_method1("setStartValue", (line.call_method0("value")?,))?;
        motion.call_method1("setEndValue", (value,))?;
        motion.call_method0("start")?;
    } else {
        line.call_method1("setValue", (value,))?;
    }
    Ok(())
}

#[pyfunction]
pub fn page_lifecycle(tab: &Obj, state: &Obj, en: bool) -> PyResult<()> {
    let owner = tab.getattr("browser")?;
    let i = owner
        .getattr("tabs")?
        .call_method1("indexOf", (tab,))?
        .extract::<i32>()?;
    if i < 0 {
        return Ok(());
    }
    let asleep = state.getattr("name")?.eq("Discarded")?;
    let color = tab.py().import("PySide6.QtGui")?.getattr("QColor")?;
    let bar = owner.getattr("strip")?;
    let tint = if asleep {
        color.call1(("#8691ac",))?
    } else {
        color.call0()?
    };
    bar.call_method1("setTabTextColor", (i, tint))?;
    if asleep {
        bar.call_method1(
            "setTabToolTip",
            (
                i,
                if en {
                    "Sleeping"
                } else {
                    "Выгружена из памяти"
                },
            ),
        )?;
    } else {
        page_event(tab, "title", &tab.call_method0("title")?)?;
    }
    Ok(())
}
