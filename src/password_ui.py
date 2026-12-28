# Loaded on demand, only for the regular Windows profile.
from PySide6.QtWidgets import QDialogButtonBox, QListWidgetItem, QInputDialog

def password_manager(browser,fill=False):
    def tr(ru,en):return en if LANG else ru
    title=tr("Менеджер паролей","Password manager")
    def notice(text):QMessageBox.information(browser,title,text)
    if os.name!="nt" or browser.private:
        return notice(tr("Открой обычное окно chrust в Windows.","Open a regular chrust window on Windows."))
    page=browser.tabs.currentWidget()
    origin=""
    if page and page.view:
        origin=PasswordBook.current_origin(bytes(page.url().toEncoded()).decode("ascii"))
    if fill and not origin.startswith("https://"):
        return notice(tr("Открой страницу входа по HTTPS.","Open an HTTPS sign-in page."))
    def failure(exc):
        errors={
            "extension":("Выбери файл .csv.","Select a .csv file."),
            "read":("Не удалось прочитать файл.","Unable to read file."),
            "limit":("Максимум 8 МиБ и 10 000 записей.","Limit of 8 MiB and 10,000 entries."),
            "length":("Поле слишком длинное.","Field too long."),
            "utf8":("Сохрани CSV в UTF-8.","Save the CSV as UTF-8."),
            "columns":("Неверное количество столбцов.","Incorrect column count."),
            "headers":("Нужны url, username, password. Дополнительно name и note. Проверь заголовки.","Required headers: url, username, password. Optional: name and note."),
            "quotes":("Ошибка кавычек в CSV.","Malformed CSV quoting."),
            "control":("Недопустимый управляющий символ.","Invalid control character."),
            "duplicate":("В файле разные записи для одного логина и сайта.","Conflicting rows for one site and username."),
            "empty":("Нет записей.","No entries."),
            "password":("Пароль не может быть пустым.","The password is empty."),
            "url":("Укажи полный HTTP или HTTPS адрес без логина и пароля.","Enter a full HTTP or HTTPS address without credentials."),
            "newfile":("Выбери новое имя файла в доступной папке. Перезапись отключена.","Choose a new file in a writable folder. Existing files are protected."),
            "changed":("Хранилище изменилось. Открой менеджер заново.","Vault changed. Reopen the manager."),
            "vault":("Windows не удалось открыть хранилище. Проверь учётную запись Windows.","Cannot open vault. Check the Windows account."),
            "site":("Адрес страницы изменился.","Page address changed."),
            "field":("Пароль не подходит для однострочного поля.","The password contains a line break.")
        }
        number,_,kind=str(exc).partition(":")
        prefix=(tr("Запись ","Record ")+number+" · ") if number.isdecimal() and number!="0" else ""
        notice(prefix+tr(*errors.get(kind,("Операция не выполнена. Проверь доступ к файлу.","Operation failed. Check file access."))))
    try:book=PasswordBook(PROFILE_FOLDER)
    except Exception as exc:return failure(exc)
    if fill:
        options=[(idx,user or tr("Без логина","No username")) for idx,host,user,name in book.entries() if host==origin]
        if not options:return notice(tr("Для этого сайта нет паролей. Основное меню → Менеджер паролей.","No passwords for this site. Open Menu → Password manager."))
        labels=[f"{n+1}   {user}" for n,(_,user) in enumerate(options)]
        label,ok=QInputDialog.getItem(browser,title,tr("Заполнить на ","Fill on ")+origin,labels,0,False)
        if not ok or not isValid(page) or browser.tabs.currentWidget()!=page or page.page().isLoading():return
        try:
            script=book.fill_script(options[labels.index(label)][0],bytes(page.url().toEncoded()).decode("ascii"))
            def done(result):
                if isValid(browser) and browser.tabs.currentWidget()==page:
                    browser.statusBar().showMessage(tr("Данные заполнены","Filled") if result is True else tr("Нет подходящей формы. Проверь адрес и очисти поля.","No suitable form. Check the address and clear the fields."),4000)
            page.page().runJavaScript(script,1,done)
        except Exception as exc:failure(exc)
        return
    dialog=QDialog(browser)
    dialog.setWindowTitle(title)
    dialog.resize(640,490)
    caption(dialog,browser.network.dark)
    layout=QVBoxLayout(dialog)
    layout.setContentsMargins(22,20,22,20)
    layout.setSpacing(12)
    header=QLabel(title)
    header.setObjectName("vpnState")
    layout.addWidget(header)
    help_text=QLabel(tr("Windows DPAPI   ·   Ctrl+Shift+L — заполнить на текущем сайте","Windows DPAPI   ·   Ctrl+Shift+L to fill on the current site"))
    help_text.setObjectName("hint")
    help_text.setWordWrap(True)
    layout.addWidget(help_text)
    search=QLineEdit()
    search.setPlaceholderText(tr("Поиск по сайту или логину","Search by site or username"))
    search.setClearButtonEnabled(True)
    layout.addWidget(search)
    listing=QListWidget()
    listing.setObjectName("matches")
    layout.addWidget(listing,1)
    tools=QHBoxLayout()
    layout.addLayout(tools)
    def refresh(*_):
        listing.clear()
        q=search.text().casefold()
        for idx,host,user,name in book.entries():
            label=host+"   ·   "+(user or tr("Без логина","No username"))
            if q not in (label+" "+name).casefold():continue
            item=QListWidgetItem(label)
            item.setData(Qt.UserRole,idx)
            listing.addItem(item)
        remove.setEnabled(False)
        export.setEnabled(bool(book.entries()))
    def confirm(counts):
        added,changed,same=counts
        if not added and not changed:
            book.cancel()
            return notice(tr("Такие записи уже сохранены.","Already saved."))
        prompt=QMessageBox(dialog)
        prompt.setWindowTitle(title)
        prompt.setText(tr(f"Новых записей — {added}. Отличаются — {changed}. Совпадают — {same}.",f"New: {added}. Changed: {changed}. Identical: {same}."))
        save=prompt.addButton(tr("Только новые","New only") if changed else tr("Сохранить","Save"),QMessageBox.AcceptRole) if added else None
        replace=prompt.addButton(tr("С заменой","Include replacements"),QMessageBox.DestructiveRole) if changed else None
        cancel=prompt.addButton(QMessageBox.Cancel)
        prompt.setDefaultButton(cancel)
        prompt.exec()
        picked=prompt.clickedButton()
        if not picked or picked==cancel:return book.cancel()
        book.commit(picked==replace)
        refresh()
    def add():
        edit=QDialog(dialog)
        edit.setWindowTitle(tr("Добавить или обновить","Add or update"))
        edit.setMinimumWidth(420)
        form=QFormLayout(edit)
        url=QLineEdit(origin if origin.startswith(("http://","https://")) else "https://")
        user=QLineEdit()
        password=QLineEdit()
        password.setEchoMode(QLineEdit.Password)
        password.setMaxLength(32767)
        form.addRow(tr("Сайт","Website"),url)
        form.addRow(tr("Логин","Username"),user)
        form.addRow(tr("Пароль","Password"),password)
        actions=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        actions.accepted.connect(edit.accept)
        actions.rejected.connect(edit.reject)
        form.addRow(actions)
        try:
            if edit.exec():confirm(book.stage_login(url.text().strip(),user.text(),password.text()))
        except Exception as exc:failure(exc)
        finally:
            password.clear()
            edit.deleteLater()
    def import_csv():
        path=QFileDialog.getOpenFileName(dialog,tr("Импорт","Import"),"","CSV (*.csv *.CSV)")[0]
        if not path:return
        try:confirm(book.stage_csv(Path(path)))
        except Exception as exc:failure(exc)
    def export_csv():
        warning=tr("CSV содержит все пароли открытым текстом. Храни файл в защищённом месте. Не открывай его в таблицах — ячейки могут содержать формулы. Продолжить?","CSV contains all passwords in plain text. Keep it private. Avoid spreadsheets because cells may contain formulas. Continue?")
        if QMessageBox.warning(dialog,title,warning,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        path=QFileDialog.getSaveFileName(dialog,tr("Экспорт","Export"),"chrust-passwords.csv","CSV (*.csv)")[0]
        if path:
            try:book.export_csv(Path(path))
            except Exception as exc:failure(exc)
            else:notice(tr("CSV сохранён без шифрования.","Unencrypted CSV saved."))
    def delete():
        item=listing.currentItem()
        if not item:return
        if QMessageBox.question(dialog,title,tr("Удалить выбранную запись?","Delete selected login?"),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:book.remove(item.data(Qt.UserRole));refresh()
        except Exception as exc:failure(exc)
    def button(ru,en,callback):
        b=QPushButton(tr(ru,en))
        b.setAutoDefault(False)
        b.clicked.connect(callback)
        tools.addWidget(b)
        return b
    button("Добавить","Add",add).setObjectName("primary")
    button("Импорт CSV","Import CSV",import_csv)
    export=button("Экспорт CSV","Export CSV",export_csv)
    remove=button("Удалить","Delete",delete)
    listing.currentRowChanged.connect(lambda i:remove.setEnabled(i>=0))
    search.textChanged.connect(refresh)
    refresh()
    dialog.exec()
    book=None
    dialog.deleteLater()
