//! Construct the VPN panel on first use. All controls belong to the
//! settings dialog and share the same session across browser windows.
use pyo3::{prelude::*, types::PyDict};
struct Panel<'py> {
    qt: Bound<'py, PyModule>,
    root: Bound<'py, PyAny>,
    controls: Bound<'py, PyDict>,
    en: bool,
}
impl<'py> Panel<'py> {
    fn text<'a>(&self, ru: &'a str, en: &'a str) -> &'a str {
        if self.en { en } else { ru }
    }
    fn widget(&self, kind: &str, key: &str, style: &str) -> PyResult<Bound<'py, PyAny>> {
        let control = self.qt.getattr(kind)?.call0()?;
        control.call_method1("setObjectName", (style,))?;
        self.controls.set_item(key, &control)?;
        Ok(control)
    }
    fn button(
        &self,
        layout: &Bound<'py, PyAny>,
        key: &str,
        ru: &str,
        en: &str,
        style: &str,
    ) -> PyResult<Bound<'py, PyAny>> {
        let button = self.widget("QPushButton", key, style)?;
        button.call_method1("setText", (self.text(ru, en),))?;
        layout.call_method1("addWidget", (&button,))?;
        Ok(button)
    }
    fn row(&self) -> PyResult<Bound<'py, PyAny>> {
        let row = self.qt.getattr("QHBoxLayout")?.call0()?;
        row.call_method1("setSpacing", (10,))?;
        self.root.call_method1("addLayout", (&row,))?;
        Ok(row)
    }
    fn heading(&self) -> PyResult<()> {
        let center = self
            .qt
            .py()
            .import("PySide6.QtCore")?
            .getattr("Qt")?
            .getattr("AlignCenter")?;
        let title = self.widget("QLabel", "title", "vpnState")?;
        title.call_method1("setText", ("chrust VPN",))?;
        title.call_method1("setAlignment", (&center,))?;
        self.root.call_method1("addWidget", (title,))?;
        let orb = self.widget("QPushButton", "orb", "power")?;
        orb.call_method1("setText", ("⏻",))?;
        orb.call_method1("setFixedSize", (112, 112))?;
        orb.call_method1("setEnabled", (false,))?;
        self.root.call_method1("addWidget", (orb, 0, &center))?;
        let info = self.widget("QLabel", "info", "vpnHelp")?;
        info.call_method1("setAlignment", (&center,))?;
        info.call_method1("setWordWrap", (true,))?;
        info.call_method1(
            "setText",
            (self.text(
                "10 ГБ в месяц на пять стран · Расход в Telegram по команде /traffic",
                "10 GB per month across five countries · Check /traffic in Telegram",
            ),),
        )?;
        self.root.call_method1("addWidget", (info,))?;
        Ok(())
    }
    fn activation(&self) -> PyResult<()> {
        let row = self.row()?;
        self.button(&row, "key", "Войти по ключу", "Use key", "utility")?;
        self.button(&row, "file", "Войти по файлу", "Use file", "utility")?;
        let paste = self.widget("QLineEdit", "paste", "grant")?;
        paste.call_method1("setMaxLength", (16384,))?;
        paste.call_method1(
            "setEchoMode",
            (self.qt.getattr("QLineEdit")?.getattr("Password")?,),
        )?;
        paste.call_method1(
            "setPlaceholderText",
            (self.text("Одноразовый ключ CH3-…", "One-time key CH3-…"),),
        )?;
        paste.call_method1("setClearButtonEnabled", (true,))?;
        self.root.call_method1("addWidget", (paste,))?;
        self.button(
            &self.root,
            "activate",
            "Активировать",
            "Activate",
            "primary",
        )?;
        Ok(())
    }
    fn locations(&self) -> PyResult<()> {
        let choices = self.widget("QComboBox", "choices", "location")?;
        choices.call_method1("setMaxVisibleItems", (8,))?;
        choices.call_method1("setMinimumContentsLength", (12,))?;
        self.root.call_method1("addWidget", (choices,))?;
        self.button(
            &self.root,
            "toggle",
            "Подключить VPN",
            "Connect VPN",
            "primary",
        )?;
        let row = self.row()?;
        self.button(
            &row,
            "refresh",
            "Обновить подписку",
            "Refresh subscription",
            "utility",
        )?;
        self.button(&row, "ping", "Проверить пинг", "Check ping", "utility")?;
        let latency = self.widget("QLabel", "latency", "latency")?;
        row.call_method1("addWidget", (latency,))?;
        Ok(())
    }
}
#[pyfunction]
pub fn vpn_panel(net: &Bound<'_, PyAny>, en: bool) -> PyResult<Py<PyDict>> {
    let py = net.py();
    let qt = py.import("PySide6.QtWidgets")?;
    let tab = qt.getattr("QWidget")?.call0()?;
    net.getattr("sections")?
        .call_method1("addTab", (&tab, "VPN"))?;
    let root = qt.getattr("QVBoxLayout")?.call1((&tab,))?;
    root.call_method1("setSpacing", (10,))?;
    root.call_method1("setContentsMargins", (22, 12, 22, 12))?;
    let panel = Panel {
        qt,
        root,
        controls: PyDict::new(py),
        en,
    };
    panel.controls.set_item("tab", tab)?;
    panel.heading()?;
    panel.locations()?;
    panel.activation()?;
    panel.root.call_method0("addStretch")?;
    Ok(panel.controls.unbind())
}
