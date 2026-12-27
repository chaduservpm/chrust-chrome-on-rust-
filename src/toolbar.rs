use pyo3::prelude::*;
struct Toolbar<'py> {
    window: Bound<'py, PyAny>,
    widgets: Bound<'py, PyModule>,
    gui: Bound<'py, PyModule>,
    bar: Bound<'py, PyAny>,
    english: bool,
}
impl<'py> Toolbar<'py> {
    fn text<'a>(&self, ru: &'a str, en: &'a str) -> &'a str {
        if self.english { en } else { ru }
    }
    fn command(&self, name: &str) -> PyResult<Bound<'py, PyAny>> {
        self.window.call_method1("callback", (name,))
    }
    fn button(&self, key: &str, hint: &str) -> PyResult<Bound<'py, PyAny>> {
        let button = self.widgets.getattr("QPushButton")?.call0()?;
        self.window.setattr(key, &button)?;
        button.call_method1("setToolTip", (hint,))?;
        Ok(button)
    }
    fn shortcut(&self, key: &str, callback: Bound<'py, PyAny>) -> PyResult<()> {
        let sequence = self.gui.getattr("QKeySequence")?.call1((key,))?;
        let shortcut = self
            .gui
            .getattr("QShortcut")?
            .call1((sequence, &self.window))?;
        shortcut
            .getattr("activated")?
            .call_method1("connect", (callback,))?;
        Ok(())
    }
    fn navigation(&self, strip: &Bound<'py, PyAny>) -> PyResult<()> {
        for (command, key, ru, en) in [
            ("back", "Alt+Left", "Назад", "Back"),
            ("forward", "Alt+Right", "Вперёд", "Forward"),
            ("reload", "Ctrl+R", "Обновить", "Reload"),
            ("new", "Ctrl+T", "Новая вкладка", "New tab"),
        ] {
            let hint = format!("{} ({key})", self.text(ru, en));
            let btn = self.button(command, &hint)?;
            let sequence = self.gui.getattr("QKeySequence")?.call1((key,))?;
            btn.call_method1("setShortcut", (sequence,))?;
            btn.getattr("clicked")?
                .call_method1("connect", (self.command(command)?,))?;
            if command == "new" {
                strip.call_method1("addWidget", (btn,))?;
                strip.call_method0("addStretch")?;
            } else {
                self.bar.call_method1("addWidget", (btn,))?;
            }
        }
        let address = self.widgets.getattr("QLineEdit")?.call0()?;
        address
            .getattr("returnPressed")?
            .call_method1("connect", (self.command("go")?,))?;
        self.window.setattr("address", &address)?;
        self.bar.call_method1("addWidget", (address,))?;
        for n in 1..=9 {
            self.shortcut(&format!("Ctrl+{n}"), self.command(&n.to_string())?)?;
        }
        for (keys, cmd) in [
            ("Ctrl+L", "focus"),
            ("Ctrl+W", "close"),
            ("Ctrl+Shift+T", "reopen"),
            ("Ctrl+PgDown", "next"),
            ("Ctrl+PgUp", "previous"),
            ("Alt+D", "focus"),
        ] {
            self.shortcut(keys, self.command(cmd)?)?;
        }
        Ok(())
    }
    fn library(&self, downloads: &Bound<'py, PyAny>) -> PyResult<()> {
        let star = self.button(
            "star",
            self.text(
                "Добавить или убрать закладку (Ctrl+D)",
                "Toggle bookmark (Ctrl+D)",
            ),
        )?;
        let bookmark = self.window.getattr("bookmark")?;
        star.getattr("clicked")?
            .call_method1("connect", (&bookmark,))?;
        self.shortcut("Ctrl+D", bookmark)?;
        self.bar.call_method1("addWidget", (star,))?;
        let panel = downloads.call1((&self.window,))?;
        self.window.setattr("downloads", &panel)?;
        let download = self.button(
            "download_button",
            self.text("Загрузки (Ctrl+J)", "Downloads (Ctrl+J)"),
        )?;
        download
            .getattr("clicked")?
            .call_method1("connect", (panel.getattr("toggle")?,))?;
        self.bar.call_method1("addWidget", (download,))?;
        let settings = &self.window;
        for name in ["vpn_button", "button"] {
            self.bar
                .call_method1("addWidget", (settings.getattr(name)?,))?;
        }
        let library = self.widgets.getattr("QMenu")?.call1((&self.window,))?;
        self.window.setattr("library", &library)?;
        library
            .getattr("aboutToShow")?
            .call_method1("connect", (self.window.getattr("populate")?,))?;
        let more = self.button(
            "more",
            self.text("Закладки, история и вкладки", "Bookmarks, history and tabs"),
        )?;
        more.call_method1("setMenu", (library,))?;
        self.shortcut("Ctrl+H", more.getattr("showMenu")?)?;
        self.bar.call_method1("addWidget", (more,))?;
        Ok(())
    }
}

#[pyfunction]
pub fn build_toolbar(
    window: &Bound<'_, PyAny>,
    strip: &Bound<'_, PyAny>,
    downloads: &Bound<'_, PyAny>,
    english: bool,
) -> PyResult<()> {
    let py = window.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let gui = py.import("PySide6.QtGui")?;
    let bar = widgets.getattr("QToolBar")?.call0()?;
    bar.call_method1("setMovable", (false,))?;
    window.call_method1("addToolBar", (&bar,))?;
    let tools = Toolbar {
        window: window.clone(),
        bar,
        widgets,
        gui,
        english,
    };
    tools.navigation(strip)?;
    tools.library(downloads)?;
    let tabs = window.getattr("tabs")?;
    for handler in ["selection", "refresh"] {
        tabs.getattr("currentChanged")?
            .call_method1("connect", (window.getattr(handler)?,))?;
    }
    Ok(())
}
