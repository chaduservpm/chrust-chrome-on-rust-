//! One keyboard surface for open tabs and frequent commands. Building the
//! index only reads titles and URLs so dormant pages stay dormant.
use crate::library::TabIndex;
use pyo3::prelude::*;
type Obj<'a> = Bound<'a, PyAny>;
struct Command {
    slot: &'static str,
    ru: &'static str,
    en: &'static str,
    keys: &'static str,
}
const ACTIONS: &[Command] = &[
    Command {
        slot: "new_window",
        ru: "Новое окно",
        en: "New window",
        keys: "Ctrl+N",
    },
    Command {
        slot: "reopen",
        ru: "Вернуть закрытую вкладку",
        en: "Reopen closed tab",
        keys: "Ctrl+Shift+T",
    },
    Command {
        slot: "edit_preferences",
        ru: "Настройки",
        en: "Settings",
        keys: "",
    },
    Command {
        slot: "manage_passwords",
        ru: "Пароли и импорт CSV",
        en: "Passwords and CSV import",
        keys: "",
    },
    Command {
        slot: "open_vpn",
        ru: "Подключение VPN",
        en: "VPN settings",
        keys: "",
    },
    Command {
        slot: "free_memory",
        ru: "Освободить память",
        en: "Free memory",
        keys: "Ctrl+Shift+M",
    },
    Command {
        slot: "begin_find",
        ru: "Найти на странице",
        en: "Find in page",
        keys: "Ctrl+F",
    },
    Command {
        slot: "toggle_mute",
        ru: "Звук вкладки",
        en: "Mute or unmute tab",
        keys: "Ctrl+M",
    },
    Command {
        slot: "reset_zoom",
        ru: "Сбросить масштаб",
        en: "Reset zoom",
        keys: "Ctrl+0",
    },
    Command {
        slot: "bookmark",
        ru: "Добавить или убрать закладку",
        en: "Toggle bookmark",
        keys: "Ctrl+D",
    },
];
enum Target {
    Tab(usize, usize),
    Action(usize),
}
#[pyclass]
pub struct Palette {
    index: TabIndex,
    rows: Vec<Target>,
    en: bool,
}
#[pymethods]
impl Palette {
    #[new]
    fn new(owners: &Obj, en: bool) -> PyResult<Self> {
        Ok(Self {
            index: TabIndex::new(owners, en)?,
            rows: vec![],
            en,
        })
    }
    fn build(&self, d: &Obj) -> PyResult<()> {
        let py = d.py();
        let widgets = py.import("PySide6.QtWidgets")?;
        let gui = py.import("PySide6.QtGui")?;
        let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
        let label = if self.en {
            "Tabs and commands"
        } else {
            "Вкладки и команды"
        };
        d.call_method1("setWindowTitle", (label,))?;
        d.call_method1("setObjectName", ("switcher",))?;
        d.call_method1("resize", (620, 465))?;
        let layout = widgets.getattr("QVBoxLayout")?.call1((d,))?;
        layout.call_method1("setContentsMargins", (22, 22, 22, 18))?;
        layout.call_method1("setSpacing", (12,))?;
        let heading = widgets.getattr("QLabel")?.call1((label,))?;
        heading.call_method1("setObjectName", ("vpnState",))?;
        layout.call_method1("addWidget", (heading,))?;
        let field = widgets.getattr("QLineEdit")?.call0()?;
        field.call_method1("setObjectName", ("filter",))?;
        field.call_method1("setMaxLength", (200,))?;
        field.call_method1("setClearButtonEnabled", (true,))?;
        let placeholder = if self.en {
            "Title, address or > for commands"
        } else {
            "Название, адрес или > для команд"
        };
        field.call_method1("setPlaceholderText", (placeholder,))?;
        let results = widgets.getattr("QListWidget")?.call0()?;
        results.call_method1("setObjectName", ("matches",))?;
        results.call_method1(
            "setHorizontalScrollBarPolicy",
            (qt.getattr("ScrollBarAlwaysOff")?,),
        )?;
        results.call_method1("setTextElideMode", (qt.getattr("ElideRight")?,))?;
        let hint = widgets.getattr("QLabel")?.call0()?;
        hint.call_method1("setObjectName", ("hint",))?;
        for (name, item) in [("query", &field), ("results", &results), ("hint", &hint)] {
            layout.call_method1("addWidget", (item,))?;
            d.setattr(name, item)?;
        }
        for (keys, slot) in [("Up", "previous_row"), ("Down", "next_row")] {
            let seq = gui.getattr("QKeySequence")?.call1((keys,))?;
            let shortcut = gui.getattr("QShortcut")?.call1((seq, &field))?;
            shortcut.call_method1("setContext", (qt.getattr("WidgetShortcut")?,))?;
            shortcut
                .getattr("activated")?
                .call_method1("connect", (d.getattr(slot)?,))?;
        }
        for (source, signal, slot) in [
            (&field, "textChanged", "filter_rows"),
            (&field, "returnPressed", "choose"),
            (&results, "itemClicked", "choose"),
            (&results, "itemActivated", "choose"),
        ] {
            source
                .getattr(signal)?
                .call_method1("connect", (d.getattr(slot)?,))?;
        }
        field.call_method0("setFocus")?;
        Ok(())
    }
    fn filter(&mut self, dialog: &Obj, text: &str) -> PyResult<()> {
        let query = text.trim_start();
        self.rows.clear();
        let mut labels = Vec::new();
        if !query.starts_with('>') {
            for (w, t, label) in self.index.matches(query) {
                self.rows.push(Target::Tab(w, t));
                labels.push(label);
            }
        }
        let needle = query.trim_start_matches('>').to_lowercase();
        for (i, c) in ACTIONS.iter().enumerate() {
            let key = format!("{} {} {}", c.ru, c.en, c.keys).to_lowercase();
            if !needle.split_whitespace().all(|word| key.contains(word)) {
                continue;
            }
            let label = if self.en { c.en } else { c.ru };
            self.rows.push(Target::Action(i));
            labels.push(format!("›    {label}      {}", c.keys));
        }
        let result = dialog.getattr("results")?;
        result.call_method0("clear")?;
        result.call_method1("addItems", (labels,))?;
        let n = self.rows.len();
        if n > 0 {
            result.call_method1("setCurrentRow", (0,))?;
        }
        let help = match (self.en, n) {
            (true, 0) => "No matches. Type > to list commands.".to_owned(),
            (false, 0) => "Нет совпадений. Введите > для списка команд.".to_owned(),
            (true, _) => {
                format!("{n} results    ·    ↑ ↓  Navigate     Enter  Open     Esc  Close")
            }
            (false, _) => {
                format!("Найдено {n}    ·    ↑ ↓  Выбор     Enter  Открыть     Esc  Закрыть")
            }
        };
        dialog.getattr("hint")?.call_method1("setText", (help,))?;
        Ok(())
    }
    fn run(&self, row: usize, owners: &Obj) -> PyResult<()> {
        match self.rows.get(row) {
            Some(Target::Tab(w, i)) => {
                let owner = owners.get_item(*w)?;
                let valid = owner.py().import("shiboken6")?.getattr("isValid")?;
                if !valid.call1((&owner,))?.is_truthy()? {
                    return Ok(());
                }
                let tabs = owner.getattr("tabs")?;
                if tabs.call_method1("widget", (*i,))?.is_none() {
                    return Ok(());
                }
                if owner.call_method0("isMinimized")?.is_truthy()? {
                    owner.call_method0("showNormal")?;
                }
                tabs.call_method1("setCurrentIndex", (*i,))?;
                owner.call_method0("raise_")?;
                owner.call_method0("activateWindow")?;
            }
            Some(Target::Action(i)) => {
                let owner = owners.get_item(0)?;
                match ACTIONS[*i].slot {
                    "reopen" => crate::action(&owner, "reopen", -1)?,
                    slot => {
                        owner.call_method0(slot)?;
                    }
                }
            }
            None => {}
        }
        Ok(())
    }
}
