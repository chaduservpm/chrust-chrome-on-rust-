//! Profile preferences. The model is loaded before any settings widgets exist.
//! Opening a dialog edits a draft. Only Apply updates the live renderer profile.
use pyo3::{prelude::*, types::PyDict};
use std::collections::BTreeMap;

#[derive(Clone, Copy)]
struct Label(&'static str, &'static str);
impl Label {
    fn get(self, en: bool) -> &'static str {
        if en { self.1 } else { self.0 }
    }
}
struct Toggle {
    key: &'static str,
    label: Label,
    initial: bool,
}
impl Toggle {
    const fn new(key: &'static str, ru: &'static str, en: &'static str, initial: bool) -> Self {
        Self {
            key,
            label: Label(ru, en),
            initial,
        }
    }
}
const SECTIONS: &[(Label, &[Toggle])] = &[
    (
        Label("Сайты", "Sites"),
        &[
            Toggle::new("JavascriptEnabled", "JavaScript", "JavaScript", true),
            Toggle::new(
                "AutoLoadImages",
                "Показывать изображения",
                "Show images",
                true,
            ),
            Toggle::new(
                "JavascriptCanOpenWindows",
                "Всплывающие окна",
                "Pop-ups",
                false,
            ),
            Toggle::new(
                "JavascriptCanAccessClipboard",
                "Доступ скриптов к буферу обмена",
                "Script clipboard access",
                false,
            ),
            Toggle::new(
                "LocalStorageEnabled",
                "Локальное хранилище сайтов",
                "Local site storage",
                true,
            ),
            Toggle::new(
                "FullScreenSupportEnabled",
                "Полноэкранный режим",
                "Fullscreen",
                true,
            ),
            Toggle::new(
                "PlaybackRequiresUserGesture",
                "Запуск медиа только после нажатия",
                "Require click for media",
                true,
            ),
        ],
    ),
    (
        Label("Данные", "Data"),
        &[
            Toggle::new(
                "history",
                "Сохранять историю",
                "Save browsing history",
                true,
            ),
            Toggle::new(
                "cookies",
                "Сохранять cookies между запусками",
                "Persist cookies across sessions",
                true,
            ),
            Toggle::new(
                "third",
                "Блокировать сторонние cookies",
                "Block third-party cookies",
                false,
            ),
            Toggle::new(
                "WebRTCPublicInterfacesOnly",
                "Ограничивать локальные адреса WebRTC",
                "Limit local WebRTC addresses",
                true,
            ),
            Toggle::new(
                "DnsPrefetchEnabled",
                "Предзагрузка DNS",
                "DNS prefetch",
                false,
            ),
            Toggle::new(
                "HyperlinkAuditingEnabled",
                "Отправлять уведомления о переходах",
                "Hyperlink auditing",
                false,
            ),
        ],
    ),
    (
        Label("Система", "System"),
        &[
            Toggle::new("WebGLEnabled", "WebGL", "WebGL", true),
            Toggle::new(
                "ScrollAnimatorEnabled",
                "Плавная прокрутка",
                "Smooth scrolling",
                true,
            ),
            Toggle::new(
                "PdfViewerEnabled",
                "Открывать PDF в браузере",
                "Open PDFs in browser",
                true,
            ),
            Toggle::new(
                "ErrorPageEnabled",
                "Встроенные страницы ошибок",
                "Built-in error pages",
                true,
            ),
            Toggle::new("spell", "Проверка орфографии", "Spell check", false),
            Toggle::new(
                "shortcuts",
                "Ярлыки новой вкладки",
                "New tab shortcuts",
                true,
            ),
        ],
    ),
];
const SLEEP: [u32; 5] = [30, 60, 300, 900, 0];
const ENGINES: [&str; 3] = ["Google", "DuckDuckGo", "Bing"];

#[pyfunction]
pub fn read_settings(net: &Bound<'_, PyAny>, en: bool, downloads: &str) -> PyResult<()> {
    let mut values = BTreeMap::new();
    for (_, options) in SECTIONS {
        for option in *options {
            let value: bool = net
                .call_method1("pref", (option.key, option.initial))?
                .extract()?;
            values.insert(option.key, value);
        }
    }
    let ask: bool = net.call_method1("pref", ("ask", true))?.extract()?;
    values.insert("ask", ask);
    net.setattr("values", values)?;
    net.setattr("folder", net.call_method1("pref", ("path", downloads))?)?;
    let read = |name: &str, initial: i32| -> PyResult<i32> {
        net.call_method1("pref", (name, initial))?.extract()
    };
    let zoom = read("zoom", 100)?.clamp(50, 200);
    net.setattr("zoom", zoom)?;
    net.setattr("font_points", read("fontsize", 16)?.clamp(10, 26))?;
    net.setattr("launch_mode", read("startup", 0)?.clamp(0, 2))?;
    net.setattr("start_page", net.call_method1("pref", ("starturl", ""))?)?;
    net.setattr("lang", u8::from(en))?;
    net.setattr("dark", net.call_method1("pref", ("dark", false))?)?;
    let engine: String = net.call_method1("pref", ("search", "Google"))?.extract()?;
    net.setattr(
        "engine_name",
        if ENGINES.contains(&engine.as_str()) {
            &engine
        } else {
            "Google"
        },
    )?;
    let seconds = read("sleepAfter", 30)?.max(0) as u32;
    net.setattr(
        "delay",
        if SLEEP.contains(&seconds) {
            seconds
        } else {
            60
        },
    )?;
    Ok(())
}

#[pyfunction]
pub fn apply_engine(net: &Bound<'_, PyAny>, profile: &Bound<'_, PyAny>) -> PyResult<()> {
    let core = net.py().import("PySide6.QtWebEngineCore")?;
    let settings = profile.call_method0("settings")?;
    let values = net.getattr("values")?;
    let types = core.getattr("QWebEngineSettings")?;
    let attrs = types.getattr("WebAttribute")?;
    for (_, group) in SECTIONS {
        for option in *group {
            if attrs.hasattr(option.key)? {
                settings.call_method1(
                    "setAttribute",
                    (attrs.getattr(option.key)?, values.get_item(option.key)?),
                )?;
            }
        }
    }
    settings.call_method1(
        "setFontSize",
        (
            types.getattr("DefaultFontSize")?,
            net.getattr("font_points")?,
        ),
    )?;
    for key in [
        "AllowRunningInsecureContent",
        "LocalContentCanAccessRemoteUrls",
        "LocalContentCanAccessFileUrls",
        "JavascriptCanPaste",
        "HyperlinkAuditingEnabled",
    ] {
        if attrs.hasattr(key)? {
            settings.call_method1("setAttribute", (attrs.getattr(key)?, false))?;
        }
    }
    profile.call_method1("setSpellCheckEnabled", (values.get_item("spell")?,))?;
    let persist = values.get_item("cookies")?.is_truthy()? && !net.getattr("store")?.is_none();
    let policy = if persist {
        "AllowPersistentCookies"
    } else {
        "NoPersistentCookies"
    };
    let policy_type = core
        .getattr("QWebEngineProfile")?
        .getattr("PersistentCookiesPolicy")?;
    profile.call_method1(
        "setPersistentCookiesPolicy",
        (policy_type.getattr(policy)?,),
    )?;
    // The disk cache limit is deliberately independent of the tab memory policy.
    profile.call_method1(
        "setHttpCacheMaximumSize",
        (if persist {
            128 * 1024 * 1024
        } else {
            6 * 1024 * 1024
        },),
    )?;
    Ok(())
}

struct Form<'py> {
    net: Bound<'py, PyAny>,
    qt: Bound<'py, PyModule>,
    en: bool,
}
impl<'py> Form<'py> {
    fn widget(&self, kind: &str) -> PyResult<Bound<'py, PyAny>> {
        self.qt.getattr(kind)?.call0()
    }
    fn named(&self, kind: &str, name: &str) -> PyResult<Bound<'py, PyAny>> {
        let control = self.widget(kind)?;
        self.net.setattr(name, &control)?;
        Ok(control)
    }
    fn page(&self, name: Label) -> PyResult<Bound<'py, PyAny>> {
        let page = self.widget("QWidget")?;
        self.net
            .getattr("sections")?
            .call_method1("addTab", (&page, name.get(self.en)))?;
        let group = self.qt.getattr("QVBoxLayout")?.call1((&page,))?;
        group.call_method1("setContentsMargins", (22, 18, 22, 18))?;
        group.call_method1("setSpacing", (9,))?;
        let label = self.qt.getattr("QLabel")?.call1((name.get(self.en),))?;
        label.call_method1("setObjectName", ("heading",))?;
        group.call_method1("addWidget", (label,))?;
        Ok(group)
    }
    fn combo(
        &self,
        form: &Bound<'py, PyAny>,
        name: &str,
        label: Label,
        items: Vec<String>,
    ) -> PyResult<()> {
        let element = self.named("QComboBox", name)?;
        element.call_method1("addItems", (items,))?;
        element.call_method1("setMinimumWidth", (216,))?;
        form.call_method1("addRow", (label.get(self.en), element))?;
        Ok(())
    }
    fn toggle(&self, group: &Bound<'py, PyAny>, name: &str, label: Label) -> PyResult<()> {
        let widget = self
            .net
            .call_method1("make_switch", (label.get(self.en),))?;
        group.call_method1("addWidget", (&widget,))?;
        self.net.getattr("options")?.set_item(name, widget)?;
        Ok(())
    }
    fn general(&self) -> PyResult<()> {
        let group = self.page(Label("Основные", "General"))?;
        let grid = self.widget("QFormLayout")?;
        grid.call_method1("setHorizontalSpacing", (20,))?;
        grid.call_method1("setVerticalSpacing", (13,))?;
        group.call_method1("addLayout", (&grid,))?;
        self.combo(
            &grid,
            "provider",
            Label("Поисковая система", "Search engine"),
            ENGINES.iter().map(|s| s.to_string()).collect(),
        )?;
        self.combo(
            &grid,
            "language",
            Label("Язык после перезапуска", "Language after restart"),
            vec!["Русский".into(), "English".into()],
        )?;
        self.combo(
            &grid,
            "scale",
            Label("Масштаб страниц", "Page zoom"),
            (5..=20).map(|z| format!("{}%", z * 10)).collect(),
        )?;
        self.combo(
            &grid,
            "fontsize",
            Label("Размер шрифта", "Font size"),
            (10..=26).map(|n| n.to_string()).collect(),
        )?;
        let modes = [
            Label("Новая вкладка", "New tab"),
            Label("Ранее открытые вкладки", "Continue where you left off"),
            Label("Заданная страница", "Specific page"),
        ];
        self.combo(
            &grid,
            "startup",
            Label("При запуске", "On startup"),
            modes.iter().map(|m| m.get(self.en).into()).collect(),
        )?;
        let url = self.named("QLineEdit", "starturl")?;
        url.call_method1("setPlaceholderText", ("https://example.org",))?;
        grid.call_method1("addRow", (Label("Страница", "Page").get(self.en), url))?;
        let night = self.net.call_method1(
            "make_switch",
            (Label("Тёмная тема", "Dark theme").get(self.en),),
        )?;
        self.net.setattr("night", &night)?;
        group.call_method1("addWidget", (night,))?;
        group.call_method0("addStretch")?;
        Ok(())
    }
    fn memory(&self, group: &Bound<'py, PyAny>) -> PyResult<()> {
        let grid = self.widget("QFormLayout")?;
        let choices = if self.en {
            ["30 seconds", "1 minute", "5 minutes", "15 minutes", "Never"]
        } else {
            ["30 секунд", "1 минута", "5 минут", "15 минут", "Никогда"]
        };
        self.combo(
            &grid,
            "sleep_box",
            Label("Выгрузка вкладок", "Discard idle tabs"),
            choices.iter().map(|s| s.to_string()).collect(),
        )?;
        group.call_method1("addLayout", (grid,))?;
        let help = Label(
            "Неактивная страница загрузится заново при возврате. Чтобы оставить её в памяти, нажмите на вкладку правой кнопкой.",
            "Idle pages reload when selected. Right-click a tab to keep it in memory.",
        );
        let note = self.qt.getattr("QLabel")?.call1((help.get(self.en),))?;
        note.call_method1("setWordWrap", (true,))?;
        note.call_method1("setObjectName", ("hint",))?;
        group.call_method1("addWidget", (note,))?;
        Ok(())
    }
}
#[pyfunction]
pub fn build_settings(net: &Bound<'_, PyAny>, en: bool) -> PyResult<()> {
    let form = Form {
        net: net.clone(),
        qt: net.py().import("PySide6.QtWidgets")?,
        en,
    };
    net.setattr("options", PyDict::new(net.py()))?;
    form.general()?;
    net.call_method0("make_vpn")?;
    for (name, options) in SECTIONS {
        let group = form.page(*name)?;
        if name.1 == "System" {
            form.memory(&group)?;
        }
        for option in *options {
            form.toggle(&group, option.key, option.label)?;
        }
        if name.1 == "Data" {
            net.call_method1("data_buttons", (&group,))?;
        }
        group.call_method0("addStretch")?;
    }
    let group = form.page(Label("Загрузки", "Downloads"))?;
    let path = form.named("QLineEdit", "paths")?;
    group.call_method1("addWidget", (path,))?;
    let button =
        form.qt
            .getattr("QPushButton")?
            .call1((Label("Выбрать папку", "Choose folder").get(en),))?;
    button
        .getattr("clicked")?
        .call_method1("connect", (net.getattr("pick_folder")?,))?;
    group.call_method1("addWidget", (button,))?;
    form.toggle(
        &group,
        "ask",
        Label("Спрашивать, куда сохранить файл", "Ask where to save files"),
    )?;
    group.call_method0("addStretch")?;
    Ok(())
}

#[pyfunction]
pub fn reset_form(net: &Bound<'_, PyAny>) -> PyResult<()> {
    for (widget, attr) in [("language", "lang"), ("startup", "launch_mode")] {
        net.getattr(widget)?
            .call_method1("setCurrentIndex", (net.getattr(attr)?,))?;
    }
    for (widget, attr) in [("paths", "folder"), ("starturl", "start_page")] {
        net.getattr(widget)?
            .call_method1("setText", (net.getattr(attr)?,))?;
    }
    let delay: u32 = net.getattr("delay")?.extract()?;
    let index = SLEEP.iter().position(|v| *v == delay).unwrap_or_default();
    net.getattr("sleep_box")?
        .call_method1("setCurrentIndex", (index,))?;
    let zoom: i32 = net.getattr("zoom")?.extract()?;
    net.getattr("scale")?
        .call_method1("setCurrentText", (format!("{zoom}%"),))?;
    net.getattr("provider")?
        .call_method1("setCurrentText", (net.getattr("engine_name")?,))?;
    let size: i32 = net.getattr("font_points")?.extract()?;
    net.getattr("fontsize")?
        .call_method1("setCurrentText", (size.to_string(),))?;
    net.getattr("night")?
        .call_method1("setChecked", (net.getattr("dark")?,))?;
    let options = net.getattr("options")?;
    let values = net.getattr("values")?;
    for (key, toggle) in options.downcast::<PyDict>()?.iter() {
        toggle.call_method1("setChecked", (values.get_item(key)?,))?;
    }
    Ok(())
}

#[pyfunction]
pub fn commit_form(net: &Bound<'_, PyAny>) -> PyResult<bool> {
    let mode: i32 = net
        .getattr("startup")?
        .call_method0("currentIndex")?
        .extract()?;
    let start: String = net.getattr("starturl")?.call_method0("text")?.extract()?;
    if mode == 2 && crate::tabs::site(&start).is_none() {
        return Ok(false);
    }
    let toggles = PyDict::new(net.py());
    let store = net.getattr("store")?;
    for (key, toggle) in net.getattr("options")?.downcast::<PyDict>()?.iter() {
        let value = toggle.call_method0("isChecked")?;
        toggles.set_item(&key, &value)?;
        if !store.is_none() {
            store.call_method1("setValue", (key, value))?;
        }
    }
    net.setattr("values", toggles)?;
    for (widget, read, attr, key) in [
        ("provider", "currentText", "engine_name", "search"),
        ("paths", "text", "folder", "path"),
        ("language", "currentIndex", "lang", "lang"),
        ("startup", "currentIndex", "launch_mode", "startup"),
        ("starturl", "text", "start_page", "starturl"),
        ("night", "isChecked", "dark", "dark"),
    ] {
        let value = net.getattr(widget)?.call_method0(read)?;
        net.setattr(attr, &value)?;
        if !store.is_none() {
            store.call_method1("setValue", (key, value))?;
        }
    }
    let index = |field: &str| -> PyResult<usize> {
        net.getattr(field)?.call_method0("currentIndex")?.extract()
    };
    for (key, attr, n) in [
        ("zoom", "zoom", 50 + 10 * index("scale")?),
        ("fontsize", "font_points", 10 + index("fontsize")?),
        ("sleepAfter", "delay", SLEEP[index("sleep_box")?] as usize),
    ] {
        net.setattr(attr, n)?;
        if !store.is_none() {
            store.call_method1("setValue", (key, n))?;
        }
    }
    if !store.is_none() {
        store.call_method0("sync")?;
    }
    Ok(true)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn unique_toggle_keys() {
        let mut keys = std::collections::HashSet::new();
        for (_, opts) in SECTIONS {
            for opt in *opts {
                assert!(keys.insert(opt.key));
                assert!(!opt.label.get(false).is_empty() && !opt.label.get(true).is_empty());
            }
        }
        for key in ["history", "cookies", "third", "spell", "shortcuts"] {
            assert!(keys.contains(key));
        }
    }
}

#[pyfunction]
pub fn settings_shell(
    net: &Bound<'_, PyAny>,
    sections_type: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    let py = net.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let outer = widgets.getattr("QHBoxLayout")?.call1((net,))?;
    outer.call_method1("setContentsMargins", (18, 18, 18, 18))?;
    outer.call_method1("setSpacing", (18,))?;
    let side = widgets.getattr("QVBoxLayout")?.call0()?;
    let brand = widgets
        .getattr("QLabel")?
        .call1(("ch<span style='color:#858eff'>rust</span>",))?;
    brand.call_method1("setObjectName", ("wordmark",))?;
    side.call_method1("addWidget", (brand,))?;
    side.call_method1("addSpacing", (18,))?;
    let rail = widgets.getattr("QListWidget")?.call0()?;
    rail.call_method1("setObjectName", ("rail",))?;
    rail.call_method1("setFixedWidth", (178,))?;
    rail.call_method1(
        "setHorizontalScrollBarPolicy",
        (qt.getattr("ScrollBarAlwaysOff")?,),
    )?;
    side.call_method1("addWidget", (&rail,))?;
    outer.call_method1("addLayout", (&side,))?;
    let right = widgets.getattr("QVBoxLayout")?.call0()?;
    right.call_method1("setSpacing", (16,))?;
    let sections = sections_type.call1((&rail,))?;
    net.setattr("sections", &sections)?;
    right.call_method1("addWidget", (&sections, 1))?;
    outer.call_method1("addLayout", (&right, 1))?;
    build_settings(net, en)?;
    let owner = net.call_method0("parent")?;
    let button = widgets.getattr("QPushButton")?;
    for (handler, ru, eng) in [
        ("manage_passwords", "Пароли", "Passwords"),
        ("free_memory", "Освободить память", "Free memory"),
    ] {
        let item = button.call1((if en { eng } else { ru },))?;
        item.call_method1("setObjectName", ("utility",))?;
        item.getattr("clicked")?
            .call_method1("connect", (owner.getattr(handler)?,))?;
        side.call_method1("addWidget", (item,))?;
    }
    let footer = widgets.getattr("QHBoxLayout")?.call0()?;
    footer.call_method0("addStretch")?;
    for (field, handler, ru, eng) in [
        ("cancel_button", "reject", "Отмена", "Cancel"),
        ("apply_button", "apply", "Применить", "Apply"),
    ] {
        let item = button.call1((if en { eng } else { ru },))?;
        if handler == "apply" {
            item.call_method1("setObjectName", ("primary",))?;
        }
        item.getattr("clicked")?
            .call_method1("connect", (net.getattr(handler)?,))?;
        footer.call_method1("addWidget", (&item,))?;
        net.setattr(field, item)?;
    }
    right.call_method1("addLayout", (footer,))?;
    sections
        .getattr("currentChanged")?
        .call_method1("connect", (net.getattr("section_changed")?,))?;
    rail.call_method1("setCurrentRow", (0,))?;
    for item in net.call_method1("findChildren", (button,))?.try_iter()? {
        item?.call_method1("setAutoDefault", (false,))?;
    }
    Ok(())
}
