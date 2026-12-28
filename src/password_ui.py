# Loaded on demand, only for the regular Windows profile.
from PySide6.QtWidgets import QInputDialog
from PySide6.QtCore import QEventLoop,QEvent

class PrivateClipboard:
    def __init__(self):
        self.sequence=0
        self.timer=QTimer(app)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.clear)
        app.aboutToQuit.connect(self.clear)

    def put(self,owner,text):
        self.sequence=private_copy(int(owner.winId()),text)
        self.retries=5
        self.timer.start(30000)

    def clear(self):
        if not self.sequence:return
        if expire_copy(self.sequence):
            self.sequence=0
        elif self.retries:
            self.retries-=1
            self.timer.start(200)

private_clipboard=PrivateClipboard()

class SecretDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.idle=QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.setTimerType(Qt.PreciseTimer)
        self.idle.setInterval(5*60*1000)
        self.idle.timeout.connect(self.reject)

    def eventFilter(self,obj,event):
        if event.spontaneous() and event.type() in (
            QEvent.KeyPress,QEvent.MouseButtonPress,QEvent.MouseMove,
            QEvent.Wheel,QEvent.TouchBegin,QEvent.TouchUpdate):
            self.idle.start()
        return False

    def display(self):
        for widget in [self]+self.findChildren(QWidget):
            widget.setMouseTracking(True)
            widget.installEventFilter(self)
        self.idle.start()
        try:self.exec()
        finally:self.idle.stop()


def verify_windows(owner,purpose):
    proof=Consent(int(owner.winId()),purpose,bool(LANG))
    deadline=monotonic()+120
    loop=QEventLoop()
    timer=QTimer()
    timer.timeout.connect(loop.quit)
    timer.start(80)
    try:
        while proof.pending():
            if monotonic()>=deadline or not isValid(owner) or not owner.isVisible():
                raise ValueError("0:verification")
            loop.exec(QEventLoop.ExcludeUserInputEvents)
        if not isValid(owner) or not owner.isVisible():
            raise ValueError("0:verification")
        return proof
    finally:
        timer.stop()


def password_manager(browser,fill=False,suggestion=None):
    def tr(ru,en):return en if LANG else ru
    title=tr("Менеджер паролей","Password manager")
    def notice(text):QMessageBox.information(QApplication.activeModalWidget() or browser,title,text)
    if os.name!="nt" or browser.private:
        return notice(tr("Открой обычное окно chrust в Windows.","Open a regular chrust window on Windows."))
    page=browser.tabs.currentWidget()
    origin=""
    if page and page.view:
        origin=PasswordBook.current_origin(bytes(page.url().toEncoded()).decode("ascii"))
    if fill and not origin.startswith("https://"):
        return notice(tr("Открой страницу входа по HTTPS.","Open an HTTPS sign-in page."))
    def failure(exc):
        notice(vault_message(str(exc),bool(LANG)))
    try:book=PasswordBook(PROFILE_FOLDER)
    except Exception as exc:return failure(exc)
    if fill:
        options=[(idx,user or tr("Без логина","No username")) for idx,host,user,name in book.entries() if host==origin]
        if not options:return notice(tr("Для этого сайта нет паролей. Основное меню → Менеджер паролей.","No passwords for this site. Open Menu → Password manager."))
        labels=[f"{n+1}   {user}" for n,(_,user) in enumerate(options)]
        prefix=None
        if suggestion:
            site,username,prefix=suggestion
            if site!=origin:return
            index=next((i for i,user in options if user==username),None)
            if index is None:return
        else:
            label,ok=QInputDialog.getItem(browser,title,tr("Заполнить на ","Fill on ")+origin,labels,0,False)
            if not ok:return
            index=options[labels.index(label)][0]
        if not isValid(page) or browser.tabs.currentWidget()!=page or page.page().isLoading():return
        try:
            navigation=page.navigation_id
            proof=verify_windows(browser,"fill")
            if not isValid(page) or browser.tabs.currentWidget()!=page or page.navigation_id!=navigation or page.page().isLoading():return
            script=book.fill_script(index,bytes(page.url().toEncoded()).decode("ascii"),proof,prefix)
            def done(result):
                if isValid(browser) and browser.tabs.currentWidget()==page:
                    browser.statusBar().showMessage(tr("Данные заполнены","Filled") if result is True else tr("Нет подходящей формы. Проверь адрес и очисти поля.","No suitable form. Check the address and clear the fields."),4000)
            page.page().runJavaScript(script,1,done)
        except Exception as exc:failure(exc)
        return
    dialog,search,listing,tools,count=vault_dialog(browser,bool(LANG))
    caption(dialog,browser.network.dark)
    def refresh(*_):
        vault_results(book,listing,search,count,remove,export,bool(LANG))
    def confirm(counts):
        choice=confirm_logins(dialog,counts,bool(LANG))
        if not choice:return book.cancel()
        book.commit(choice==2,verify_windows(dialog,"replace") if choice==2 else None)
        refresh()
    def add():
        try:
            values=edit_login(dialog,origin,bool(LANG))
            if values:confirm(book.stage_login(*values))
        except Exception as exc:failure(exc)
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
            try:book.export_csv(Path(path),verify_windows(dialog,"export"))
            except Exception as exc:failure(exc)
            else:notice(tr("CSV сохранён без шифрования.","Unencrypted CSV saved."))
    def delete():
        item=listing.currentItem()
        if not item:return
        if QMessageBox.question(dialog,title,tr("Удалить выбранную запись?","Delete selected login?"),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:book.remove(item.data(Qt.UserRole),verify_windows(dialog,"delete"));refresh()
        except Exception as exc:failure(exc)
    def show_login(item):
        index=item.data(Qt.UserRole)
        try:
            proof=verify_windows(dialog,"view")
            username,secret=book.reveal_login(index,proof)
        except Exception as exc:return failure(exc)
        popup=SecretDialog(dialog)
        popup.setWindowTitle(tr("Сохранённый пароль","Saved password"))
        popup.setMinimumWidth(420)
        layout=QVBoxLayout(popup)
        site=QLabel()
        site.setTextFormat(Qt.PlainText)
        site.setWordWrap(True)
        site.setText(item.text())
        layout.addWidget(site)
        status=QLabel()
        status.setObjectName("hint")
        def copy_value(value):
            try:private_clipboard.put(popup,value)
            except RuntimeError:
                status.setText(tr("Буфер занят. Попробуйте ещё раз.","Clipboard busy. Try again."))
                return
            status.setText(tr("Скопировано · автоочистка через 30 секунд","Copied · clears in 30 seconds"))
        def row(label,text):
            line=QHBoxLayout()
            field=QLineEdit()
            field.setMaxLength(65536)
            field.setReadOnly(True)
            field.setText(text)
            field.setContextMenuPolicy(Qt.NoContextMenu)
            field.setFocusPolicy(Qt.NoFocus)
            button=QPushButton(label)
            button.setEnabled(bool(text))
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False:copy_value(field.text()))
            line.addWidget(field,1)
            line.addWidget(button)
            layout.addLayout(line)
            return field
        login_field=row(tr("Скопировать логин","Copy username"),username)
        field=row(tr("Скопировать пароль","Copy password"),secret)
        del username,secret
        layout.addWidget(status)
        hint=QLabel(tr("Скроется через 5 минут бездействия или при смене приложения.","Hidden after 5 minutes of inactivity or when switching apps."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        close=QPushButton(tr("Закрыть","Close"))
        close.clicked.connect(popup.accept)
        layout.addWidget(close)
        def hide_secret(state):
            if state!=Qt.ApplicationActive:popup.reject()
        app.applicationStateChanged.connect(hide_secret)
        try:popup.display()
        finally:
            app.applicationStateChanged.disconnect(hide_secret)
            login_field.clear()
            field.clear()
            popup.deleteLater()
    def open_selected(*_):
        item=listing.currentItem()
        if item is not None:show_login(item)
    listing.itemClicked.connect(open_selected)
    enter=QShortcut(QKeySequence("Return"),listing)
    enter.setContext(Qt.WidgetShortcut)
    enter.activated.connect(lambda:show_login(listing.currentItem()) if listing.currentItem() else None)
    export,remove=vault_buttons(tools,add,import_csv,export_csv,delete,bool(LANG))
    show=QPushButton(tr("Показать пароль","Show password"))
    show.setObjectName("primary")
    show.setAutoDefault(False)
    show.setEnabled(False)
    show.clicked.connect(open_selected)
    dialog.layout().insertWidget(dialog.layout().count()-1,show)
    listing.currentRowChanged.connect(lambda i:show.setEnabled(i>=0))
    listing.currentRowChanged.connect(lambda i:remove.setEnabled(i>=0))
    search.textChanged.connect(refresh)
    refresh()
    reveal(listing)
    dialog.exec()
    book=None
    dialog.deleteLater()
