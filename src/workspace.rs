use pyo3::prelude::*;

struct FindBar<'py> {
    owner: Bound<'py, PyAny>,
    widgets: Bound<'py, PyModule>,
    toolbar: Bound<'py, PyAny>,
    english: bool,
}
impl<'py> FindBar<'py> {
    fn connect(&self, object: &Bound<'py, PyAny>, signal: &str, handler: &str) -> PyResult<()> {
        object
            .getattr(signal)?
            .call_method1("connect", (self.owner.getattr(handler)?,))?;
        Ok(())
    }
    fn button(&self, text: &str, ru: &str, en: &str, handler: &str) -> PyResult<()> {
        let button = self.widgets.getattr("QPushButton")?.call1((text,))?;
        let label = if self.english { en } else { ru };
        button.call_method1("setToolTip", (label,))?;
        button.call_method1("setAccessibleName", (label,))?;
        button.call_method1("setFixedSize", (34, 34))?;
        self.connect(&button, "clicked", handler)?;
        self.toolbar.call_method1("addWidget", (button,))?;
        Ok(())
    }
    fn build(&self) -> PyResult<()> {
        self.toolbar.call_method1("setObjectName", ("findBar",))?;
        self.toolbar.call_method1("setMovable", (false,))?;
        let field = self.widgets.getattr("QLineEdit")?.call0()?;
        field.call_method1(
            "setPlaceholderText",
            (if self.english {
                "Find on page"
            } else {
                "Найти на странице"
            },),
        )?;
        field.call_method1("setMaxLength", (1024,))?;
        field.call_method1("setClearButtonEnabled", (true,))?;
        self.connect(&field, "textChanged", "search_changed")?;
        self.connect(&field, "returnPressed", "find_next")?;
        self.owner.setattr("find_input", &field)?;
        self.toolbar.call_method1("addWidget", (&field,))?;
        let counter = self.widgets.getattr("QLabel")?.call0()?;
        counter.call_method1("setObjectName", ("findCount",))?;
        self.owner.setattr("find_count", &counter)?;
        self.toolbar.call_method1("addWidget", (counter,))?;
        self.button(
            "↑",
            "Предыдущее · Shift+F3",
            "Previous · Shift+F3",
            "find_previous",
        )?;
        self.button("↓", "Следующее · F3", "Next · F3", "find_next")?;
        self.button("×", "Закрыть · Esc", "Close · Esc", "end_find")?;
        let gui = self.owner.py().import("PySide6.QtGui")?;
        for (key, handler) in [("Esc", "end_find"), ("Shift+Return", "find_previous")] {
            let seq = gui.getattr("QKeySequence")?.call1((key,))?;
            let shortcut = gui.getattr("QShortcut")?.call1((seq, &self.toolbar))?;
            if key == "Shift+Return" {
                let qt = self.owner.py().import("PySide6.QtCore")?.getattr("Qt")?;
                shortcut
                    .call_method1("setContext", (qt.getattr("WidgetWithChildrenShortcut")?,))?;
            }
            self.connect(&shortcut, "activated", handler)?;
        }
        self.owner.call_method0("addToolBarBreak")?;
        self.owner.call_method1("addToolBar", (&self.toolbar,))?;
        self.owner.setattr("find_bar", &self.toolbar)?;
        Ok(())
    }
}

#[pyfunction]
pub fn show_find(owner: &Bound<'_, PyAny>, english: bool) -> PyResult<()> {
    let tab = owner.getattr("tabs")?.call_method0("currentWidget")?;
    if tab.is_none() {
        return Ok(());
    }
    if tab.getattr("view")?.is_none() {
        if !tab.getattr("home")?.is_none() {
            let search = tab.getattr("search")?;
            search.call_method0("setFocus")?;
            search.call_method0("selectAll")?;
        }
        return Ok(());
    }
    if !owner.hasattr("find_bar")? {
        let widgets = owner.py().import("PySide6.QtWidgets")?;
        let toolbar = widgets.getattr("QToolBar")?.call1((owner,))?;
        FindBar {
            owner: owner.clone(),
            widgets,
            toolbar,
            english,
        }
        .build()?;
    }
    owner.getattr("find_bar")?.call_method0("show")?;
    let field = owner.getattr("find_input")?;
    field.call_method0("setFocus")?;
    field.call_method0("selectAll")?;
    Ok(())
}

#[pyfunction]
pub fn refresh_navigation(owner: &Bound<'_, PyAny>) -> PyResult<()> {
    let page = owner.getattr("tabs")?.call_method0("currentWidget")?;
    if page.is_none() {
        return Ok(());
    }
    let address = owner.getattr("address")?;
    if !(address.call_method0("hasFocus")?.is_truthy()?
        && address.call_method0("isModified")?.is_truthy()?)
    {
        let location = page.call_method0("url")?.call_method0("toString")?;
        address.call_method1("setText", (location,))?;
    }
    let view = page.getattr("view")?;
    let history = if view.is_none() {
        None
    } else {
        Some(view.call_method0("history")?)
    };
    for (field, method) in [("back", "canGoBack"), ("forward", "canGoForward")] {
        let enabled = match &history {
            None => false,
            Some(stack) => stack.call_method0(method)?.is_truthy()?,
        };
        owner
            .getattr(field)?
            .call_method1("setEnabled", (enabled,))?;
    }
    crate::theme::refresh_star(owner)
}

#[pyfunction]
pub fn find_action(window: &Bound<'_, PyAny>, command: &str, en: bool) -> PyResult<()> {
    let target = window.getattr("find_target")?;
    let current = window.getattr("tabs")?.call_method0("currentWidget")?;
    if command == "close" {
        window.setattr("find_target", window.py().None())?;
        if window.hasattr("find_bar")? {
            window.getattr("find_bar")?.call_method0("hide")?;
            window.getattr("find_count")?.call_method0("clear")?;
        }
        if !target.is_none()
            && window
                .py()
                .import("shiboken6")?
                .call_method1("isValid", (&target,))?
                .is_truthy()?
            && !target.getattr("view")?.is_none()
        {
            target
                .call_method0("page")?
                .call_method1("findText", ("",))?;
            if target.is(&current) {
                target.getattr("view")?.call_method0("setFocus")?;
            }
        }
        return Ok(());
    }
    if command == "change" && target.is_none() {
        return Ok(());
    }
    if command == "begin" || target.is_none() {
        show_find(window, en)?;
        if current.is_none() || current.getattr("view")?.is_none() {
            return Ok(());
        }
        window.setattr("find_target", &current)?;
    } else if !target.is(&current) {
        return Ok(());
    }
    let text = window.getattr("find_input")?.call_method0("text")?;
    if !text.is_truthy()? && command == "begin" {
        return Ok(());
    }
    let page = current.call_method0("page")?;
    if command == "back" {
        let flag = window
            .py()
            .import("PySide6.QtWebEngineCore")?
            .getattr("QWebEnginePage")?
            .getattr("FindFlag")?
            .getattr("FindBackward")?;
        page.call_method1("findText", (text, flag))?;
    } else {
        page.call_method1("findText", (text,))?;
    }
    Ok(())
}

#[pyfunction]
pub fn sweep_all(window: &Bound<'_, PyAny>, windows: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    let mut requests = 0;
    for owner in windows.try_iter()? {
        requests += crate::memory::reclaim(&owner?, true)?;
    }
    let message = match (requests, en) {
        (0, true) => "No idle tabs available".to_owned(),
        (0, false) => "Нет доступных фоновых вкладок".to_owned(),
        (n, true) => format!("Checking {n} background tabs"),
        (n, false) => format!("Проверяю фоновые вкладки для выгрузки · {n}"),
    };
    window
        .call_method0("statusBar")?
        .call_method1("showMessage", (message, 3200))?;
    Ok(())
}

#[pyfunction]
pub fn select_page(window: &Bound<'_, PyAny>, selected: i32) -> PyResult<()> {
    let tabs = window.getattr("tabs")?;
    let target = window.getattr("find_target")?;
    if !target.is_none() && !target.is(&tabs.call_method0("currentWidget")?) {
        window.call_method0("end_find")?;
    }
    window
        .getattr("address")?
        .call_method1("setModified", (false,))?;
    let count = tabs.call_method0("count")?.extract::<i32>()?;
    let timer = window.getattr("sweep")?;
    let wanted = count > 1 && window.getattr("network")?.getattr("delay")?.is_truthy()?;
    if wanted != timer.call_method0("isActive")?.is_truthy()? {
        timer.call_method0(if wanted { "start" } else { "stop" })?;
    }
    // A tab can move to another window or change index on reorder. Track
    // the widget, not the previous index, without retaining removed pages.
    let current = tabs.call_method1("widget", (selected,))?;
    if let Ok(reference) = window.getattr("_selected_tab") {
        let previous = reference.call0()?;
        if !previous.is_none()
            && !previous.is(&current)
            && window
                .py()
                .import("shiboken6")?
                .call_method1("isValid", (&previous,))?
                .is_truthy()?
            && previous.getattr("browser")?.is(window)
        {
            previous.call_method1("selected", (false,))?;
        }
    }
    if !current.is_none() {
        let weak = window
            .py()
            .import("weakref")?
            .call_method1("ref", (&current,))?;
        window.setattr("_selected_tab", weak)?;
        current.call_method1("selected", (true,))?;
    } else if window.hasattr("_selected_tab")? {
        window.delattr("_selected_tab")?;
    }
    Ok(())
}
