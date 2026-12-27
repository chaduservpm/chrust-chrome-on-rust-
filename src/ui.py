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

from PySide6.QtGui import QIcon, QPainter, QColor, QPen, QPixmap, QFont
from PySide6.QtCore import QPoint, QSize, QRectF, QVariantAnimation
import ipaddress
import json

FEED = "https://proxylist.geonode.com/api/proxy-list?limit=100&page=1&sort_by=lastChecked&sort_type=desc"


def candidates(payload):
    result = []
    for item in payload["data"]:
        try:
            ip = ipaddress.IPv4Address(item["ip"])
            port = int(item["port"])
            country = item["country"]
            if not ip.is_global or ip.is_multicast or not 1 <= port <= 65535:
                continue
            if len(country) != 2 or not country.isascii() or not country.isalpha():
                continue
            protocols = item["protocols"]
            if "socks5" in protocols:
                scheme = "socks5"
            elif "http" in protocols or "https" in protocols:
                scheme = "http"
            else:
                continue
            result.append((float(item["upTime"]), country, f"{scheme}://{ip}:{port}"))
        except (ValueError, KeyError, TypeError):
            continue
    return [(cc, raw) for _, cc, raw in sorted(result, reverse=True)]


def status_label(ok, timeout, elapsed, en):
    if ok:
        return f"Working · {elapsed} ms" if en else f"Работает · {elapsed} мс"
    if timeout:
        return "Timed out" if en else "Нет ответа"
    return "Connection error" if en else "Ошибка подключения"


class Switch(QCheckBox):
    def __init__(self, label):
        super().__init__(label)
        self.setCursor(Qt.PointingHandCursor)
        self.position = 0.0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(145)
        self.slide.valueChanged.connect(self.move_thumb)
        self.toggled.connect(self.animate)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 74, 34)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def animate(self, on):
        self.slide.stop()
        self.slide.setStartValue(self.position)
        self.slide.setEndValue(float(on))
        self.slide.start()

    def move_thumb(self, value):
        self.position = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = (self.height()-24)/2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#535dea" if self.isChecked() else "#8994aa"))
        p.drawRoundedRect(QRectF(3, y, 44, 24), 12, 12)
        p.setBrush(Qt.white)
        p.drawEllipse(QRectF(6 + 20*self.position, y+3, 18, 18))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#8198ff"), 1.5))
            p.drawRoundedRect(QRectF(1, y-2, 48, 28), 14, 14)
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect().adjusted(59,0,0,0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


SERVERS = [('SG', 'http://62.146.235.9:8080'), ('US', 'socks5://71.78.199.161:1080'), ('PH', 'http://202.137.117.211:8080'), ('RU', 'socks5://95.188.64.220:1080'), ('MX', 'http://189.199.230.122:8080'), ('JP', 'socks5://43.165.128.27:10808'), ('ID', 'http://38.58.116.107:8080'), ('IN', 'socks5://123.136.128.178:1080'), ('ES', 'http://81.34.115.5:3128'), ('GB', 'socks5://82.163.195.174:1080')]


def proxy_for(raw):
    scheme, host, port = endpoint(raw)
    kind = QNetworkProxy.Socks5Proxy if scheme == "socks5" else QNetworkProxy.HttpProxy
    return QNetworkProxy(kind, host, port)


class ProxyList(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.pending = {}
        self.good = {}
        self.tried = {raw for _,raw in SERVERS}
        self.refreshing = self.fallback = False
        box = QVBoxLayout(self)
        self.items = QComboBox()
        self.status = [("Not checked" if LANG else "не проверен")] * len(SERVERS)
        for i, (country, raw) in enumerate(SERVERS):
            self.items.addItem("")
            self.update_row(i)
        self.items.activated.connect(self.select)
        self.items.setMaxVisibleItems(10)
        box.addWidget(self.items)
        row = QHBoxLayout()
        box.addLayout(row)
        for title, handler in [(("Fastest" if LANG else "Самый быстрый"), self.fastest), (("Check address" if LANG else "Проверить адрес"), self.one),
                               (("Refresh & test" if LANG else "Обновить и проверить"), self.refresh)]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, fn=handler: fn())
            if handler == self.fastest:
                self.best = button
            if handler == self.refresh:
                self.refresh_btn = button
            row.addWidget(button)
        self.result = QLabel("HTTPS test via Google or Cloudflare" if LANG else "Проверка HTTPS через Google или Cloudflare")
        self.result.setWordWrap(True)
        box.addWidget(self.result)

    def update_row(self, i):
        country, raw = SERVERS[i]
        self.items.setItemText(i, f"{country}    {raw}    ·    {self.status[i][:28]}")
        self.items.setItemData(i, self.status[i], Qt.ToolTipRole)

    def select(self, *args):
        i = self.items.currentIndex()
        self.settings.address.setText(SERVERS[i][1])
        self.settings.switch.setChecked(True)
        self.result.setText(self.status[i])

    def one(self):
        raw = self.settings.address.text().strip()
        if not raw and not self.settings.custom.isChecked():
            raw = SERVERS[self.items.currentIndex()][1]
            self.settings.address.setText(raw)
        if not endpoint(raw):
            self.result.setText(("Check proxy address and port" if LANG else "Проверьте адрес и порт прокси"))
            return
        self.check(raw)

    def cancel_checks(self):
        for manager in self.pending.values():
            manager.deleteLater()
        self.pending.clear()
        if self.refreshing:
            self.feed_manager.deleteLater()
            self.refreshing = False
        self.good.clear()

    def fastest(self):
        if self.pending or self.refreshing:
            self.result.setText("Wait for the test to finish" if LANG else "Дождитесь окончания проверки")
            return
        if not self.good:
            self.result.setText("No verified connection. Refresh the list." if LANG else "Нет проверенных подключений. Обновите список.")
            return
        raw = min(self.good, key=self.good.get)
        for i, (_, candidate) in enumerate(SERVERS):
            if candidate == raw:
                self.items.setCurrentIndex(i)
                break
        self.settings.address.setText(raw)
        self.settings.switch.setChecked(True)
        self.result.setText(("Press Apply to connect" if LANG else "Нажмите «Применить» для подключения") + f" · {self.good[raw]} ms")

    def refresh(self):
        if self.pending or self.refreshing or self.settings.exclusive:
            return
        self.refreshing = True
        self.result.setText("Updating from GeoNode…" if LANG else "Обновление из GeoNode…")
        self.feed_manager = QNetworkAccessManager(self)
        self.feed_manager.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        request = QNetworkRequest(QUrl(FEED))
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        reply = self.feed_manager.get(request)
        limit = QTimer(reply)
        limit.setSingleShot(True)
        limit.timeout.connect(reply.abort)
        limit.start(8000)

        def received():
            if not self.refreshing or self.settings.exclusive:
                return
            limit.stop()
            self.refreshing = False
            pool = []
            try:
                if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200 and reply.bytesAvailable() < 500000:
                    pool = candidates(json.loads(bytes(reply.readAll())))
            except (ValueError, KeyError, TypeError):
                pass
            self.feed_manager.deleteLater()
            keep = [entry for entry in SERVERS if entry[1] in self.good]
            for country, raw in pool:
                if len(keep) == 10:
                    break
                if raw not in self.tried and all(other != raw for _,other in keep):
                    keep.append((country,raw))
            self.fallback = not pool
            for entry in SERVERS:
                if len(keep) == 10:
                    break
                if entry not in keep:
                    keep.append(entry)
            SERVERS[:] = keep
            self.tried.update(raw for _,raw in keep)
            if len(self.tried) > 80:
                self.tried = set()
            self.all()

        reply.finished.connect(received)

    def all(self):
        if self.pending or self.refreshing or self.settings.exclusive:
            return
        self.good.clear()
        for _, raw in SERVERS:
            self.check(raw)

    def show_status(self, raw, text):
        for i, (_, addr) in enumerate(SERVERS):
            if raw == addr:
                self.status[i] = text
                self.update_row(i)
        if self.pending:
            self.result.setText(f"Checking · {len(self.pending)} left" if LANG else f"Идёт проверка · осталось {len(self.pending)}")
        elif raw == self.settings.address.text().strip():
            self.result.setText(f"{raw} — {text}")
        else:
            count = sum(addr in self.good for _,addr in SERVERS)
            self.result.setText((f"Working · {count} of 10" if LANG else f"Работают · {count} из 10") +
                                ((" · cached list" if LANG else " · сохранённый список") if self.fallback else ""))

    def check(self, raw, retry=False):
        if raw in self.pending or self.refreshing:
            return
        self.good.pop(raw, None)
        manager = QNetworkAccessManager(self)
        manager.setProxy(proxy_for(raw))
        self.pending[raw] = manager
        self.show_status(raw, ("Testing…" if LANG else "Проверка…"))
        request = QNetworkRequest(QUrl("https://cp.cloudflare.com/generate_204" if retry else "https://www.google.com/generate_204"))
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        started = monotonic()
        reply = manager.get(request)
        timer = QTimer(reply)
        timer.setSingleShot(True)
        timer.timeout.connect(reply.abort)
        timer.start(9000)

        def finish():
            if self.pending.get(raw) is not manager:
                return
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            ok = status == 204 and reply.error().value == 0
            elapsed = int(1000 * (monotonic() - started))
            msg = status_label(ok, not timer.isActive(), elapsed, LANG)
            if not ok and timer.isActive():
                msg = f"HTTP {status}" if status else reply.errorString()
            timer.stop()
            self.pending.pop(raw)
            manager.deleteLater()
            if not ok and not retry:
                self.check(raw, True)
                return
            if ok:
                self.good[raw] = elapsed
            self.show_status(raw, msg)

        reply.finished.connect(finish)


def caption(widget, dark):
    if os.name != "nt":
        return
    import ctypes
    hwnd = ctypes.c_void_p(int(widget.winId()))
    set_attr = ctypes.windll.dwmapi.DwmSetWindowAttribute
    def apply(key, value):
        data = ctypes.c_uint(value)
        return set_attr(hwnd, key, ctypes.byref(data), 4)
    if apply(20, int(dark)):
        apply(19, int(dark))
    # Windows 11 uses COLORREF (BGR). Windows 10 keeps its native accent.
    apply(35, 0x261916 if dark else 0xFCF8F6)
    apply(36, 0xFFF3F0 if dark else 0x412520)


def symbol(name, dark, highlight=False):
    strokes = {
        "back": "M20 12H4 M11 5l-7 7 7 7",
        "forward": "M4 12h16 M13 5l7 7-7 7",
        "reload": "M20 10a8 8 0 1 0-1 7 M20 4v6h-6",
        "new": "M5 12h14 M12 5v14",
        "save": "M12 3v12 M6 10l6 6 6-6 M4 17v3h16v-3",
        "menu": "M12 5h.1 M12 12h.1 M12 19h.1",
        "settings": "M3 7h3m5 0h10 M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
        "star": "M12 3l2.9 5.9 6.5 1-4.7 4.5 1.1 6.4-5.8-3-5.8 3 1.1-6.4-4.7-4.5 6.5-1Z",
    }
    color = ("#a9b5ff" if dark else "#4857d6") if highlight else ("#d5dbee" if dark else "#414d69")
    fill = color if highlight and name == "star" else "none"
    width = 3.6 if name == "menu" else 1.9
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24"><path stroke="{color}" stroke-width="{width}" fill="{fill}" stroke-linecap="round" stroke-linejoin="round" d="{strokes[name]}"/></svg>'
    pix = QPixmap()
    pix.loadFromData(svg.encode(), "SVG")
    return QIcon(pix)


def theme(dark):
    bg, fg, field, strip, hover, accent = (
        ("#161926", "#f0f3ff", "#252a3d", "#101320", "#343b56", "#99afff") if dark else
        ("#ffffff", "#202541", "#eff2f9", "#e1e6f4", "#e0e7fc", "#5361df"))
    chrome = "#161926" if dark else "#f6f8fc"
    chrome_field = "#24293b" if dark else "#ffffff"
    line = "#424968" if dark else strip
    surface = "#272d41" if dark else bg
    return f"""
    QComboBox::drop-down {{border:0;width:36px}}
    QComboBox::down-arrow {{image:url(assets/arrow.svg);width:16px;height:16px}}
    QTabBar::close-button {{image:url(assets/close.svg);width:16px;height:16px}}
    QTabBar::close-button:hover {{background:{hover};border-radius:8px}}
    QMainWindow, QDialog, QWidget#home, QMenu, QAbstractItemView, QDockWidget {{
        background:{bg}; color:{fg}; font-size:14px; }}
    QWidget#home {{background:qlineargradient(x1:0,y1:0,x2:0.9,y2:1,stop:0 {chrome},stop:0.58 {bg},stop:1 {field})}}
    QLabel, QCheckBox, QGroupBox {{ color:{fg}; font-size:14px; }}
    QPushButton#quick {{background:{surface}; border:1px solid {line}; padding:11px 15px; border-radius:14px}}
    QPushButton#quick:hover {{background:{hover}}}
    QDialog QTabBar::tab {{border-radius:11px;background:{field};margin-right:6px}}
    QDialog QTabBar::tab:selected {{background:#5361dc; color:white}}
    QDialog QTabBar {{background:{bg}}}
    QDialog QTabWidget::pane {{border:1px solid {field};border-radius:14px; margin-top:10px}}
    QComboBox QAbstractItemView {{selection-background-color:{hover}; selection-color:{fg};padding:6px}}
    QToolBar#strip {{padding:4px 12px 0 12px}}
    QToolBar QLineEdit {{background:{chrome_field};margin:0 5px;border:1px solid {line};border-radius:18px;padding:8px 16px}}
    QToolBar QLineEdit:focus {{border-color:{accent}}}
    #strip QTabBar::tab {{padding:8px 15px; min-width:140px; margin-right:4px;border-radius:12px; font-size:13px}}
    #strip QTabBar::tab:selected {{background:{chrome_field};border:1px solid {line}}}
    QToolBar QPushButton#proxyOn {{color:{accent};font-size:13px;background:{field};padding:0 10px}}

    QToolBar {{background:{chrome};border:0;spacing:2px;padding:7px 12px}}
    #strip, #strip QTabBar {{background:{chrome};}}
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
    QLineEdit#search {{background:{surface};border:2px solid {line}; border-radius:26px; padding:14px 22px; font-size:16px}}
    QLineEdit#search:focus {{border-color:{accent}}}
    QMenu::item {{padding:8px 24px}}
    QPushButton#primary {{background:#505ded; color:white; padding:10px 24px}}
    QDialog QTabWidget::pane {{padding:10px; background:{bg}}}
    """


class Network(QDialog):
    def __init__(self, browser, folder):
        super().__init__(browser)
        self.setWindowTitle(("Settings" if LANG else "Настройки"))
        self.resize(698, 620)
        self.original = QNetworkProxy.applicationProxy()
        from PySide6.QtNetwork import QNetworkProxyFactory
        self.system_mode = QNetworkProxyFactory.usesSystemConfiguration()
        self.store = QSettings(str(folder/"network.ini"), QSettings.IniFormat) if folder else None
        self.active = False
        self.raw = ""
        self.button = QPushButton("⚙", browser)
        self.button.setToolTip(("Settings" if LANG else "Настройки"))
        self.button.clicked.connect(lambda: self.edit())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(18)
        title = QLabel("Settings" if LANG else "Настройки")
        title.setStyleSheet("font-size:24px; font-weight:600")
        layout.addWidget(title)
        outer = layout
        self.sections = QTabWidget()
        outer.addWidget(self.sections)
        general, proxies = QWidget(), QWidget()
        self.sections.addTab(general, ("General" if LANG else "Основные"))
        self.sections.addTab(proxies, ("Proxy" if LANG else "Прокси"))
        vpn_tab(self,LANG)
        form = QFormLayout(general)
        form.setSpacing(18)
        self.provider = QComboBox()
        self.provider.addItems(["Google", "DuckDuckGo", "Bing"])
        self.language = QComboBox()
        self.language.addItems(["Русский", "English"])
        self.scale = QComboBox()
        self.scale.addItems([f"{z}%" for z in range(50,201,10)])
        self.night = Switch(("Dark theme" if LANG else "Тёмная тема"))
        self.automatic = Switch(("Check 10 proxies at startup and every hour" if LANG else "Проверять 10 прокси при запуске и каждый час"))
        form.addRow(("Search engine" if LANG else "Поисковая система"), self.provider)
        form.addRow(("Language after restart" if LANG else "Язык после перезапуска"), self.language)
        form.addRow(("Page zoom" if LANG else "Масштаб страниц"), self.scale)
        form.addRow(self.night)
        form.addRow(self.automatic)
        hint = QLabel(("Checks contact public proxies, GeoNode, Google and Cloudflare. Operators can see your IP. Only you choose which proxy to use." if LANG else "Проверка подключается к публичным прокси, GeoNode, Google и Cloudflare. Операторы прокси видят ваш IP. Выбор сервера остаётся за вами."))
        hint.setWordWrap(True)
        form.addRow(hint)
        self.timer = QTimer(self)
        self.timer.setInterval(3600000)
        self.engine_name = self.store.value("search", "Google") if self.store else "Google"
        self.dark = self.store.value("dark", False, type=bool) if self.store else False
        self.zoom = self.store.value("zoom", 100, type=int) if self.store else 100
        self.auto = self.store.value("auto", not bool(os.getenv("CHRUST_TEST")), type=bool) if self.store else False
        self.lang = LANG
        layout = QVBoxLayout(proxies)
        self.switch = Switch(("Bypass restrictions in Russia" if LANG else "Обход блокировок в России"))
        layout.addWidget(self.switch)
        layout.addWidget(QLabel(("Trusted HTTP or SOCKS5 proxy without authentication" if LANG else "Доверенный прокси HTTP или SOCKS5 без авторизации")))
        self.address = QLineEdit()
        self.address.setPlaceholderText("socks5://127.0.0.1:1080")
        self.custom = Switch("My proxy only · no public checks" if LANG else "Только свой прокси · без публичных проверок")
        self.exclusive = self.store.value("exclusive", False, type=bool) if self.store else False
        layout.addWidget(self.custom)
        layout.addWidget(self.address)
        self.pool = ProxyList(self)
        self.timer.timeout.connect(self.pool.refresh)
        layout.addWidget(self.pool)
        self.custom.toggled.connect(self.mode)
        self.custom.clicked.connect(self.reset_address)
        self.personal_hint = QLabel("Use a local HTTP or SOCKS5 endpoint provided by your VPN client. Never paste subscription URLs, keys or passwords." if LANG else "Укажите локальный HTTP- или SOCKS5-адрес из приложения VPN. Не вставляйте ссылки подписки, ключи или пароли.")
        self.personal_hint.setWordWrap(True)
        self.personal_hint.hide()
        layout.addWidget(self.personal_hint)
        self.schedule()
        note = self.public_hint = QLabel(("Public GeoNode servers may see sites and HTTP traffic from all tabs. Avoid sensitive data. A successful test does not guarantee access to every site." if LANG else "Публичные серверы GeoNode могут видеть адреса сайтов и HTTP-трафик всех вкладок. Не используйте их для личных данных. Проверка не гарантирует доступ ко всем сайтам."))
        note.setWordWrap(True)
        layout.addWidget(note)
        save = QPushButton(("Apply" if LANG else "Применить"))
        save.clicked.connect(self.apply)
        save.setObjectName("primary")
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("Cancel" if LANG else "Отмена")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        actions.addWidget(save)
        outer.addLayout(actions)
        if self.store:
            self.raw = self.store.value("server", "")
            if self.store.value("enabled", False, type=bool) and endpoint(self.raw):
                self.route(True, self.raw)

    def reset_address(self, exclusive):
        if exclusive and any(self.address.text().strip() == raw for _,raw in SERVERS):
            self.address.clear()
            self.address.setFocus()

    def mode(self, exclusive):
        self.automatic.setEnabled(not exclusive)
        if exclusive:
            self.automatic.setChecked(False)
        self.personal_hint.setVisible(exclusive)
        self.public_hint.setVisible(not exclusive)
        self.pool.items.setVisible(not exclusive)
        self.pool.best.setVisible(not exclusive)
        self.pool.refresh_btn.setVisible(not exclusive)
        if exclusive:
            self.pool.result.setText("Test this address before applying" if LANG else "Проверьте адрес перед применением")
        elif not self.pool.pending:
            count = sum(raw in self.pool.good for _,raw in SERVERS)
            self.pool.result.setText(f"Verified · {count} of 10" if LANG else f"Проверено и доступно · {count} из 10")

    def schedule(self):
        if self.auto and not self.exclusive and not self.timer.isActive():
            self.timer.start()
            QTimer.singleShot(3000, lambda: self.auto and self.pool.refresh())
        elif not self.auto or self.exclusive:
            self.timer.stop()

    def route(self, enabled, raw):
        from PySide6.QtNetwork import QNetworkProxyFactory
        proxy = self.original
        if enabled:
            QNetworkProxyFactory.setUseSystemConfiguration(False)
            scheme, host, port = endpoint(raw)
            kind = QNetworkProxy.Socks5Proxy if scheme == "socks5" else QNetworkProxy.HttpProxy
            proxy = QNetworkProxy(kind, host, port)
        if not enabled and self.system_mode:
            QNetworkProxyFactory.setUseSystemConfiguration(True)
        else:
            QNetworkProxy.setApplicationProxy(proxy)
        self.active, self.raw = enabled, raw
        self.button.setToolTip((("Configured proxy" if LANG else "Заданный прокси") + " · " + raw) if enabled else ("Settings" if LANG else "Настройки"))
        if hasattr(self.parent(), "engine"):
            self.probe = QWebEnginePage(self.parent().engine, self)
            self.probe.loadFinished.connect(self.probe.deleteLater)
            self.probe.setUrl(QUrl("http://127.0.0.1:0/"))
        self.button.setText(("Proxy" if LANG else "Прокси") if enabled else "")
        self.button.setObjectName("proxyOn" if enabled else "proxyOff")

    def apply(self):
        if self.vpn_running:
            if self.sections.currentIndex() != 2:
                QMessageBox.information(self, "VPN", "Disconnect VPN before changing settings." if LANG else "Перед изменением настроек отключи VPN.")
                return
            self.accept()
            return
        raw = self.address.text().strip()
        enabled = self.switch.isChecked()
        if enabled and not raw and not self.custom.isChecked():
            self.pool.fastest()
            return
        if enabled and not endpoint(raw):
            QMessageBox.warning(self, ("Check address" if LANG else "Проверьте адрес"), ("Example format — socks5://127.0.0.1:1080 or http://proxy.example:8080" if LANG else "Пример формата — socks5://127.0.0.1:1080 или http://proxy.example:8080"))
            return
        if (enabled, raw) != (self.active, self.raw):
            self.route(enabled, raw)
        self.engine_name = self.provider.currentText()
        self.lang = self.language.currentIndex()
        self.dark, self.zoom = self.night.isChecked(), int(self.scale.currentText()[:-1])
        self.exclusive = self.custom.isChecked()
        self.auto = self.automatic.isChecked() and not self.exclusive
        if self.exclusive:
            self.pool.cancel_checks()
        self.schedule()
        self.parent().configure()
        if self.store:
            for k, v in [("search", self.engine_name), ("dark", self.dark), ("zoom", self.zoom),
                         ("auto", self.auto), ("exclusive", self.exclusive), ("lang", self.lang)]:
                self.store.setValue(k, v)
            self.store.setValue("server", raw)
            self.store.setValue("enabled", enabled)
            self.store.sync()
        self.accept()

    def edit(self, suggest=False):
        caption(self, self.dark)
        self.sections.setCurrentIndex(int(suggest))
        self.language.setCurrentIndex(self.lang)
        self.provider.setCurrentText(self.engine_name)
        self.scale.setCurrentText(f"{self.zoom}%")
        self.night.setChecked(self.dark)
        self.custom.setChecked(self.exclusive)
        self.automatic.setChecked(self.auto)
        self.mode(self.exclusive)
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


def shortcut_icon(url):
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    if "youtube" in url:
        p.setBrush(QColor("#ff2446"))
        p.drawRoundedRect(1,8,46,32,9,9)
        p.setBrush(Qt.white)
        p.drawPolygon([QPoint(19,15),QPoint(19,33),QPoint(34,24)])
    elif "mail" in url:
        p.setPen(QPen(QColor("#e54844"),7))
        p.drawPolyline([QPoint(x,y) for x,y in [(5,40),(5,10),(24,24),(43,10),(43,40)]])
    elif "maps" in url:
        p.setBrush(QColor("#14a57c"))
        p.drawEllipse(6,1,36,36)
        p.drawPolygon([QPoint(9,29),QPoint(39,29),QPoint(24,47)])
        p.setBrush(Qt.white)
        p.drawEllipse(17,12,14,14)
    else:
        for i,(a,b,c,d) in enumerate([(6,38,24,6),(24,6,42,38),(42,38,6,38)]):
            p.setPen(QPen(QColor(["#16ad7a","#ffbd30","#5274ef"][i]),10))
            p.drawLine(a,b,c,d)
    p.end()
    return QIcon(pix)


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
        mark = QLabel()
        mark.setPixmap(QIcon("assets/chrust.ico").pixmap(60,60))
        mark.setAlignment(Qt.AlignCenter)
        layout.addWidget(mark)
        layout.addSpacing(9)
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
        links.setSpacing(12)
        for name, url in [("Gmail", "https://mail.google.com/"), ("YouTube", "https://www.youtube.com/"),
                          (("Maps" if LANG else "Карты"), "https://maps.google.com/"), (("Drive" if LANG else "Диск"), "https://drive.google.com/")]:
            button = QPushButton("  " + name)
            button.setObjectName("quick")
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(shortcut_icon(url))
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
        color = "#a7afff" if browser.network.dark else "#4857d6"
        self.logo.setText(f'<span style="font-size:55px;font-weight:600">ch<span style="color:{color}">rust</span></span>')
        self.search.setPlaceholderText(browser.address.placeholderText())
        from PySide6.QtGui import QPalette
        for field in (self.search, browser.address):
            palette = field.palette()
            palette.setColor(QPalette.PlaceholderText, QColor("#c1c8df" if browser.network.dark else "#616c88"))
            field.setPalette(palette)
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
        private = bool(os.getenv("CHRUST_PRIVATE"))
        folder = Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share") / "iskra"
        self.data = Profile(None if private else folder / "profile.json")
        self.domains = DomainList()
        self.new_title = ("New tab" if LANG else "Новая вкладка")
        self.network = Network(self, None if private else folder)
        self.engine = QWebEngineProfile(self) if private else QWebEngineProfile.defaultProfile()
        self.setWindowTitle(("chrust · Private window" if LANG else "chrust · Приватное окно") if private else ("chrust" if LANG else "chrust"))
        self.resize(1160, 780)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.strip = QTabBar()
        self.strip.setDrawBase(False)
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
        button = self.download_button = QPushButton()
        button.setToolTip(("Downloads (Ctrl+J)" if LANG else "Загрузки (Ctrl+J)"))
        button.clicked.connect(self.downloads.toggle)
        bar.addWidget(button)
        bar.addWidget(self.network.button)
        self.library = QMenu(self)
        self.library.aboutToShow.connect(self.populate)
        menu = self.more = QPushButton()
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
        dark = self.network.dark
        self.setStyleSheet(theme(dark))
        caption(self, dark)
        for key in ("back", "forward", "reload", "new"):
            button = getattr(self, key)
            button.setText("")
            button.setIcon(symbol(key, dark))
        self.network.button.setText(("Proxy" if LANG else "Прокси") if self.network.active else "")
        self.network.button.setIcon(symbol("settings", dark, self.network.active))
        self.download_button.setIcon(symbol("save", dark))
        self.more.setIcon(symbol("menu", dark))
        self.update_star()
        self.provider = self.network.engine_name
        self.address.setPlaceholderText((f"Search {self.provider} or type an address" if LANG else f"Поиск в {self.provider} или адрес сайта"))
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
        self.star.setText("")
        self.star.setIcon(symbol("star", self.network.dark, self.data.marked(url.toString())))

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
        if QMessageBox.question(self, ("chrust" if LANG else "chrust"), ("Delete history and the previous session?" if LANG else "Удалить историю и список прошлого сеанса?")) == QMessageBox.Yes:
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


if os.getenv("CHRUST_TEST"):
    from tempfile import TemporaryDirectory
    test_dir = TemporaryDirectory()
    os.environ["XDG_DATA_HOME"] = test_dir.name
    os.environ["XDG_CACHE_HOME"] = test_dir.name

def language():
    if os.getenv("CHRUST_TEST_LANG") in ("ru", "en"):
        return int(os.environ["CHRUST_TEST_LANG"] == "en")
    import locale
    default = int(not (locale.getlocale()[0] or "").lower().startswith(("ru", "russian")))
    if os.name == "nt":
        default = int(QSettings(r"HKEY_CURRENT_USER\Software\chrust", QSettings.NativeFormat).value("InstallerLanguage", "1049", type=str) == "1033")
    folder = Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share") / "iskra"
    return QSettings(str(folder/"network.ini"), QSettings.IniFormat).value("lang", default, type=int)


app = QApplication(["chrust"])
app.setWindowIcon(QIcon("assets/chrust.ico"))
app.setApplicationDisplayName("chrust")
if os.name == "nt":
    app.setFont(QFont("Segoe UI", 10))
LANG = language()
if os.name == "nt":
    import sys
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = sys.stderr
window = Browser()
window.show()
if os.getenv("CHRUST_TEST"):
    for en in (0,1):
        assert status_label(False, True, 9999, en) in ("Timed out", "Нет ответа")
        assert status_label(True, False, 32, en).startswith(("Working", "Работает"))
    assert not app.windowIcon().isNull()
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
        assert bool(window.data.history) != bool(os.getenv("CHRUST_PRIVATE"))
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

    # Loopback fixture only. It never forwards a connection.
    from socketserver import ThreadingTCPServer, StreamRequestHandler

    class SocksFixture(StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(8)
            header = self.rfile.read(2)
            if not header:
                return
            assert header[0] == 5
            self.rfile.read(header[1])
            self.wfile.write(bytes([5, 0]))
            if self.rfile.read(4) != bytes([5,1,0,3]):
                return
            domain = self.rfile.read(self.rfile.read(1)[0])
            self.rfile.read(2)
            if domain != b"chrust.test":
                return
            self.wfile.write(bytes([5,0,0,1,127,0,0,1,0,80]))
            request = self.rfile.readline()
            if request.startswith(b"GET /verify "):
                self.server.received = True
            while self.rfile.readline() not in (b"", b"\r\n"):
                pass
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")

    socks = ThreadingTCPServer(("127.0.0.1",0), SocksFixture)
    socks.received = False
    Thread(target=socks.serve_forever,daemon=True).start()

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
            net.scale.setCurrentText("100%")
            net.address.setText(url.rstrip("/"))
            net.switch.setChecked(True)
            net.apply()
            test.loadFinished.connect(routed)
            QTimer.singleShot(600, lambda: test.setUrl(QUrl("http://iskra.test/check")))

        def routed(ok):
            assert ok and server.proxied
            assert not test.failure.isVisible()
            test.loadFinished.disconnect(routed)
            net = window.network
            net.custom.setChecked(True)
            net.address.setText(f"socks5://127.0.0.1:{socks.server_address[1]}")
            net.apply()
            assert net.exclusive and not net.timer.isActive()
            test.loadFinished.connect(socks_done)
            QTimer.singleShot(800, lambda: test.setUrl(QUrl("http://chrust.test/verify")))

        def socks_done(ok):
            assert ok and socks.received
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
        if not os.getenv("CHRUST_PRIVATE"):
            saved = Profile(Path(os.environ["XDG_DATA_HOME"])/"iskra/profile.json")
            assert saved.session == [url] and saved.marked(url)
        passed = True
        if os.getenv("CHRUST_REPORT"):
            Path(os.environ["CHRUST_REPORT"]).write_text("OK")
        if os.name != "nt":
            print("OK", flush=True)
        app.quit()

    page.loadFinished.connect(verify)
    field = page.home.findChild(QLineEdit)
    field.setText(url)
    field.returnPressed.emit()
app.exec()
if os.getenv("CHRUST_TEST") and not passed:
    raise RuntimeError("Browser test failed")
window.tabs.clear()
del window
