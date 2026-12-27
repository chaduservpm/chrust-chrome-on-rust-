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


from PySide6.QtWidgets import QComboBox, QTabBar, QFormLayout, QSpinBox
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from time import monotonic

SERVERS = [('US', 'socks5://208.102.51.6:58208'), ('KR', 'socks5://121.169.46.116:1090'), ('MN', 'socks5://103.197.241.209:1080'), ('JP', 'socks5://101.36.104.239:10808'), ('HK', 'socks5://123.58.219.171:10808'), ('DE', 'socks5://47.245.165.201:1080'), ('BD', 'socks5://202.91.41.102:1080'), ('PH', 'socks5://103.239.201.50:58765'), ('ZA', 'socks5://168.253.92.93:10808'), ('NL', 'socks5://217.12.209.4:1080')]


def proxy_for(raw):
    scheme, host, port = endpoint(raw)
    kind = QNetworkProxy.Socks5Proxy if scheme == "socks5" else QNetworkProxy.HttpProxy
    return QNetworkProxy(kind, host, port)


class ProxyList(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.pending = {}
        box = QVBoxLayout(self)
        self.items = QComboBox()
        self.status = [("Not checked" if LANG else "не проверен")] * len(SERVERS)
        for i, (country, raw) in enumerate(SERVERS):
            self.items.addItem("")
            self.update_row(i)
        self.items.activated.connect(self.select)
        box.addWidget(self.items)
        row = QHBoxLayout()
        box.addLayout(row)
        for title, handler in [(("Select" if LANG else "Выбрать"), self.select), (("Check address" if LANG else "Проверить адрес"), self.one),
                               (("Check all 10" if LANG else "Проверить все 10"), self.all)]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, fn=handler: fn())
            row.addWidget(button)
        self.result = QLabel(("The test sends a request to Google through the selected proxy." if LANG else "Проверка отправит запрос к Google через выбранный прокси."))
        self.result.setWordWrap(True)
        box.addWidget(self.result)

    def update_row(self, i):
        country, raw = SERVERS[i]
        self.items.setItemText(i, f"{country}    {raw}    ·    {self.status[i]}")

    def select(self, *args):
        i = self.items.currentIndex()
        self.settings.address.setText(SERVERS[i][1])
        self.result.setText(self.status[i])

    def one(self):
        raw = self.settings.address.text().strip()
        if not raw:
            self.select()
            raw = self.settings.address.text()
        if not endpoint(raw):
            self.result.setText(("Check proxy address and port" if LANG else "Проверьте адрес и порт прокси"))
            return
        self.check(raw)

    def all(self):
        for _, raw in SERVERS:
            self.check(raw)

    def show_status(self, raw, text):
        for i, (_, addr) in enumerate(SERVERS):
            if raw == addr:
                self.status[i] = text
                self.update_row(i)
        if self.pending:
            self.result.setText(f"Идёт проверка. Осталось {len(self.pending)}")
        elif raw == self.settings.address.text().strip():
            self.result.setText(f"{raw} — {text}")
        else:
            count = sum(x.startswith(("Working" if LANG else "Работает")) for x in self.status)
            self.result.setText(f"Работают {count} из 10. Результаты доступны в списке.")

    def check(self, raw):
        if raw in self.pending:
            return
        manager = QNetworkAccessManager(self)
        manager.setProxy(proxy_for(raw))
        self.pending[raw] = manager
        self.show_status(raw, ("Testing…" if LANG else "Проверка…"))
        request = QNetworkRequest(QUrl("https://www.google.com/generate_204"))
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        started = monotonic()
        reply = manager.get(request)
        timer = QTimer(reply)
        timer.setSingleShot(True)
        timer.timeout.connect(reply.abort)
        timer.start(9000)

        def finish():
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            ok = status == 204 and reply.error().value == 0
            elapsed = int(1000 * (monotonic() - started))
            msg = f"Работает · {elapsed} мс" if ok else ("Working · {elapsed} ms" if LANG else "Не отвечает") if not timer.isActive() else ("Timed out" if LANG else "Ошибка подключения")
            timer.stop()
            self.pending.pop(raw)
            self.show_status(raw, msg)
            manager.deleteLater()

        reply.finished.connect(finish)


def theme(dark):
    bg, fg, field, strip, hover, accent = (
        ("#202124", "#e8eaed", "#303134", "#17181a", "#404348", "#8ab4f8") if dark else
        ("#ffffff", "#202124", "#f0f3f8", "#dce6f6", "#e4eaf3", "#1967d2"))
    return f"""
    QMainWindow, QDialog, QWidget#home, QMenu, QAbstractItemView, QDockWidget {{
        background:{bg}; color:{fg}; font-size:14px; }}
    QLabel, QCheckBox, QGroupBox {{ color:{fg}; }}
    QToolBar {{background:{bg}; border:none; spacing:4px; padding:5px 10px}}
    #strip, QTabBar {{background:{strip};}}
    QTabBar::tab {{background:transparent; color:{fg}; padding:9px 13px;
        min-width:115px; max-width:205px; border-top-left-radius:13px; border-top-right-radius:13px}}
    QTabBar::tab:hover {{background:{hover}}}
    QTabBar::tab:selected {{background:{bg}}}
    QTabWidget::pane {{border:0}}
    QPushButton {{background:{field}; color:{fg}; border:0; border-radius:15px; padding:7px 14px; font-size:14px}}
    QToolBar QPushButton, #strip QPushButton {{background:transparent; font-size:21px; padding:0 4px; min-width:26px; min-height:34px}}
    QPushButton:hover, QToolBar QPushButton:hover, #strip QPushButton:hover, QMenu::item:selected {{background:{hover}}}
    QPushButton:disabled {{color:#8f969e}}
    QPushButton::menu-indicator {{image:none}}
    QLineEdit, QComboBox, QSpinBox {{background:{field}; color:{fg}; padding:7px 14px;
        border:2px solid transparent; border-radius:17px; font-size:14px}}
    QLineEdit:focus {{border-color:{accent}; background:{bg}}}
    QLineEdit#search {{border-radius:24px; padding:13px 22px; font-size:16px}}
    QMenu::item {{padding:8px 24px}}
    QPushButton#primary {{background:#1967d2; color:white; padding:10px 24px}}
    QDialog QTabWidget::pane {{padding:10px; background:{bg}}}
    """


class Network(QDialog):
    def __init__(self, browser, folder):
        super().__init__(browser)
        self.setWindowTitle(("Settings" if LANG else "Настройки"))
        self.resize(610, 520)
        self.original = QNetworkProxy.applicationProxy()
        self.store = QSettings(str(folder/"network.ini"), QSettings.IniFormat) if folder else None
        self.active = False
        self.raw = ""
        self.button = QPushButton("⚙", browser)
        self.button.setToolTip(("Settings" if LANG else "Настройки"))
        self.button.clicked.connect(lambda: self.edit())
        layout = QVBoxLayout(self)
        outer = layout
        self.sections = QTabWidget()
        outer.addWidget(self.sections)
        general, proxies = QWidget(), QWidget()
        self.sections.addTab(general, ("General" if LANG else "Основные"))
        self.sections.addTab(proxies, ("Proxy" if LANG else "Прокси"))
        form = QFormLayout(general)
        form.setSpacing(18)
        self.provider = QComboBox()
        self.provider.addItems(["Google", "DuckDuckGo", "Bing"])
        self.language = QComboBox()
        self.language.addItems(["Русский", "English"])
        self.scale = QSpinBox()
        self.scale.setRange(50, 200)
        self.scale.setSingleStep(10)
        self.scale.setSuffix("%")
        self.night = QCheckBox(("Dark theme" if LANG else "Тёмная тема"))
        self.automatic = QCheckBox(("Check 10 proxies at startup and every hour" if LANG else "Проверять 10 прокси при запуске и каждый час"))
        form.addRow(("Search engine" if LANG else "Поисковая система"), self.provider)
        form.addRow(("Language after restart" if LANG else "Язык после перезапуска"), self.language)
        form.addRow(("Page zoom" if LANG else "Масштаб страниц"), self.scale)
        form.addRow(self.night)
        form.addRow(self.automatic)
        hint = QLabel(("Checks contact public proxies and Google. Operators can see your IP. Only you choose which proxy to use." if LANG else "Проверка подключается к публичным прокси и Google. Операторы прокси видят ваш IP. Выбор сервера остаётся за вами."))
        hint.setWordWrap(True)
        form.addRow(hint)
        self.timer = QTimer(self)
        self.timer.setInterval(3600000)
        self.engine_name = self.store.value("search", "Google") if self.store else "Google"
        self.dark = self.store.value("dark", False, type=bool) if self.store else False
        self.zoom = self.store.value("zoom", 100, type=int) if self.store else 100
        self.auto = self.store.value("auto", not bool(os.getenv("ISKRA_TEST")), type=bool) if self.store else False
        self.lang = LANG
        layout = QVBoxLayout(proxies)
        self.switch = QCheckBox(("Bypass restrictions in Russia" if LANG else "Обход блокировок в России"))
        self.switch.setStyleSheet("""
            QCheckBox {font-size:16px; font-weight:bold; spacing:12px}
            QCheckBox::indicator {width:34px; height:16px; border-radius:10px;
            background:#8995a5; border:2px solid #8995a5; border-left:16px solid white}
            QCheckBox::indicator:checked {background:#148468; border:2px solid #148468;
            border-right:16px solid white}
        """)
        layout.addWidget(self.switch)
        layout.addWidget(QLabel(("Trusted HTTP or SOCKS5 proxy without authentication" if LANG else "Доверенный прокси HTTP или SOCKS5 без авторизации")))
        self.address = QLineEdit()
        self.address.setPlaceholderText("socks5://127.0.0.1:1080")
        layout.addWidget(self.address)
        self.pool = ProxyList(self)
        self.timer.timeout.connect(self.pool.all)
        layout.addWidget(self.pool)
        self.schedule()
        note = QLabel(("Public Proxifly servers may see sites and HTTP traffic from all tabs. Avoid sensitive data. A successful test does not guarantee access to every site." if LANG else "Публичные серверы Proxifly могут видеть адреса сайтов и HTTP-трафик всех вкладок. Не используйте их для личных данных. Проверка не гарантирует доступ ко всем сайтам."))
        note.setWordWrap(True)
        layout.addWidget(note)
        save = QPushButton(("Apply" if LANG else "Применить"))
        save.clicked.connect(self.apply)
        save.setObjectName("primary")
        outer.addWidget(save)
        if self.store:
            self.raw = self.store.value("server", "")
            if self.store.value("enabled", False, type=bool) and endpoint(self.raw):
                self.route(True, self.raw)

    def schedule(self):
        if self.auto and not self.timer.isActive():
            self.timer.start()
            QTimer.singleShot(3000, lambda: self.auto and self.pool.all())
        elif not self.auto:
            self.timer.stop()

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
        self.button.setText(("⚙ Proxy" if LANG else "⚙ Прокси") if enabled else "⚙")

    def apply(self):
        raw = self.address.text().strip()
        enabled = self.switch.isChecked()
        if (enabled or raw) and not endpoint(raw):
            QMessageBox.warning(self, ("Check address" if LANG else "Проверьте адрес"), ("Example format — socks5://127.0.0.1:1080 or http://proxy.example:8080" if LANG else "Пример формата — socks5://127.0.0.1:1080 или http://proxy.example:8080"))
            return
        if (enabled, raw) != (self.active, self.raw):
            self.route(enabled, raw)
        self.engine_name = self.provider.currentText()
        self.lang = self.language.currentIndex()
        self.dark, self.zoom = self.night.isChecked(), self.scale.value()
        self.auto = self.automatic.isChecked()
        self.schedule()
        self.parent().configure()
        if self.store:
            for k, v in [("search", self.engine_name), ("dark", self.dark), ("zoom", self.zoom),
                         ("auto", self.auto), ("lang", self.lang)]:
                self.store.setValue(k, v)
            self.store.setValue("server", raw)
            self.store.setValue("enabled", enabled)
            self.store.sync()
        self.accept()

    def edit(self, suggest=False):
        self.sections.setCurrentIndex(int(suggest))
        self.language.setCurrentIndex(self.lang)
        self.provider.setCurrentText(self.engine_name)
        self.scale.setValue(self.zoom)
        self.night.setChecked(self.dark)
        self.automatic.setChecked(self.auto)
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
        retry = QPushButton(("Retry" if LANG else "Повторить"))
        layout.addWidget(retry)
        dismiss = QPushButton(("Show site response" if LANG else "Показать ответ сайта"))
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
            if LANG:
                reason = {403: "Access denied. Check sign-in and regional restrictions.", 451: "Unavailable for legal reasons.", 404: "Page not found.", -105: "Check spelling and DNS.", -106: "Check your internet connection.", -118: "Connection timed out."}.get(code, "Check the connection and site address. Do not ignore certificate warnings.")
            match = browser.domains.match(self.target)
            text = f"Не удалось открыть {self.target.host()}\n{info.errorString()} ({code})\n\n{reason}"
            if match:
                text += f"\n\nВ списке AntiFilter найден домен {match}. Это не доказывает причину сбоя."
            if possible:
                text += ("\n\nNetwork restrictions are possible. " if LANG else "\n\nВозможна сетевая блокировка. ")
                text += (("Proxy enabled. Check its settings." if LANG else "Прокси включён. Проверьте его настройки.") if browser.network.active
                         else ("Try connecting through a trusted proxy." if LANG else "Попробуйте включить обход через доверенный прокси."))
            self.details.setText(text)
            self.offer.setVisible(possible)
            self.offer.setText(("Check proxy settings" if LANG else "Проверить настройки прокси") if browser.network.active else ("Enable proxy and retry…" if LANG else "Включить обход и повторить…"))
            self.setGeometry(tab.rect())
            self.show()
            self.raise_()
        tab.page().loadingChanged.connect(changed)


class Tab(QWidget):
    def __init__(self, browser):
        super().__init__(browser.tabs)
        from PySide6.QtWidgets import QStackedLayout
        self.stack = QStackedLayout(self)
        self.view = QWebEngineView(self)
        self.view.setPage(QWebEnginePage(browser.engine, self.view))
        for name in ("url","page","title","setUrl","setZoomFactor","urlChanged","loadFinished",
                     "titleChanged","iconChanged","back","forward","reload"):
            setattr(self, name, getattr(self.view, name))
        self.setFocusProxy(self.view)
        self.home = QWidget(self)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.view)
        self.home.setObjectName("home")
        layout = QVBoxLayout(self.home)
        layout.setContentsMargins(26, 12, 26, 12)
        layout.addStretch(3)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.logo)
        layout.addSpacing(22)
        search = self.search = QLineEdit()
        search.setObjectName("search")
        search.setMaximumWidth(590)
        search.setMinimumWidth(280)
        search.setClearButtonEnabled(True)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(search, 8)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addSpacing(18)

        def submit():
            browser.address.setText(search.text())
            action(browser, "go", -1)

        search.returnPressed.connect(submit)
        links = QHBoxLayout()
        links.addStretch()
        for name, url in [("Gmail", "https://mail.google.com/"), ("YouTube", "https://www.youtube.com/"),
                          (("Maps" if LANG else "Карты"), "https://maps.google.com/"), (("Drive" if LANG else "Диск"), "https://drive.google.com/")]:
            button = QPushButton(name)
            button.clicked.connect(lambda checked=False, u=url: self.setUrl(QUrl(u)))
            links.addWidget(button)
        links.addStretch()
        layout.addLayout(links)
        if browser.data.session:
            restore = QPushButton(("Restore session" if LANG else "Открыть прошлый сеанс"))
            restore.clicked.connect(browser.restore)
            layout.addWidget(restore, alignment=Qt.AlignCenter)
        layout.addStretch(5)
        self.configure(browser)
        self.failure = Failure(self, browser)
        self.urlChanged.connect(lambda url: self.stack.setCurrentIndex(int(not url.isEmpty())))
        self.view.loadStarted.connect(lambda: self.stack.setCurrentIndex(1))

    def configure(self, browser):
        word = browser.network.engine_name
        colors = ["#4285f4","#ea4335","#fbbc05","#4285f4","#34a853","#ea4335"]
        letters = "".join(f'<span style="color:{colors[i%6]}">{c}</span>' for i,c in enumerate(word))
        self.logo.setText(f'<span style="font-size:72px;font-weight:600">{letters}</span>')
        self.search.setPlaceholderText(browser.address.placeholderText())
        self.setZoomFactor(browser.network.zoom/100)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "failure"):
            self.failure.setGeometry(self.rect())
            self.failure.raise_()


class Downloads(QDockWidget):
    def __init__(self, browser):
        super().__init__(("Downloads" if LANG else "Загрузки"), browser)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        self.rows = QVBoxLayout(body)
        self.rows.addStretch()
        self.empty = QLabel(("No downloads yet" if LANG else "Загрузок пока нет"))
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
        return QFileDialog.getSaveFileName(self, ("Save file" if LANG else "Сохранить файл"), str(Path(folder)/suggested))[0]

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
        cancel = QPushButton(("Cancel" if LANG else "Отменить"))
        cancel.clicked.connect(job.cancel)
        row.addWidget(label, 1)
        row.addWidget(status)
        row.addWidget(cancel)
        self.rows.insertLayout(0, row)
        self.empty.hide()
        self.show()

        def update(*args):
            state = job.state().name
            text = {"DownloadCompleted": ("Done" if LANG else "Готово"), "DownloadCancelled": ("Cancelled" if LANG else "Отменено"),
                    "DownloadInterrupted": ("Error — " if LANG else "Ошибка — ") + job.interruptReasonString()}.get(state)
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
        self.new_title = ("New tab" if LANG else "Новая вкладка")
        self.network = Network(self, None if private else folder)
        self.engine = QWebEngineProfile(self) if private else QWebEngineProfile.defaultProfile()
        self.setWindowTitle(("Iskra · Private window" if LANG else "Искра · Приватное окно") if private else ("Iskra" if LANG else "Искра"))
        self.resize(1160, 780)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.strip = QTabBar()
        self.strip.setExpanding(False)
        self.strip.setUsesScrollButtons(True)
        self.strip.setTabsClosable(True)
        self.strip.setMovable(True)
        self.strip.currentChanged.connect(self.tabs.setCurrentIndex)
        self.strip.tabCloseRequested.connect(lambda i: action(self, "close", i))
        self.strip.tabMoved.connect(lambda a,b: self.tabs.tabBar().moveTab(a,b))
        self.tabs.currentChanged.connect(self.strip.setCurrentIndex)
        top = QToolBar()
        top.setMovable(False)
        top.setObjectName("strip")
        top.addWidget(self.strip)
        self.addToolBar(top)
        self.addToolBarBreak()
        self.tabs.tabBar().hide()
        self.setCentralWidget(self.tabs)
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        for key, label, shortcut, hint in [
            ("back", "←", "Alt+Left", ("Back" if LANG else "Назад")),
            ("forward", "→", "Alt+Right", ("Forward" if LANG else "Вперёд")),
            ("reload", "↻", "Ctrl+R", ("Reload" if LANG else "Обновить")),
            ("new", "+", "Ctrl+T", ("New tab" if LANG else "Новая вкладка")),
        ]:
            button = QPushButton(label)
            setattr(self, key, button)
            button.setToolTip(f"{hint} ({shortcut})")
            button.setShortcut(QKeySequence(shortcut))
            button.clicked.connect(lambda checked=False, cmd=key: action(self, cmd, -1))
            (top if key == "new" else bar).addWidget(button)
        self.address = QLineEdit()

        bar.addWidget(self.address)
        self.star = QPushButton("☆")
        self.star.setToolTip(("Toggle bookmark (Ctrl+D)" if LANG else "Добавить или убрать закладку (Ctrl+D)"))
        self.star.clicked.connect(self.bookmark)
        bar.addWidget(self.star)
        self.downloads = Downloads(self)
        button = QPushButton("↓")
        button.setToolTip(("Downloads (Ctrl+J)" if LANG else "Загрузки (Ctrl+J)"))
        button.clicked.connect(self.downloads.toggle)
        bar.addWidget(button)
        bar.addWidget(self.network.button)
        self.library = QMenu(self)
        self.library.aboutToShow.connect(self.populate)
        menu = QPushButton("⋮")
        menu.setToolTip(("Bookmarks, history and tabs" if LANG else "Закладки, история и вкладки"))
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
        self.configure()
        action(self, "new", -1)

    def configure(self):
        self.setStyleSheet(theme(self.network.dark))
        self.provider = self.network.engine_name
        self.address.setPlaceholderText(("Search or type a web address · " if LANG else "Введите адрес или запрос для ") + self.provider)
        for i in range(self.tabs.count()):
            self.tabs.widget(i).configure(self)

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
        self.library.addAction(("Settings" if LANG else "Настройки")).triggered.connect(lambda: self.network.edit())
        for heading, entries in [(("Bookmarks" if LANG else "Закладки"), self.data.bookmarks),
                                 (("History" if LANG else "История"), self.data.history)]:
            group = self.library.addMenu(heading)
            if not entries:
                group.addAction(("Empty" if LANG else "Пока пусто")).setEnabled(False)
            for url, title in entries:
                label = f"{QUrl(url).host()}  ·  {title or url}"[:72]
                item = group.addAction(label.replace("&", "&&"))
                item.setStatusTip(url)
                item.triggered.connect(lambda checked=False, u=url: self.open_url(u))
        restore = self.library.addAction(("Restore previous tabs" if LANG else "Открыть вкладки прошлого сеанса"))
        restore.setEnabled(bool(self.data.session))
        restore.triggered.connect(self.restore)
        clear = self.library.addAction(("Clear history and previous session" if LANG else "Очистить историю и прошлый сеанс"))
        clear.triggered.connect(self.clear)

    def clear(self):
        if QMessageBox.question(self, ("Iskra" if LANG else "Искра"), ("Delete history and the previous session?" if LANG else "Удалить историю и список прошлого сеанса?")) == QMessageBox.Yes:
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
                self.strip.setTabText(i, text[:32].replace("&", "&&") or ("New tab" if LANG else "Новая вкладка"))

        def sync(*args):
            if page == self.tabs.currentWidget():
                self.refresh()

        def finished(ok):
            if ok:
                self.save(self.data.visit, page.url().toString(), page.title())
            if page == self.tabs.currentWidget() and not self.address.isModified():
                self.refresh()

        def icon(value):
            i = self.tabs.indexOf(page)
            if i >= 0:
                self.strip.setTabIcon(i, value)
        page.iconChanged.connect(icon)
        page.titleChanged.connect(title)
        page.urlChanged.connect(sync)
        page.loadFinished.connect(finished)
        return page


if os.getenv("ISKRA_TEST"):
    from tempfile import TemporaryDirectory
    test_dir = TemporaryDirectory()
    os.environ["XDG_DATA_HOME"] = test_dir.name
    os.environ["XDG_CACHE_HOME"] = test_dir.name

def language():
    if os.getenv("ISKRA_TEST_LANG") in ("ru", "en"):
        return int(os.environ["ISKRA_TEST_LANG"] == "en")
    import locale
    default = int(not (locale.getlocale()[0] or "").lower().startswith(("ru", "russian")))
    if os.name == "nt":
        default = int(QSettings(r"HKEY_CURRENT_USER\Software\Iskra", QSettings.NativeFormat).value("InstallerLanguage", "1049", type=str) == "1033")
    folder = Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share") / "iskra"
    return QSettings(str(folder/"network.ini"), QSettings.IniFormat).value("lang", default, type=int)


app = QApplication(["iskra"])
LANG = language()
if os.name == "nt":
    import sys
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = sys.stderr
window = Browser()
window.show()
if os.getenv("ISKRA_TEST"):
    assert len(SERVERS) == len(set(SERVERS)) == 10
    assert all(endpoint(server) for _,server in SERVERS)
    assert window.network.timer.interval() == 3600000
    assert window.provider == "Google" and window.strip.count() == 1
    assert not window.network.timer.isActive()
    assert window.new_title == ("New tab" if LANG else "Новая вкладка")
    window.network.auto = True
    window.network.schedule()
    assert window.network.timer.isActive()
    window.network.auto = False
    window.network.schedule()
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
    QTimer.singleShot(35000, app.quit)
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
                    assert window.downloads.rows.itemAt(0).layout().itemAt(1).widget().text() == ("Done" if LANG else "Готово")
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
            net.scale.setValue(100)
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
        assert window.strip.count() == 1
        global passed
        window.close()
        if not os.getenv("ISKRA_PRIVATE"):
            saved = Profile(Path(os.environ["XDG_DATA_HOME"])/"iskra/profile.json")
            assert saved.session == [url] and saved.marked(url)
        passed = True
        if os.getenv("ISKRA_REPORT"):
            Path(os.environ["ISKRA_REPORT"]).write_text("OK")
        if os.name != "nt":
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
