use pyo3::{prelude::*, types::PyBytes};
use url::Url;

fn badge(name: &str, link: &str) -> String {
    let host = Url::parse(link)
        .ok()
        .and_then(|u| u.host_str().map(str::to_owned))
        .unwrap_or_default();
    let palette = [
        "#5b61dd", "#0c8278", "#b54778", "#375cba", "#966125", "#6946be",
    ];
    let shade = host.bytes().fold(0usize, |sum, c| {
        sum.wrapping_mul(31).wrapping_add(c as usize)
    }) % palette.len();
    let initial = name
        .chars()
        .find(|c| c.is_alphanumeric())
        .unwrap_or('•')
        .to_uppercase()
        .next()
        .unwrap_or('•');
    let body=match host.as_str(){
        "www.youtube.com"|"youtube.com"=>r##"<rect x="3" y="9" width="42" height="30" rx="9" fill="#ff2647"/><path fill="white" d="M20 17L32 24 20 31Z"/>"##.into(),
        "mail.google.com"=>r##"<path fill="none" stroke="#f05555" stroke-width="6" stroke-linejoin="round" d="M6 39V10L24 24 42 10V39"/>"##.into(),
        "maps.google.com"=>r##"<path fill="#11ae85" d="M24 46Q6 28 6 20a18 18 0 1 1 36 0Q42 28 24 46"/><circle cx="24" cy="20" r="7" fill="white"/>"##.into(),
        "drive.google.com"=>r##"<path stroke="#18b881" stroke-width="9" d="M7 39L24 8"/><path stroke="#ffbf3e" stroke-width="9" d="M24 8L41 39"/><path stroke="#538aff" stroke-width="9" d="M7 39H41"/>"##.into(),
        ""=>r##"<circle cx="24" cy="24" r="22" fill="#6768ee"/><path stroke="white" stroke-width="3" stroke-linecap="round" d="M14 24H34M24 14V34"/>"##.into(),
        _=>format!(r#"<rect x="2" y="2" width="44" height="44" rx="14" fill="{}"/><text x="24" y="33" font-family="Segoe UI" font-size="26" font-weight="bold" text-anchor="middle" fill="white">{initial}</text>"#,palette[shade])
    };
    format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 48 48">{body}</svg>"#
    )
}

#[pyfunction]
pub fn render_links(tab: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    if tab.getattr("home")?.is_none() {
        return Ok(());
    }
    let grid = tab.getattr("links")?;
    while grid.call_method0("count")?.is_truthy()? {
        let old = grid.call_method1("takeAt", (0,))?.call_method0("widget")?;
        old.call_method0("hide")?;
        old.call_method0("deleteLater")?;
    }
    let browser = tab.getattr("browser")?;
    let net = browser.getattr("network")?;
    if !net.getattr("values")?.get_item("shortcuts")?.is_truthy()? {
        return Ok(());
    }
    let py = tab.py();
    let gui = py.import("PySide6.QtGui")?;
    let core = py.import("PySide6.QtCore")?;
    let qt = core.getattr("Qt")?;
    let button = py.import("PySide6.QtWidgets")?.getattr("QToolButton")?;
    let size = core.getattr("QSize")?.call1((28, 28))?;
    let links = net.getattr("quick")?;
    let count = links.len()?;
    for index in 0..=count {
        let add = index == count;
        let (name, url) = if add {
            (
                (if en { "Add site" } else { "Добавить" }).to_owned(),
                String::new(),
            )
        } else {
            let entry = links.get_item(index)?;
            (
                entry.get_item(0)?.extract::<String>()?,
                entry.get_item(1)?.extract::<String>()?,
            )
        };
        let widget = button.call0()?;
        widget.call_method1("setObjectName", (if add { "addSite" } else { "siteTile" },))?;
        widget.call_method1("setFixedSize", (106, 84))?;
        widget.call_method1(
            "setToolButtonStyle",
            (qt.getattr("ToolButtonTextUnderIcon")?,),
        )?;
        widget.call_method1("setCursor", (qt.getattr("PointingHandCursor")?,))?;
        let label = widget
            .call_method0("fontMetrics")?
            .call_method1("elidedText", (&name, qt.getattr("ElideRight")?, 88))?
            .extract::<String>()?;
        widget.call_method1("setText", (label.replace('&', "&&"),))?;
        widget.call_method1("setAccessibleName", (&name,))?;
        widget.call_method1(
            "setToolTip",
            (if add {
                name.clone()
            } else {
                format!("{name}\n{url}")
            },),
        )?;
        let svg = badge(&name, &url);
        let pix = gui.getattr("QPixmap")?.call0()?;
        pix.call_method1("loadFromData", (PyBytes::new(py, svg.as_bytes()), "SVG"))?;
        widget.call_method1("setIcon", (gui.getattr("QIcon")?.call1((pix,))?,))?;
        widget.call_method1("setIconSize", (&size,))?;
        tab.call_method1("bind_link", (&widget, index, url))?;
        grid.call_method1(
            "addWidget",
            (widget, index / 5, index % 5, qt.getattr("AlignCenter")?),
        )?;
    }
    Ok(())
}

#[pyfunction]
pub fn style_home(tab: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    let browser = tab.getattr("browser")?;
    let net = browser.getattr("network")?;
    let view = tab.getattr("view")?;
    if !view.is_none() {
        let zoom = net.getattr("zoom")?.extract::<f64>()? / 100.0;
        view.call_method1("setZoomFactor", (zoom,))?;
        return Ok(());
    }
    if tab.getattr("home")?.is_none() {
        return Ok(());
    }
    render_links(tab, en)?;
    let dark = net.getattr("dark")?.is_truthy()?;
    let accent = if dark { "#b0a7ff" } else { "#5946cd" };
    let brand = format!(
        r#"<span style="font-size:52px;font-weight:600;letter-spacing:-2px">ch<span style="color:{accent}">rust</span></span>"#
    );
    tab.getattr("logo")?.call_method1("setText", (brand,))?;
    let address = browser.getattr("address")?;
    let search = tab.getattr("search")?;
    search.call_method1(
        "setPlaceholderText",
        (address.call_method0("placeholderText")?,),
    )?;
    let gui = tab.py().import("PySide6.QtGui")?;
    let role = gui.getattr("QPalette")?.getattr("PlaceholderText")?;
    let color = gui
        .getattr("QColor")?
        .call1((if dark { "#b8c2de" } else { "#626e8a" },))?;
    for field in [address, search] {
        let palette = field.call_method0("palette")?;
        palette.call_method1("setColor", (&role, &color))?;
        field.call_method1("setPalette", (palette,))?;
    }
    Ok(())
}
