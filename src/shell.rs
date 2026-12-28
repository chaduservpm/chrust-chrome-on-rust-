use pyo3::prelude::*;

fn connect(
    source: &Bound<'_, PyAny>,
    signal: &str,
    target: &Bound<'_, PyAny>,
    slot: &str,
) -> PyResult<()> {
    source
        .getattr(signal)?
        .call_method1("connect", (target.getattr(slot)?,))?;
    Ok(())
}

#[pyfunction]
pub fn page_control(window: &Bound<'_, PyAny>, command: &str, en: bool) -> PyResult<()> {
    let tab = window.getattr("tabs")?.call_method0("currentWidget")?;
    if tab.is_none() {
        return Ok(());
    }
    let view = tab.getattr("view")?;
    if view.is_none() {
        return Ok(());
    }
    let message = if command == "mute" {
        let page = view.call_method0("page")?;
        let muted = !page.call_method0("isAudioMuted")?.is_truthy()?;
        page.call_method1("setAudioMuted", (muted,))?;
        match (muted, en) {
            (true, true) => "Tab muted",
            (false, true) => "Tab unmuted",
            (true, false) => "Звук вкладки выключен",
            (false, false) => "Звук вкладки включён",
        }
        .to_owned()
    } else {
        let current = view.call_method0("zoomFactor")?.extract::<f64>()?;
        let target = match command {
            "in" => current + 0.1,
            "out" => current - 0.1,
            "reset" => {
                window
                    .getattr("network")?
                    .getattr("zoom")?
                    .extract::<f64>()?
                    / 100.
            }
            _ => return Ok(()),
        }
        .clamp(0.25, 5.);
        view.call_method1("setZoomFactor", (target,))?;
        let label = if en { "Zoom" } else { "Масштаб" };
        format!("{label} · {:.0}%", target * 100.)
    };
    window
        .call_method0("statusBar")?
        .call_method1("showMessage", (message, 1700))?;
    Ok(())
}

fn shortcuts(window: &Bound<'_, PyAny>) -> PyResult<()> {
    let gui = window.py().import("PySide6.QtGui")?;
    for (keys, slot) in [
        ("Ctrl+N", "new_window"),
        ("Ctrl+Shift+L", "fill_password"),
        ("Ctrl+F", "begin_find"),
        ("F3", "find_next"),
        ("Shift+F3", "find_previous"),
        ("Ctrl+Shift+M", "free_memory"),
        ("Ctrl+Shift+A", "find_tab"),
        ("Ctrl+K", "find_tab"),
        ("Ctrl++", "zoom_in"),
        ("Ctrl+=", "zoom_in"),
        ("Ctrl+-", "zoom_out"),
        ("Ctrl+0", "reset_zoom"),
        ("Ctrl+M", "toggle_mute"),
    ] {
        let sequence = gui.getattr("QKeySequence")?.call1((keys,))?;
        let shortcut = gui.getattr("QShortcut")?.call1((sequence, window))?;
        connect(&shortcut, "activated", window, slot)?;
    }
    Ok(())
}

#[pyfunction]
pub fn build_chrome(
    window: &Bound<'_, PyAny>,
    strip_type: &Bound<'_, PyAny>,
    downloads: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    let py = window.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let core = py.import("PySide6.QtCore")?;
    let sweep = core.getattr("QTimer")?.call1((window,))?;
    sweep.call_method1("setInterval", (5000,))?;
    sweep.call_method1(
        "setTimerType",
        (core.getattr("Qt")?.getattr("VeryCoarseTimer")?,),
    )?;
    connect(&sweep, "timeout", window, "conserve")?;
    window.setattr("sweep", sweep)?;
    let title = match (window.getattr("private")?.is_truthy()?, en) {
        (true, true) => "chrust · Private window",
        (true, false) => "chrust · Приватное окно",
        _ => "chrust",
    };
    window.call_method1("setWindowTitle", (title,))?;
    window.call_method1("resize", (1160, 780))?;
    let tabs = widgets.getattr("QTabWidget")?.call0()?;
    window.setattr("tabs", &tabs)?;
    let hidden = tabs.call_method0("tabBar")?;
    hidden.call_method0("hide")?;
    let strip = strip_type.call1((window,))?;
    window.setattr("strip", &strip)?;
    for (method, value) in [
        ("setDrawBase", false),
        ("setExpanding", false),
        ("setUsesScrollButtons", true),
        ("setTabsClosable", true),
        ("setMovable", false),
    ] {
        strip.call_method1(method, (value,))?;
    }
    connect(&strip, "currentChanged", &tabs, "setCurrentIndex")?;
    connect(&strip, "tabCloseRequested", window, "close_tab")?;
    connect(&strip, "tabMoved", &hidden, "moveTab")?;
    connect(&tabs, "currentChanged", &strip, "setCurrentIndex")?;
    connect(&hidden, "tabMoved", window, "after_move")?;
    let top = widgets.getattr("QToolBar")?.call0()?;
    top.call_method1("setMovable", (false,))?;
    top.call_method1("setObjectName", ("strip",))?;
    let wrap = widgets.getattr("QWidget")?.call0()?;
    let layout = widgets.getattr("QHBoxLayout")?.call1((&wrap,))?;
    layout.call_method1("setContentsMargins", (0, 0, 0, 0))?;
    layout.call_method1("setSpacing", (4,))?;
    layout.call_method1("addWidget", (&strip,))?;
    top.call_method1("addWidget", (&wrap,))?;
    let finder = widgets.getattr("QPushButton")?.call1(("⌄",))?;
    finder.call_method1("setObjectName", ("findTab",))?;
    let label = if en {
        "Tabs and commands"
    } else {
        "Вкладки и команды"
    };
    finder.call_method1("setToolTip", (format!("{label}  Ctrl+Shift+A"),))?;
    finder.call_method1("setAccessibleName", (label,))?;
    connect(&finder, "clicked", window, "find_tab")?;
    top.call_method1("addWidget", (&finder,))?;
    window.call_method1("addToolBar", (&top,))?;
    window.call_method0("addToolBarBreak")?;
    window.call_method1("setCentralWidget", (&tabs,))?;
    shortcuts(window)?;
    crate::toolbar::build_toolbar(window, &layout, downloads, en)
}

/// Resolve the tab again after exec: the nested Qt event loop can move or
/// destroy a page while the menu is visible.
#[pyfunction]
pub fn tab_menu(
    strip: &Bound<'_, PyAny>,
    index: i32,
    point: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    let py = strip.py();
    let owner = strip.getattr("owner")?;
    let tabs = owner.getattr("tabs")?;
    let tab = tabs.call_method1("widget", (index,))?;
    if tab.is_none() {
        return Ok(());
    }
    let menu = py
        .import("PySide6.QtWidgets")?
        .getattr("QMenu")?
        .call1((strip,))?;
    let add = |ru: &str, eng: &str| menu.call_method1("addAction", (if en { eng } else { ru },));
    let url = tab.call_method0("url")?;
    let duplicate = add("Дублировать страницу", "Duplicate page")?;
    let allowed = crate::security::address(&url)?.is_some();
    duplicate.call_method1("setEnabled", (allowed,))?;
    let separate = add("Перенести в новое окно", "Move to new window")?;
    separate.call_method1(
        "setEnabled",
        (strip.call_method0("count")?.extract::<usize>()? > 1,),
    )?;
    menu.call_method0("addSeparator")?;
    let mute = add("Отключить звук вкладки", "Mute tab")?;
    let view = tab.getattr("view")?;
    mute.call_method1("setCheckable", (true,))?;
    mute.call_method1("setEnabled", (!view.is_none(),))?;
    if !view.is_none() {
        let muted = view.call_method0("page")?.call_method0("isAudioMuted")?;
        mute.call_method1("setChecked", (muted,))?;
    }
    let keep = add("Не выгружать из памяти", "Keep active")?;
    keep.call_method1("setCheckable", (true,))?;
    keep.call_method1(
        "setChecked",
        (tab.getattr("residency")?.getattr("protected")?,),
    )?;
    menu.call_method0("addSeparator")?;
    let close = add("Закрыть вкладку", "Close tab")?;
    let picked = menu.call_method1("exec", (point,))?;
    if picked.is_none() {
        return Ok(());
    }
    let valid = py.import("shiboken6")?.getattr("isValid")?;
    for widget in [&tabs, &tab, &owner, &menu] {
        if !valid.call1((widget,))?.is_truthy()? {
            return Ok(());
        }
    }
    let actual = tabs.call_method1("indexOf", (&tab,))?.extract::<i32>()?;
    if actual < 0 {
        return Ok(());
    }
    if picked.is(&separate) && tabs.call_method0("count")?.extract::<usize>()? > 1 {
        owner.call_method1("detach", (actual, point))?;
    } else if picked.is(&keep) {
        tab.getattr("residency")?
            .call_method1("keep", (keep.call_method0("isChecked")?,))?;
    } else if picked.is(&duplicate) && allowed {
        owner.call_method1("open_url", (&url,))?;
    } else if picked.is(&mute) && !view.is_none() && view.is(&tab.getattr("view")?) {
        view.call_method0("page")?
            .call_method1("setAudioMuted", (mute.call_method0("isChecked")?,))?;
    } else if picked.is(&close) {
        owner.call_method1("close_tab", (actual,))?;
    }
    menu.call_method0("deleteLater")?;
    Ok(())
}
