use pyo3::prelude::*;
#[pyfunction]
pub fn vault_message(reason: &str, en: bool) -> String {
    let (number, code) = reason.split_once(':').unwrap_or(("", reason));
    let (ru, eng) = match code {
        "extension" => ("Выбери файл .csv.", "Select a .csv file."),
        "read" => ("Не удалось прочитать файл.", "Unable to read file."),
        "limit" => (
            "Максимум 8 МиБ и 10 000 записей.",
            "Limit of 8 MiB and 10,000 entries.",
        ),
        "length" => ("Поле слишком длинное.", "Field too long."),
        "utf8" => ("Сохрани CSV в UTF-8.", "Save the CSV as UTF-8."),
        "columns" => ("Неверное количество столбцов.", "Incorrect column count."),
        "headers" => (
            "Формат CSV — url,username,password,comment,tags. Последние два поля необязательны.",
            "CSV format — url,username,password,comment,tags. Last two fields optional.",
        ),
        "quotes" => ("Ошибка кавычек в CSV.", "Malformed CSV quoting."),
        "control" => (
            "Недопустимый управляющий символ.",
            "Invalid control character.",
        ),
        "duplicate" => (
            "В файле разные записи для одного логина и сайта.",
            "Conflicting rows for one site and username.",
        ),
        "empty" => ("Нет записей.", "No entries."),
        "password" => ("Пароль не может быть пустым.", "The password is empty."),
        "url" => (
            "Укажи полный HTTP или HTTPS адрес без логина и пароля.",
            "Enter a full HTTP or HTTPS address without credentials.",
        ),
        "newfile" => (
            "Выбери новое имя файла в доступной папке. Перезапись отключена.",
            "Choose a new file in a writable folder. Existing files are protected.",
        ),
        "changed" => (
            "Хранилище изменилось. Открой менеджер заново.",
            "Vault changed. Reopen the manager.",
        ),
        "verification" => (
            "Не удалось подтвердить вход. В Windows 11 откройте «Параметры → Учётные записи → Варианты входа» и настройте Windows Hello. При отмене доступ остаётся закрытым.",
            "Verification failed or canceled. Check Windows Hello settings and try again.",
        ),
        "vault" => (
            "Windows не удалось открыть хранилище. Проверь учётную запись Windows.",
            "Cannot open vault. Check the Windows account.",
        ),
        "site" => ("Адрес страницы изменился.", "Page address changed."),
        "field" => (
            "Пароль не подходит для однострочного поля.",
            "The password contains a line break.",
        ),

        _ => (
            "Не удалось выполнить операцию. Проверьте доступ к файлу.",
            "Operation failed. Check file access.",
        ),
    };
    let message = if en { eng } else { ru };
    match number.parse::<usize>() {
        Ok(n) if n > 0 => format!("{} {n} · {message}", if en { "Record" } else { "Запись" }),
        _ => message.into(),
    }
}
type Obj<'a> = Bound<'a, PyAny>;
fn title(en: bool) -> &'static str {
    if en {
        "Password manager"
    } else {
        "Менеджер паролей"
    }
}

#[pyfunction]
pub fn vault_dialog<'a>(owner: &Obj<'a>, en: bool) -> PyResult<Vec<Obj<'a>>> {
    let w = owner.py().import("PySide6.QtWidgets")?;
    let dialog = w.getattr("QDialog")?.call1((owner,))?;
    dialog.call_method1("setWindowTitle", (title(en),))?;
    dialog.call_method1("setObjectName", ("vault",))?;
    dialog.call_method1("resize", (710, 540))?;
    let layout = w.getattr("QVBoxLayout")?.call1((&dialog,))?;
    layout.call_method1("setContentsMargins", (26, 22, 26, 22))?;
    layout.call_method1("setSpacing", (12,))?;
    let heading = w.getattr("QHBoxLayout")?.call0()?;
    let label = w.getattr("QLabel")?.call1((title(en),))?;
    label.call_method1("setObjectName", ("vpnState",))?;
    heading.call_method1("addWidget", (&label, 1))?;
    let count = w.getattr("QLabel")?.call0()?;
    count.call_method1("setObjectName", ("counter",))?;
    heading.call_method1("addWidget", (&count,))?;
    layout.call_method1("addLayout", (&heading,))?;
    let help = if en {
        "Click to reveal with Windows Hello   ·   Ctrl+Shift+L to fill"
    } else {
        "Нажмите для просмотра через Windows Hello   ·   Ctrl+Shift+L для заполнения"
    };
    let hint = w.getattr("QLabel")?.call1((help,))?;
    hint.call_method1("setObjectName", ("hint",))?;
    hint.call_method1("setWordWrap", (true,))?;
    layout.call_method1("addWidget", (&hint,))?;
    let search = w.getattr("QLineEdit")?.call0()?;
    search.call_method1(
        "setPlaceholderText",
        (if en {
            "Search sites, usernames or tags"
        } else {
            "Поиск по сайту, логину или тегу"
        },),
    )?;
    search.call_method1("setClearButtonEnabled", (true,))?;
    search.call_method1("setObjectName", ("filter",))?;
    layout.call_method1("addWidget", (&search,))?;
    let listing = w.getattr("QListWidget")?.call0()?;
    listing.call_method1("setUniformItemSizes", (true,))?;
    listing.call_method1("setObjectName", ("matches",))?;
    layout.call_method1("addWidget", (&listing, 1))?;
    let tools = w.getattr("QHBoxLayout")?.call0()?;
    layout.call_method1("addLayout", (&tools,))?;
    search.call_method0("setFocus")?;
    Ok(vec![dialog, search, listing, tools, count])
}

#[pyfunction]
pub fn vault_results(
    book: &Obj,
    listing: &Obj,
    search: &Obj,
    count: &Obj,
    remove: &Obj,
    export: &Obj,
    en: bool,
) -> PyResult<()> {
    let py = book.py();
    let users = book
        .call_method0("entries")?
        .extract::<Vec<(usize, String, String, String)>>()?;
    let q = search
        .call_method0("text")?
        .extract::<String>()?
        .to_lowercase();
    let terms = q.split_whitespace().collect::<Vec<_>>();
    let mut hits = Vec::new();
    for (index, site, user, tags) in &users {
        let user = if user.is_empty() {
            if en {
                "No username"
            } else {
                "Без логина"
            }
        } else {
            user.as_str()
        };
        let key = format!("{site} {user} {tags}").to_lowercase();
        if terms.iter().all(|term| key.contains(term)) {
            hits.push((format!("{site}   ·   {user}"), *index));
        }
    }
    hits.sort_unstable();
    let total = users.len();
    let found = hits.len();
    let status = if total == 0 {
        if en {
            "Add or import a login"
        } else {
            "Добавьте запись или импортируйте CSV"
        }
        .into()
    } else if found == 0 {
        if en {
            "No matches"
        } else {
            "Нет совпадений"
        }
        .into()
    } else {
        format!("{found} / {total}")
    };
    count.call_method1("setText", (status,))?;
    let role = py
        .import("PySide6.QtCore")?
        .getattr("Qt")?
        .getattr("UserRole")?;
    let class = py.import("PySide6.QtWidgets")?.getattr("QListWidgetItem")?;
    listing.call_method0("clear")?;
    for (label, index) in hits {
        let row = class.call1((label,))?;
        row.call_method1("setData", (&role, index))?;
        listing.call_method1("addItem", (row,))?;
    }
    remove.call_method1("setEnabled", (false,))?;
    export.call_method1("setEnabled", (total > 0,))?;
    Ok(())
}

#[pyfunction]
pub fn vault_buttons<'a>(
    tools: &Obj<'a>,
    add: &Obj,
    import: &Obj,
    export: &Obj,
    delete: &Obj,
    en: bool,
) -> PyResult<Vec<Obj<'a>>> {
    let class = tools
        .py()
        .import("PySide6.QtWidgets")?
        .getattr("QPushButton")?;
    let mut result = Vec::new();
    for (id, ru, eng, callback) in [
        ("primary", "Добавить", "Add", add),
        ("import", "Импорт CSV", "Import CSV", import),
        ("export", "Экспорт CSV", "Export CSV", export),
        ("danger", "Удалить", "Delete", delete),
    ] {
        let b = class.call1((if en { eng } else { ru },))?;
        b.call_method1("setObjectName", (id,))?;
        b.call_method1("setAutoDefault", (false,))?;
        b.getattr("clicked")?.call_method1("connect", (callback,))?;
        if id == "danger" {
            tools.call_method0("addStretch")?;
        }
        tools.call_method1("addWidget", (&b,))?;
        if matches!(id, "export" | "danger") {
            result.push(b);
        }
    }
    Ok(result)
}

#[pyfunction]
pub fn confirm_logins(parent: &Obj, counts: (usize, usize, usize), en: bool) -> PyResult<u8> {
    let (added, changed, same) = counts;
    let class = parent
        .py()
        .import("PySide6.QtWidgets")?
        .getattr("QMessageBox")?;
    if added + changed == 0 {
        class.call_method1(
            "information",
            (
                parent,
                title(en),
                if en {
                    "Already saved."
                } else {
                    "Такие записи уже сохранены."
                },
            ),
        )?;
        return Ok(0);
    }
    let prompt = class.call1((parent,))?;
    prompt.call_method1("setWindowTitle", (title(en),))?;
    let summary = if en {
        format!("New: {added}   ·   Changed: {changed}   ·   Identical: {same}")
    } else {
        format!("Новых — {added}   ·   Отличаются — {changed}   ·   Совпадают — {same}")
    };
    prompt.call_method1("setText", (summary,))?;
    let mut options = Vec::new();
    if added > 0 {
        let label = match (en, changed > 0) {
            (true, true) => "New only",
            (true, false) => "Save",
            (false, true) => "Только новые",
            (false, false) => "Сохранить",
        };
        options.push((
            1,
            prompt.call_method1("addButton", (label, class.getattr("AcceptRole")?))?,
        ));
    }
    if changed > 0 {
        let label = if en {
            "Include replacements"
        } else {
            "С заменой"
        };
        options.push((
            2,
            prompt.call_method1("addButton", (label, class.getattr("DestructiveRole")?))?,
        ));
    }
    let cancel = prompt.call_method1("addButton", (class.getattr("Cancel")?,))?;
    prompt.call_method1("setDefaultButton", (cancel,))?;
    prompt.call_method0("exec")?;
    let picked = prompt.call_method0("clickedButton")?;
    let choice = options
        .iter()
        .find(|(_, button)| picked.is(button))
        .map_or(0, |(id, _)| *id);
    prompt.call_method0("deleteLater")?;
    Ok(choice)
}

#[pyfunction]
pub fn edit_login(
    parent: &Obj,
    origin: &str,
    en: bool,
) -> PyResult<Option<(String, String, String)>> {
    let w = parent.py().import("PySide6.QtWidgets")?;
    let edit = w.getattr("QDialog")?.call1((parent,))?;
    edit.call_method1("setMinimumWidth", (460,))?;
    edit.call_method1(
        "setWindowTitle",
        (if en {
            "Add or update"
        } else {
            "Добавить или обновить"
        },),
    )?;
    let form = w.getattr("QFormLayout")?.call1((&edit,))?;
    form.call_method1("setContentsMargins", (22, 22, 22, 22))?;
    form.call_method1("setSpacing", (14,))?;
    let line = w.getattr("QLineEdit")?;
    let url = line.call1((if origin.is_empty() {
        "https://"
    } else {
        origin
    },))?;
    let user = line.call0()?;
    let password = line.call0()?;
    password.call_method1("setEchoMode", (line.getattr("Password")?,))?;
    for (ru, eng, field) in [
        ("Сайт", "Website", &url),
        ("Логин", "Username", &user),
        ("Пароль", "Password", &password),
    ] {
        form.call_method1("addRow", (if en { eng } else { ru }, field))?;
    }
    let actions = w.getattr("QDialogButtonBox")?;
    let buttons = actions.call0()?;
    for (kind, callback) in [("Save", "accept"), ("Cancel", "reject")] {
        let button = buttons.call_method1("addButton", (actions.getattr(kind)?,))?;
        button
            .getattr("clicked")?
            .call_method1("connect", (edit.getattr(callback)?,))?;
    }
    form.call_method1("addRow", (buttons,))?;
    let values = if edit.call_method0("exec")?.is_truthy()? {
        Some((
            url.call_method0("text")?
                .extract::<String>()?
                .trim()
                .to_owned(),
            user.call_method0("text")?.extract()?,
            password.call_method0("text")?.extract()?,
        ))
    } else {
        None
    };
    password.call_method0("clear")?;
    edit.call_method0("deleteLater")?;
    Ok(values)
}
