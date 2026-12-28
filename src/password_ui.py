# Loaded on demand, only for the regular Windows profile.
from PySide6.QtWidgets import QInputDialog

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
        notice(vault_message(str(exc),bool(LANG)))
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
    dialog,search,listing,tools,count=vault_dialog(browser,bool(LANG))
    caption(dialog,browser.network.dark)
    def refresh(*_):
        vault_results(book,listing,search,count,remove,export,bool(LANG))
    def confirm(counts):
        choice=confirm_logins(dialog,counts,bool(LANG))
        if not choice:return book.cancel()
        book.commit(choice==2)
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
            try:book.export_csv(Path(path))
            except Exception as exc:failure(exc)
            else:notice(tr("CSV сохранён без шифрования.","Unencrypted CSV saved."))
    def delete():
        item=listing.currentItem()
        if not item:return
        if QMessageBox.question(dialog,title,tr("Удалить выбранную запись?","Delete selected login?"),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:book.remove(item.data(Qt.UserRole));refresh()
        except Exception as exc:failure(exc)
    export,remove=vault_buttons(tools,add,import_csv,export_csv,delete,bool(LANG))
    listing.currentRowChanged.connect(lambda i:remove.setEnabled(i>=0))
    search.textChanged.connect(refresh)
    refresh()
    reveal(listing)
    dialog.exec()
    book=None
    dialog.deleteLater()
