import os
from pathlib import Path
from PySide6.QtWidgets import QMenu, QMessageBox
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage
from PySide6.QtCore import QUrl, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                               QToolBar, QLineEdit, QPushButton)
from PySide6.QtWebEngineWidgets import QWebEngineView


from PySide6.QtCore import Qt, QStandardPaths
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QDockWidget, QFileDialog, QScrollArea)


from PySide6.QtCore import QSettings
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWidgets import QDialog, QCheckBox
import mmap


class DomainList:
    def __init__(self):
        with open("src/domains.txt", "rb") as f:
            self.data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

    def contains(self, name):
        key = name.encode("ascii")
        lo, hi = 0, len(self.data)
        while lo < hi:
            mid = (lo + hi) // 2
            start = self.data.rfind(b"\n", lo, mid) + 1
            start = max(start, lo)
            end = self.data.find(b"\n", mid)
            value = self.data[start:end]
            if value == key:
                return True
            if value < key:
                lo = end + 1
            else:
                hi = start
        return False

    def match(self, url):
        name = bytes(QUrl.toAce(url.host())).decode("ascii").lower().rstrip(".")
        while "." in name:
            if self.contains(name):
                return name
            name = name.split(".", 1)[1]
        return ""


class Network(QDialog):
    def __init__(self, browser, folder):
        super().__init__(browser)
        self.setWindowTitle("Настройки · Сеть")
        self.setMinimumWidth(440)
        self.original = QNetworkProxy.applicationProxy()
        self.store = QSettings(str(folder/"network.ini"), QSettings.IniFormat) if folder else None
        self.active = False
        self.raw = ""
        self.button = QPushButton("⚙", browser)
        self.button.setToolTip("Настройки сети")
        self.button.clicked.connect(lambda: self.edit())
        layout = QVBoxLayout(self)
        self.switch = QCheckBox("Обход блокировок в России")
        self.switch.setStyleSheet("""
            QCheckBox {font-size:16px; font-weight:bold; spacing:12px}
            QCheckBox::indicator {width:34px; height:16px; border-radius:10px;
            background:#8995a5; border:2px solid #8995a5; border-left:16px solid white}
            QCheckBox::indicator:checked {background:#148468; border:2px solid #148468;
            border-right:16px solid white}
        """)
        layout.addWidget(self.switch)
        layout.addWidget(QLabel("Доверенный прокси HTTP или SOCKS5 без авторизации"))
        self.address = QLineEdit()
        self.address.setPlaceholderText("socks5://127.0.0.1:1080")
        layout.addWidget(self.address)
        note = QLabel("Укажите собственный работающий прокси. Через него будут идти новые подключения всех вкладок. Оператор видит адреса сайтов и незашифрованный HTTP-трафик. Локальные адреса могут идти напрямую.")
        note.setWordWrap(True)
        layout.addWidget(note)
        save = QPushButton("Применить")
        save.clicked.connect(self.apply)
        layout.addWidget(save)
        if self.store:
            self.raw = self.store.value("server", "")
            if self.store.value("enabled", False, type=bool) and endpoint(self.raw):
                self.route(True, self.raw)

    def route(self, enabled, raw):
        proxy = self.original
        if enabled:
            scheme, host, port = endpoint(raw)
            kind = QNetworkProxy.Socks5Proxy if scheme == "socks5" else QNetworkProxy.HttpProxy
            proxy = QNetworkProxy(kind, host, port)
        QNetworkProxy.setApplicationProxy(proxy)
        self.active, self.raw = enabled, raw
        if hasattr(self.parent(), "engine"):
            self.probe = QWebEnginePage(self.parent().engine, self)
            self.probe.loadFinished.connect(self.probe.deleteLater)
            self.probe.setUrl(QUrl("http://127.0.0.1:0/"))
        self.button.setText("⚙ Прокси" if enabled else "⚙")

    def apply(self):
        raw = self.address.text().strip()
        enabled = self.switch.isChecked()
        if (enabled or raw) and not endpoint(raw):
            QMessageBox.warning(self, "Проверьте адрес", "Пример формата — socks5://127.0.0.1:1080 или http://proxy.example:8080")
            return
        self.route(enabled, raw)
        if self.store:
            self.store.setValue("server", raw)
            self.store.setValue("enabled", enabled)
            self.store.sync()
        self.accept()

    def edit(self, suggest=False):
        self.address.setText(self.raw)
        self.switch.setChecked(suggest or self.active)
        return self.exec() == QDialog.Accepted


class Failure(QWidget):
    def __init__(self, tab, browser):
        super().__init__(tab)
        self.hide()
        self.setAutoFillBackground(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 15, 40, 15)
        layout.addStretch()
        self.details = QLabel()
        self.details.setTextFormat(Qt.PlainText)
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.details)
        self.offer = QPushButton()
        layout.addWidget(self.offer)
        retry = QPushButton("Повторить")
        layout.addWidget(retry)
        dismiss = QPushButton("Показать ответ сайта")
        layout.addWidget(dismiss)
        dismiss.clicked.connect(self.hide)
        layout.addStretch()

        def again():
            tab.setUrl(self.target)

        def configure():
            if browser.network.edit(True):
                QTimer.singleShot(500, again)

        retry.clicked.connect(again)
        self.offer.clicked.connect(configure)

        def changed(info):
            state = info.status().name
            if state == "LoadStartedStatus":
                self.hide()
                return
            code = info.errorCode()
            if state != "LoadFailedStatus" and not (state == "LoadSucceededStatus" and code in (403,451)):
                return
            if info.url().scheme() not in ("http", "https"):
                return
            self.target = info.url()
            reason, possible = diagnosis(info.errorDomain().name, code)
            match = browser.domains.match(self.target)
            text = f"Не удалось открыть {self.target.host()}\n{info.errorString()} ({code})\n\n{reason}"
            if match:
                text += f"\n\nВ списке AntiFilter найден домен {match}. Это не доказывает причину сбоя."
            if possible:
                text += "\n\nВозможна сетевая блокировка. "
                text += ("Прокси включён. Проверьте его настройки." if browser.network.active
                         else "Попробуйте включить обход через доверенный прокси.")
            self.details.setText(text)
            self.offer.setVisible(possible)
            self.offer.setText("Проверить настройки прокси" if browser.network.active else "Включить обход и повторить…")
            self.setGeometry(tab.rect())
            self.show()
            self.raise_()
        tab.page().loadingChanged.connect(changed)


class Tab(QWebEngineView):
    def __init__(self, browser):
        super().__init__(browser.tabs)
        self.setPage(QWebEnginePage(browser.engine, self))
        self.home = QWidget(self)
        self.home.setObjectName("home")
        self.home.setStyleSheet("""
            #home {background: #f3f6fb}
            #home QLabel {color: #193958; font-size: 38px; font-weight: bold}
            #home QPushButton {background: white; padding: 2px 18px; font-size: 14px}
            #home QPushButton:hover {background: #dceaff}
        """)
        layout = QVBoxLayout(self.home)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(18)
        title = QLabel("✦  Искра")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        search = QLineEdit()
        search.setMinimumWidth(310)
        search.setPlaceholderText("Поиск DuckDuckGo или адрес сайта")
        layout.addWidget(search)

        def submit():
            browser.address.setText(search.text())
            action(browser, "go", -1)

        search.returnPressed.connect(submit)
        for url, _ in browser.data.bookmarks[:4]:
            link = QPushButton(QUrl(url).host())
            link.setToolTip(url)
            link.clicked.connect(lambda checked=False, u=url: self.setUrl(QUrl(u)))
            layout.addWidget(link)
        if browser.data.session:
            restore = QPushButton("Открыть прошлый сеанс")
            restore.clicked.connect(browser.restore)
            layout.addWidget(restore)
        self.failure = Failure(self, browser)
        self.urlChanged.connect(lambda url: self.home.setVisible(url.isEmpty()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "home"):
            self.home.setGeometry(self.rect())
            self.home.raise_()
        if hasattr(self, "failure"):
            self.failure.setGeometry(self.rect())
            self.failure.raise_()


class Downloads(QDockWidget):
    def __init__(self, browser):
        super().__init__("Загрузки", browser)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        self.rows = QVBoxLayout(body)
        self.rows.addStretch()
        self.empty = QLabel("Загрузок пока нет")
        self.rows.insertWidget(0, self.empty)
        scroll.setWidget(body)
        self.setWidget(scroll)
        browser.addDockWidget(Qt.BottomDockWidgetArea, self)
        self.hide()
        browser.engine.downloadRequested.connect(self.request)
        QShortcut(QKeySequence("Ctrl+J"), browser).activated.connect(self.toggle)

    def toggle(self):
        self.setVisible(not self.isVisible())

    def choose(self, suggested):
        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        return QFileDialog.getSaveFileName(self, "Сохранить файл", str(Path(folder)/suggested))[0]

    def request(self, job):
        selected = self.choose(filename(job.suggestedFileName()))
        if not selected:
            job.cancel()
            return
        path = Path(selected)
        job.setDownloadDirectory(str(path.parent))
        job.setDownloadFileName(path.name)
        row = QHBoxLayout()
        label = QLabel(path.name)
        label.setTextFormat(Qt.PlainText)
        label.setToolTip(str(path))
        status = QLabel()
        cancel = QPushButton("Отменить")
        cancel.clicked.connect(job.cancel)
        row.addWidget(label, 1)
        row.addWidget(status)
        row.addWidget(cancel)
        self.rows.insertLayout(0, row)
        self.empty.hide()
        self.show()

        def update(*args):
            state = job.state().name
            text = {"DownloadCompleted": "Готово", "DownloadCancelled": "Отменено",
                    "DownloadInterrupted": "Ошибка — " + job.interruptReasonString()}.get(state)
            cancel.setVisible(text is None)
            status.setText(text or progress(job.receivedBytes(), job.totalBytes()))

        job.receivedBytesChanged.connect(update)
        job.stateChanged.connect(update)
        job.accept()
        update()


class Browser(QMainWindow):
    url = QUrl

    def __init__(self):
        super().__init__()
        private = bool(os.getenv("ISKRA_PRIVATE"))
        folder = Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share") / "iskra"
        self.data = Profile(None if private else folder / "profile.json")
        self.domains = DomainList()
        self.network = Network(self, None if private else folder)
        self.engine = QWebEngineProfile(self) if private else QWebEngineProfile.defaultProfile()
        self.setWindowTitle("Искра · Приватное окно" if private else "Искра")
        self.resize(1160, 780)
        self.tabs = QTabWidget()
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.setCentralWidget(self.tabs)
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        for key, label, shortcut, hint in [
            ("back", "←", "Alt+Left", "Назад"),
            ("forward", "→", "Alt+Right", "Вперёд"),
            ("reload", "↻", "Ctrl+R", "Обновить"),
            ("new", "+", "Ctrl+T", "Новая вкладка"),
        ]:
            button = QPushButton(label)
            setattr(self, key, button)
            button.setToolTip(f"{hint} ({shortcut})")
            button.setShortcut(QKeySequence(shortcut))
            button.clicked.connect(lambda checked=False, cmd=key: action(self, cmd, -1))
            bar.addWidget(button)
        self.address = QLineEdit()
        self.address.setPlaceholderText("Введите адрес или запрос для DuckDuckGo")
        bar.addWidget(self.address)
        self.star = QPushButton("☆")
        self.star.setToolTip("Добавить или убрать закладку (Ctrl+D)")
        self.star.clicked.connect(self.bookmark)
        bar.addWidget(self.star)
        self.downloads = Downloads(self)
        button = QPushButton("↓")
        button.setToolTip("Загрузки (Ctrl+J)")
        button.clicked.connect(self.downloads.toggle)
        bar.addWidget(button)
        bar.addWidget(self.network.button)
        self.library = QMenu(self)
        self.library.aboutToShow.connect(self.populate)
        menu = QPushButton("☰")
        menu.setToolTip("Закладки, история и вкладки")
        menu.setMenu(self.library)
        bar.addWidget(menu)
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(self.bookmark)
        QShortcut(QKeySequence("Ctrl+H"), self).activated.connect(menu.showMenu)
        self.address.returnPressed.connect(lambda: action(self, "go", -1))
        self.tabs.currentChanged.connect(self.refresh)
        self.tabs.tabCloseRequested.connect(lambda i: action(self, "close", i))
        for keys, cmd in [("Ctrl+L", "focus"), ("Ctrl+W", "close")]:
            QShortcut(QKeySequence(keys), self).activated.connect(
                lambda cmd=cmd: action(self, cmd, -1))
        self.setStyleSheet("""
            QToolBar {background:#e8eef5; padding:6px; spacing:4px}
            QPushButton {border:none; border-radius:15px; color:#183451;
                         font-size:21px; min-width:32px; min-height:32px}
            QPushButton:hover {background:#c9d9ec}
            QPushButton:disabled {color:#96a5b7}
            QLineEdit {background:white; color:#183451; padding:8px 14px;
                       border:2px solid transparent; border-radius:17px}
            QLineEdit:focus {border-color:#3076da}
            QTabBar::tab {padding:8px 16px; background:#e8eef5; color:#183451}
            QTabBar::tab:selected {background:white}
        """)
        action(self, "new", -1)

    def refresh(self, *args):
        page = self.tabs.currentWidget()
        if page:
            self.address.setText(page.url().toString())
            loaded = not page.url().isEmpty()
            self.back.setEnabled(loaded)
            self.forward.setEnabled(loaded)
        self.update_star()

    def update_star(self):
        page = self.tabs.currentWidget()
        url = page.url() if page else QUrl()
        self.star.setEnabled(url.scheme() in ("http", "https"))
        self.star.setText("★" if self.data.marked(url.toString()) else "☆")

    def save(self, method, *args):
        try:
            method(*args)
        except OSError as error:
            self.statusBar().showMessage(f"Не удалось сохранить профиль — {error}", 10000)

    def bookmark(self):
        page = self.tabs.currentWidget()
        if page:
            self.save(self.data.toggle, page.url().toString(), page.title())
            self.update_star()

    def open_url(self, url):
        action(self, "new", -1)
        self.tabs.currentWidget().setUrl(QUrl(url))

    def restore(self):
        for url in self.data.session:
            self.open_url(url)

    def populate(self):
        self.library.clear()
        self.library.addAction("Настройки сети").triggered.connect(lambda: self.network.edit())
        for heading, entries in [("Закладки", self.data.bookmarks),
                                 ("История", self.data.history)]:
            group = self.library.addMenu(heading)
            if not entries:
                group.addAction("Пока пусто").setEnabled(False)
            for url, title in entries:
                label = f"{QUrl(url).host()}  ·  {title or url}"[:72]
                item = group.addAction(label.replace("&", "&&"))
                item.setStatusTip(url)
                item.triggered.connect(lambda checked=False, u=url: self.open_url(u))
        restore = self.library.addAction("Открыть вкладки прошлого сеанса")
        restore.setEnabled(bool(self.data.session))
        restore.triggered.connect(self.restore)
        clear = self.library.addAction("Очистить историю и прошлый сеанс")
        clear.triggered.connect(self.clear)

    def clear(self):
        if QMessageBox.question(self, "Искра", "Удалить историю и список прошлого сеанса?") == QMessageBox.Yes:
            self.save(self.data.clear_history)

    def closeEvent(self, event):
        urls = [self.tabs.widget(i).url().toString() for i in range(self.tabs.count())]
        self.save(self.data.remember, urls)
        super().closeEvent(event)

    def make_page(self):
        page = Tab(self)

        def title(text):
            i = self.tabs.indexOf(page)
            if i >= 0:
                self.tabs.setTabText(i, text[:32].replace("&", "&&") or "Новая вкладка")

        def sync(*args):
            if page == self.tabs.currentWidget():
                self.refresh()

        def finished(ok):
            if ok:
                self.save(self.data.visit, page.url().toString(), page.title())
            if page == self.tabs.currentWidget() and not self.address.isModified():
                self.refresh()

        page.titleChanged.connect(title)
        page.urlChanged.connect(sync)
        page.loadFinished.connect(finished)
        return page


if os.getenv("ISKRA_TEST"):
    from tempfile import TemporaryDirectory
    test_dir = TemporaryDirectory()
    os.environ["XDG_DATA_HOME"] = test_dir.name
    os.environ["XDG_CACHE_HOME"] = test_dir.name

app = QApplication(["iskra"])
if os.name == "nt":
    import sys
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = sys.stderr
window = Browser()
window.show()
if os.getenv("ISKRA_TEST"):
    page = window.tabs.currentWidget()
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "http://iskra.test/check":
                server.proxied = True
            self.send_response(451 if self.path == "/restricted" else 200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<title>Test</title><p>OK</p>")

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    QTimer.singleShot(10000, app.quit)
    passed = False

    def verify(ok):
        global passed
        assert ok and page.title() == "Test"
        assert page.home.isHidden()
        window.bookmark()
        assert window.data.marked(url)
        assert bool(window.data.history) != bool(os.getenv("ISKRA_PRIVATE"))
        window.populate()
        action(window, "new", -1)
        assert window.tabs.count() == 2 and not window.address.text()
        assert window.tabs.currentWidget().home.isVisible()
        action(window, "close", -1)
        assert window.tabs.currentWidget() == page and window.address.text() == url
        output = Path(test_dir.name)/"result.bin"
        window.downloads.choose = lambda suggested: str(output)
        def done(job):
            def check():
                if job.isFinished():
                    assert output.read_bytes() == b"<title>Test</title><p>OK</p>"
                    assert window.downloads.isVisible()
                    assert window.downloads.rows.itemAt(0).layout().itemAt(1).widget().text() == "Готово"
                    QTimer.singleShot(0, network_test)
            job.isFinishedChanged.connect(check)
            QTimer.singleShot(0, check)
        window.engine.downloadRequested.connect(done)
        page.page().download(QUrl(url+"file"), "result.bin")

    def network_test():
        assert window.domains.match(QUrl("https://www.instagram.com/"))
        assert not window.domains.match(QUrl("https://instagram.com.invalid/"))
        action(window, "new", -1)
        test = window.tabs.currentWidget()

        def restricted(ok):
            test.loadFinished.disconnect(restricted)
            QTimer.singleShot(100, configure)

        def configure():
            assert test.failure.isVisible(), test.failure.details.text()
            assert "451" in test.failure.details.text() and test.failure.offer.isVisible()
            net = window.network
            net.address.setText(url.rstrip("/"))
            net.switch.setChecked(True)
            net.apply()
            test.loadFinished.connect(routed)
            QTimer.singleShot(600, lambda: test.setUrl(QUrl("http://iskra.test/check")))

        def routed(ok):
            assert ok and server.proxied
            assert not test.failure.isVisible()
            window.network.switch.setChecked(False)
            window.network.apply()
            action(window, "close", -1)
            finish()

        test.loadFinished.connect(restricted)
        test.setUrl(QUrl(url+"restricted"))

    def finish():
        global passed
        window.close()
        if not os.getenv("ISKRA_PRIVATE"):
            saved = Profile(Path(os.environ["XDG_DATA_HOME"])/"iskra/profile.json")
            assert saved.session == [url] and saved.marked(url)
        passed = True
        print("OK", flush=True)
        app.quit()

    page.loadFinished.connect(verify)
    field = page.home.findChild(QLineEdit)
    field.setText(url)
    field.returnPressed.emit()
app.exec()
if os.getenv("ISKRA_TEST") and not passed:
    raise RuntimeError("Browser test failed")
window.tabs.clear()
del window
