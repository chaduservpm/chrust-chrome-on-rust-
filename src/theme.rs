use pyo3::prelude::*;
#[pyfunction]
pub fn theme(dark: bool) -> String {
    let (bg, fg, field, chrome, hover, accent, line, surface, halo, muted, active) = if dark {
        (
            "#101322", "#f2f5ff", "#232940", "#141827", "#303959", "#aabaff", "#343c5c", "#1e2439",
            "#343267", "#abb5d5", "#323869",
        )
    } else {
        (
            "#ffffff", "#1c2341", "#edf1fa", "#f6f8fe", "#e2e8ff", "#4758dc", "#d9e0f3", "#ffffff",
            "#d9e3ff", "#58658c", "#e4e9ff",
        )
    };
    let (sheen, glass, rim, edge, highlight, tint) = if dark {
        (
            "rgba(166,189,255,56)",
            "rgba(35,45,79,192)",
            "rgba(214,231,255,118)",
            "rgba(182,204,255,43)",
            "#424974",
            "#222945",
        )
    } else {
        (
            "rgba(255,255,255,246)",
            "rgba(255,255,255,135)",
            "rgba(255,255,255,254)",
            "rgba(99,125,179,62)",
            "#ffffff",
            "#e5ebfc",
        )
    };
    let lens = format!(
        "qlineargradient(x1:0,y1:0,x2:0.14,y2:1,stop:0 {sheen},stop:0.52 {glass},stop:1 {sheen})"
    );
    let chrome_field = if dark { "#20263c" } else { "#ffffff" };
    format!(
        r##"
    QComboBox::drop-down {{border:0;width:36px}}
    QComboBox::down-arrow {{image:url(assets/arrow.svg);width:16px;height:16px}}
    QTabBar::close-button {{image:url(assets/close.svg);width:16px;height:16px}}
    QTabBar::close-button:hover {{background:{hover};border-radius:8px}}
    QMainWindow, QDialog, QWidget#home, QMenu, QAbstractItemView, QDockWidget {{
        background:{bg}; color:{fg}; font-size:14px; }}

    QWidget#networkError {{background:{bg};}} QLabel#errorTitle {{color:{fg};font-size:24px;font-weight:600;}}
    QLabel, QCheckBox, QGroupBox {{ color:{fg}; font-size:14px; }}
    QToolBar QPushButton#vpnChip {{background:{field};font-size:12px;font-weight:600;color:{accent};padding:0 6px;border-radius:16px}}
    QToolBar QPushButton#vpnChip:hover {{background:{hover}}}
    QPushButton#primary:hover {{background:#6774ff}}
    QPushButton#primary:pressed {{background:#414bd6}}
    QComboBox QAbstractItemView {{selection-background-color:{hover}; selection-color:{fg};padding:6px}}
    QToolBar#findBar {{spacing:6px;padding:5px 14px;background:{chrome};border-top:1px solid {line};}}
    QToolBar#findBar QPushButton {{color:{accent};border-radius:11px;font-size:18px;}}
    QLabel#findCount,QLabel#downloadStatus {{color:{accent};font-size:13px;font-weight:600;padding:4px 10px;}}
    QDockWidget::title {{background:{chrome};color:{fg};padding:10px 14px;}}
    QStatusBar {{background:{chrome};color:{muted};font-size:13px;}}
    QToolBar#strip {{padding:4px 12px 0 12px}}
    QToolBar QLineEdit {{background:{chrome_field};margin:0 5px;border:1px solid {line};border-radius:18px;padding:8px 16px}}
    QToolBar QLineEdit:focus {{border-color:{accent}}}
    #strip QTabBar::tab {{padding:8px 15px; min-width:140px; margin-right:4px;border-radius:12px; font-size:13px}}
    #strip QTabBar::tab:selected {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {active},stop:1 {chrome_field});border:1px solid {line};border-bottom:2px solid {accent};}}

    QToolBar {{background:{chrome};border:0;spacing:2px;padding:7px 12px}}
    #strip, #strip QTabBar {{background:{chrome};}}
    QTabBar::tab {{background:transparent; color:{fg}; padding:9px 13px;
        min-width:115px; max-width:205px; border-top-left-radius:13px; border-top-right-radius:13px}}
    QTabBar::tab:hover {{background:{hover}}}
    QTabBar::tab:selected {{background:{bg}}}
    QTabWidget::pane {{border:0}}
    QPushButton {{background:{field}; color:{fg}; border:0; border-radius:15px; padding:7px 14px; font-size:14px}}
    QToolBar QPushButton, #strip QPushButton {{background:transparent; font-size:21px; padding:0 4px; min-width:26px; min-height:34px}}
    QPushButton:hover, QToolBar QPushButton:hover, #strip QPushButton:hover, QMenu::item:selected {{background:{hover}}}
    QPushButton:disabled {{color:#8f969e}}
    QPushButton::menu-indicator {{image:none}}
    QLineEdit, QComboBox, QSpinBox {{background:{field}; color:{fg}; padding:7px 14px;
        border:2px solid transparent; border-radius:17px; font-size:14px}}
    QLineEdit:focus {{border-color:{accent}; background:{bg}}}
    QLineEdit#search {{background:{surface};border:2px solid {line}; border-radius:26px; padding:14px 22px; font-size:16px}}
    QLineEdit#search:focus {{border-color:{accent}}}
    QMenu::item {{padding:8px 24px}}
    QPushButton#primary {{background:#505ded; color:white; padding:10px 24px}}
    
    QDialog#settings {{background:{chrome};}}
    QWidget#settingsPage {{background:{surface}; border:1px solid {line};border-radius:20px;}}
    QLabel#heading {{font-size:23px;font-weight:600;padding:0 0 12px;}}
    QLabel#hint {{color:{muted};font-size:13px;padding:4px 0;}}
    QLabel#wordmark {{font-size:23px;font-weight:600; padding-left:10px;}}
    QListWidget#rail {{background:transparent;border:0;outline:0;font-size:15px;}}
    QListWidget#rail::item {{height:46px;padding-left:14px;border-radius:13px;margin:3px 0;color:{muted};}}
    QListWidget#rail::item:hover {{background:{hover};color:{fg};}}
    QListWidget#rail::item:selected {{background:{active};color:{accent};font-weight:600;}}
    QPushButton#primary {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4966eb,stop:1 #774be5);border-radius:16px;}}
    QPushButton#primary:hover {{background:#6870ff;}}
    QLineEdit#search {{padding:15px 26px;border-radius:28px;}}
    QLineEdit#search:focus {{border:2px solid {accent};background:{chrome_field};}}
    QComboBox#location {{padding:13px 20px;font-size:15px;font-weight:600;background:{field};border:1px solid {line};border-radius:16px;}}
    QLabel#vpnState {{font-size:22px;font-weight:600;color:{fg};}}
    QLabel#latency {{background:{active};color:{accent};border-radius:11px;padding:5px 12px;font-size:13px;font-weight:600;}}
    QPushButton#utility {{color:{accent};background:{field};border:1px solid {line};border-radius:13px;padding:9px 10px;font-size:13px;}}
    QPushButton#utility:hover {{background:{hover};border-color:{accent};}}
    QPushButton#utility:disabled {{color:{muted};}}
    QPushButton#primary {{color:white;font-size:14px;font-weight:600;padding:10px 18px;}}
    QToolBar QPushButton#vpnChip {{border:1px solid {line};padding:0 10px;}}
    QLineEdit#search:hover {{border-color:{accent};}}
    QMenu::item:selected {{border-radius:9px;background:{active};}}
    QLabel#vpnHelp {{color:{muted};font-size:13px;}}
    QLabel#floatingTab {{background:#555beb;color:white;font-size:13px;padding:0 12px;border-radius:12px;}}
    #strip QTabBar::tab:selected {{border:1px solid {line};background:{chrome_field};}}
    QMenu {{padding:6px;border:1px solid {line};border-radius:12px;}}
    QMenu::item {{border-radius:9px;padding:9px 18px;}}
    QMenu::separator {{height:1px;background:{line};margin:5px 10px;}}
    QToolButton#siteTile, QToolButton#addSite {{background:{surface};color:{fg};font-size:13px;border:1px solid {line};border-radius:19px;padding:5px;}}
    QToolButton#addSite {{background:transparent;color:{accent};border:1px dashed {accent};}}
    QToolButton#siteTile:hover,QToolButton#addSite:hover {{background:{hover};border:1px solid {accent};}}
    QToolButton#siteTile:pressed,QToolButton#addSite:pressed {{background:{active};}}
    #strip QPushButton#findTab {{background:{field};border:1px solid {line};border-radius:14px;color:{accent};font-size:18px;padding:0 4px;}}
    #strip QPushButton#findTab:hover {{background:{active};border-color:{accent};}}
    QDialog#switcher, QDialog#vault {{background:{chrome};}}
    QProgressBar#loadTrack {{background:transparent;border:0;}}
    QProgressBar#loadTrack::chunk {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #7961fd,stop:0.65 #5086ff,stop:1 #31d9d3);border-radius:1px;}}
    QLabel#counter {{background:{active};color:{accent};border-radius:12px;padding:5px 12px;font-size:13px;font-weight:600;}}
    QDialog#vault QLineEdit#filter {{background:{surface};padding:12px 18px;font-size:16px;border:1px solid {line};border-radius:17px;}}
    QDialog#vault QLineEdit#filter:focus {{border:1px solid {accent};}}
    QPushButton#danger:enabled:hover {{background:#9e3046;color:white;}}
    QPushButton:focus, QToolButton:focus {{border:1px solid {accent};}}
    QMenu {{background:{surface};border:1px solid {line};padding:6px;}}
    QMenu::item {{border-radius:8px;padding:9px 24px;}}
    QMenu::separator {{height:1px;background:{line};margin:5px 8px;}}
    QToolTip {{background:{surface};color:{fg};border:1px solid {line};padding:6px;}}
    #switcher QLineEdit {{background:{surface};border-radius:17px;font-size:16px;padding:12px 17px;border:1px solid {line};}}
    #switcher QLineEdit:focus {{border:1px solid {accent};}}
    QListWidget#matches {{outline:0;border:0;background:transparent;font-size:14px;}}
    QListWidget#matches::item {{background:{surface};color:{fg};padding:12px 16px;margin:3px 0;border-radius:12px;border:1px solid {line};}}
    QListWidget#matches::item:hover {{background:{hover};}}
    QListWidget#matches::item:selected {{background:{active};color:{accent};border-color:{accent};}}
    #strip QTabBar::tab:selected {{color:{fg};background:{chrome_field};border:1px solid {line};border-bottom:2px solid {accent};}}
    QToolBar QLineEdit:focus {{border:1px solid {accent};background:{surface};}}
    QLineEdit#search {{background:{surface};padding:15px 26px;border-radius:28px;border:2px solid {line};}}
    QLineEdit#search:focus {{border:2px solid {accent};}}
    QLineEdit#search:hover {{border-color:{accent};}}
    QLabel#screenHint {{background:rgba(14,19,37,220);border:1px solid rgba(255,255,255,65);border-radius:18px;color:white;font-size:14px;padding:10px 19px;}}
    QToolBar#strip {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {tint},stop:.53 {chrome},stop:1 {tint});}}
    #strip QTabBar {{background:transparent;}}
    #strip QTabBar::tab:selected, QListWidget#rail::item:selected {{
        background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {highlight},stop:1 {tint});
        border:1px solid {edge};border-top-color:{rim};border-bottom-color:{accent};}}
    QToolBar QLineEdit, QToolBar QPushButton#vpnChip, #strip QPushButton#findTab, QPushButton#utility {{
        background:{lens};border:1px solid {edge};border-top-color:{rim};}}
    QToolBar QLineEdit:focus {{border:1px solid {accent};background:{surface};}}
    QToolBar QPushButton#vpnChip:hover,#strip QPushButton#findTab:hover,QPushButton#utility:hover {{background:{hover};border-color:{accent};}}
    QLineEdit#search {{background:{lens};border:1px solid {edge};border-top-color:{rim};border-left-color:{rim};padding:16px 27px;border-radius:28px;}}
    QLineEdit#search:hover {{border-color:{accent};}}
    QLineEdit#search:focus {{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {surface},stop:1 {tint});border:1px solid {accent};}}
    QToolButton#siteTile,QToolButton#addSite {{background:{lens};border:1px solid {edge};border-top-color:{rim};border-left-color:{rim};border-radius:21px;}}
    QToolButton#siteTile:hover,QToolButton#addSite:hover {{background:{sheen};border-color:{accent};}}
    QToolButton#siteTile:pressed,QToolButton#addSite:pressed {{background:{active};}}
    QDialog#settings,QDialog#switcher,QDialog#vault {{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {tint},stop:.56 {chrome},stop:1 {halo});}}
    QWidget#settingsPage,QListWidget#matches::item {{background:{lens};border:1px solid {edge};border-top-color:{rim};}}
    QListWidget#matches::item:hover {{background:{hover};}}
    QListWidget#matches::item:selected {{background:{active};border-color:{accent};}}
    "##
    )
}

/// Render only the nine toolbar variants needed for the current palette.
/// QIcon shares its pixmap data between the cache and the widgets.
fn vector(name: &str, dark: bool, highlight: bool) -> Option<String> {
    let d = match name {
        "back" => "M20 12H4 M11 5l-7 7 7 7",
        "forward" => "M4 12h16 M13 5l7 7-7 7",
        "reload" => "M20 10a8 8 0 1 0-1 7 M20 4v6h-6",
        "new" => "M5 12h14 M12 5v14",
        "save" => "M12 3v12 M6 10l6 6 6-6 M4 17v3h16v-3",
        "menu" => "M12 5h.1 M12 12h.1 M12 19h.1",
        "settings" => {
            "M3 7h3m5 0h10 M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0"
        }
        "star" => "M12 3l2.9 5.9 6.5 1-4.7 4.5 1.1 6.4-5.8-3-5.8 3 1.1-6.4-4.7-4.5 6.5-1Z",
        _ => return None,
    };
    let color = match (dark, highlight) {
        (true, true) => "#a9b5ff",
        (false, true) => "#4857d6",
        (true, false) => "#d5dbee",
        (false, false) => "#414d69",
    };
    let fill = if highlight && name == "star" {
        color
    } else {
        "none"
    };
    let width = if name == "menu" { 3.6 } else { 1.9 };
    Some(format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24"><path stroke="{color}" stroke-width="{width}" fill="{fill}" stroke-linecap="round" stroke-linejoin="round" d="{d}"/></svg>"#
    ))
}
#[pyfunction]
pub fn paint_toolbar(window: &Bound<'_, PyAny>, english: bool) -> PyResult<()> {
    let py = window.py();
    let gui = py.import("PySide6.QtGui")?;
    let network = window.getattr("network")?;
    let dark = network.getattr("dark")?.is_truthy()?;
    let icon = |name: &str, active: bool| -> PyResult<_> {
        let xml = vector(name, dark, active)
            .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("Unknown icon"))?;
        let image = gui.getattr("QPixmap")?.call0()?;
        image.call_method1(
            "loadFromData",
            (pyo3::types::PyBytes::new(py, xml.as_bytes()), "SVG"),
        )?;
        gui.getattr("QIcon")?.call1((image,))
    };
    for (field, key) in [
        ("back", "back"),
        ("forward", "forward"),
        ("reload", "reload"),
        ("new", "new"),
        ("download_button", "save"),
        ("more", "menu"),
    ] {
        window
            .getattr(field)?
            .call_method1("setIcon", (icon(key, false)?,))?;
    }
    let settings = window.getattr("button")?;
    settings.call_method1("setText", ("",))?;
    settings.call_method1(
        "setIcon",
        (icon("settings", network.getattr("active")?.is_truthy()?)?,),
    )?;
    window.setattr("plain_star", icon("star", false)?)?;
    window.setattr("marked_star", icon("star", true)?)?;
    let provider = network.getattr("engine_name")?.extract::<String>()?;
    let prompt = if english {
        format!("Search {provider} or type an address")
    } else {
        format!("Поиск в {provider} или адрес сайта")
    };
    window.setattr("provider", provider)?;
    window
        .getattr("address")?
        .call_method1("setPlaceholderText", (prompt,))?;
    refresh_star(window)
}
#[pyfunction]
pub fn refresh_star(window: &Bound<'_, PyAny>) -> PyResult<()> {
    let page = window.getattr("tabs")?.call_method0("currentWidget")?;
    let button = window.getattr("star")?;
    let mut enabled = false;
    let mut marked = false;
    if !page.is_none() {
        let url = page.call_method0("url")?;
        enabled = matches!(
            url.call_method0("scheme")?.extract::<String>()?.as_str(),
            "http" | "https"
        );
        if enabled {
            marked = window
                .getattr("data")?
                .call_method1("marked", (url.call_method0("toString")?,))?
                .is_truthy()?;
        }
    }
    button.call_method1("setEnabled", (enabled,))?;
    let field = if marked { "marked_star" } else { "plain_star" };
    button.call_method1("setIcon", (window.getattr(field)?,))?;
    Ok(())
}
#[test]
fn bookmark_fill_follows_state() {
    assert!(
        vector("star", true, true)
            .unwrap()
            .contains("fill=\"#a9b5ff\"")
    );
    assert!(
        vector("star", true, false)
            .unwrap()
            .contains("fill=\"none\"")
    );
    assert!(vector("invalid", false, false).is_none());
}
