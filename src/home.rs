//! A hidden start tab retains only its draft. Its layout, pixmaps and
//! animation objects are reconstructed when the tab becomes visible.
use pyo3::prelude::*;
#[pyfunction]
pub fn release_home(tab: &Bound<'_, PyAny>) -> PyResult<()> {
    let home = tab.getattr("home")?;
    if home.is_none() {
        return Ok(());
    }
    let search = tab.getattr("search")?;
    tab.setattr("draft", search.call_method0("text")?)?;
    tab.setattr("caret", search.call_method0("cursorPosition")?)?;
    home.call_method0("hide")?;
    tab.getattr("stack")?
        .call_method1("removeWidget", (&home,))?;
    home.call_method0("deleteLater")?;
    for field in ["home", "search", "links", "logo"] {
        tab.setattr(field, tab.py().None())?;
    }
    Ok(())
}
#[pyfunction]
pub fn build_home(
    tab: &Bound<'_, PyAny>,
    search_type: &Bound<'_, PyAny>,
    home_type: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    let py = tab.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let center = qt.getattr("AlignCenter")?;
    let home = home_type.call1((tab,))?;
    home.call_method1("setObjectName", ("home",))?;
    tab.setattr("home", &home)?;
    tab.getattr("stack")?.call_method1("addWidget", (&home,))?;
    let column = widgets.getattr("QVBoxLayout")?.call1((&home,))?;
    column.call_method1("setContentsMargins", (26, 12, 26, 12))?;
    column.call_method1("addStretch", (3,))?;
    let label = widgets.getattr("QLabel")?;
    let mark = label.call0()?;
    let app = widgets.getattr("QApplication")?;
    let icon = app
        .call_method0("windowIcon")?
        .call_method1("pixmap", (64, 64))?;
    mark.call_method1("setPixmap", (icon,))?;
    mark.call_method1("setAlignment", (&center,))?;
    column.call_method1("addWidget", (mark,))?;
    column.call_method1("addSpacing", (6,))?;
    let logo = label.call0()?;
    logo.call_method1("setAlignment", (&center,))?;
    tab.setattr("logo", &logo)?;
    column.call_method1("addWidget", (logo,))?;
    column.call_method1("addSpacing", (24,))?;
    let search = search_type.call0()?;
    search.call_method1("setObjectName", ("search",))?;
    search.call_method1("setMaximumWidth", (650,))?;
    search.call_method1("setMinimumWidth", (280,))?;
    search.call_method1("setClearButtonEnabled", (true,))?;
    if tab.hasattr("draft")? {
        search.call_method1("setText", (tab.getattr("draft")?,))?;
        search.call_method1("setCursorPosition", (tab.getattr("caret")?,))?;
        tab.delattr("draft")?;
    }
    search
        .getattr("returnPressed")?
        .call_method1("connect", (tab.getattr("submit")?,))?;
    tab.setattr("search", &search)?;
    let row = widgets.getattr("QHBoxLayout")?.call0()?;
    row.call_method1("addStretch", (1,))?;
    row.call_method1("addWidget", (search, 8))?;
    row.call_method1("addStretch", (1,))?;
    column.call_method1("addLayout", (row,))?;
    column.call_method1("addSpacing", (20,))?;
    let shortcuts = widgets.getattr("QWidget")?.call0()?;
    let grid = widgets.getattr("QGridLayout")?.call1((&shortcuts,))?;
    grid.call_method1("setSpacing", (12,))?;
    tab.setattr("links", grid)?;
    column.call_method1("addWidget", (shortcuts, 0, qt.getattr("AlignHCenter")?))?;
    let browser = tab.getattr("browser")?;
    if browser
        .getattr("data")?
        .getattr("has_session")?
        .is_truthy()?
    {
        let text = if en {
            "Restore session"
        } else {
            "Открыть прошлый сеанс"
        };
        let restore = widgets.getattr("QPushButton")?.call1((text,))?;
        restore
            .getattr("clicked")?
            .call_method1("connect", (tab.getattr("restore_session")?,))?;
        column.call_method1("addWidget", (restore, 0, center))?;
    }
    column.call_method1("addStretch", (5,))?;
    tab.call_method1("configure", (browser,))?;
    Ok(())
}
