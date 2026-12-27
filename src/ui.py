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


from PySide6.QtCore import QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QGraphicsDropShadowEffect

def reveal(panel):
    if not panel or panel.graphicsEffect() or os.getenv("CHRUST_REDUCED_MOTION"):
        return
    opacity=QGraphicsOpacityEffect(panel)
    panel.setGraphicsEffect(opacity)
    motion=QPropertyAnimation(opacity,b"opacity",opacity)
    motion.setDuration(190)
    motion.setStartValue(0.20)
    motion.setEndValue(1.0)
    motion.setEasingCurve(QEasingCurve.OutCubic)
    motion.finished.connect(lambda: panel.setGraphicsEffect(None))
    motion.start()

class SearchBar(QLineEdit):
    def __init__(self):
        super().__init__()
        glow=QGraphicsDropShadowEffect(self)
        glow.setColor(QColor(102,115,255,90))
        glow.setOffset(0,2)
        glow.setBlurRadius(0)
        self.setGraphicsEffect(glow)
        self.pulse=QPropertyAnimation(glow,b"blurRadius",self)
        self.pulse.setDuration(175)
        self.pulse.setEasingCurve(QEasingCurve.OutCubic)
    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.animateGlow(26.)
    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.animateGlow(0.)
    def animateGlow(self,end):
        if os.getenv("CHRUST_REDUCED_MOTION"):return
        self.pulse.stop()
        self.pulse.setStartValue(self.graphicsEffect().blurRadius())
        self.pulse.setEndValue(end)
        self.pulse.start()

def theme(dark):
    bg, fg, field, strip, hover, accent = (
        ("#161926", "#f0f3ff", "#252a3d", "#101320", "#343b56", "#99afff") if dark else
        ("#ffffff", "#202541", "#eff2f9", "#e1e6f4", "#e0e7fc", "#5361df"))
    chrome = "#161926" if dark else "#f6f8fc"
    chrome_field = "#24293b" if dark else "#ffffff"
    line = "#424968" if dark else strip
    surface = "#272d41" if dark else bg
    halo = "#242b4c" if dark else "#e4eaff"
    return f"""
    QComboBox::drop-down {{border:0;width:36px}}
    QComboBox::down-arrow {{image:url(assets/arrow.svg);width:16px;height:16px}}
    QTabBar::close-button {{image:url(assets/close.svg);width:16px;height:16px}}
    QTabBar::close-button:hover {{background:{hover};border-radius:8px}}
    QMainWindow, QDialog, QWidget#home, QMenu, QAbstractItemView, QDockWidget {{
        background:{bg}; color:{fg}; font-size:14px; }}
    QWidget#home {{background:qradialgradient(cx:0.5,cy:0.42,radius:0.65,fx:0.5,fy:0.42,stop:0 {halo},stop:0.88 {chrome},stop:1 {chrome})}}
    QLabel, QCheckBox, QGroupBox {{ color:{fg}; font-size:14px; }}
    QPushButton#quick {{background:{surface}; border:1px solid {line}; padding:10px 16px; border-radius:19px}}
    QPushButton#quick:hover {{background:{hover};border-color:{accent}}}
    QPushButton#quick:pressed {{background:{line}}}
    QToolBar QPushButton#vpnChip {{background:{field};font-size:12px;font-weight:600;color:{accent};padding:0 6px;border-radius:16px}}
    QToolBar QPushButton#vpnChip:hover {{background:{hover}}}
    QDialog QTabBar::tab {{min-width:55px;padding:9px 11px}}
    QPushButton#primary:hover {{background:#6774ff}}
    QPushButton#primary:pressed {{background:#414bd6}}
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
        self.resize(800, 640)
        from PySide6.QtNetwork import QNetworkProxyFactory
        QNetworkProxyFactory.setUseSystemConfiguration(False)
        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.NoProxy))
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
        general = QWidget()
        self.sections.addTab(general, ("General" if LANG else "Основные"))
        self.vpn_button=QPushButton("VPN")
        self.vpn_button.setObjectName("vpnChip")
        self.vpn_button.setMinimumWidth(56)
        self.vpn_button.clicked.connect(lambda:self.edit(True))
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
        form.addRow(("Search engine" if LANG else "Поисковая система"), self.provider)
        form.addRow(("Language after restart" if LANG else "Язык после перезапуска"), self.language)
        form.addRow(("Page zoom" if LANG else "Масштаб страниц"), self.scale)
        form.addRow(self.night)
        self.engine_name = self.store.value("search", "Google") if self.store else "Google"
        self.dark = self.store.value("dark", False, type=bool) if self.store else False
        self.zoom = self.store.value("zoom", 100, type=int) if self.store else 100
        self.lang = LANG
        self.options={}
        self.paths=QLineEdit()
        self.startup=QComboBox()
        self.startup.addItems(["New tab","Continue where you left off","Specific page"] if LANG else ["Новая вкладка","Ранее открытые вкладки","Заданная страница"])
        self.starturl=QLineEdit()
        self.starturl.setPlaceholderText("https://example.org")
        self.fontsize=QComboBox()
        self.fontsize.addItems([str(n) for n in range(10,27)])
        self.fontsize.setCurrentText(str(self.pref("fontsize",16)))
        self.startup.setCurrentIndex(self.pref("startup",0))
        self.starturl.setText(self.pref("starturl",""))
        form.addRow("On startup" if LANG else "При запуске", self.startup)
        form.addRow("Page" if LANG else "Страница", self.starturl)
        form.addRow("Font size" if LANG else "Размер шрифта",self.fontsize)
        for ru,en,opts in [
            ("Сайты","Sites",[("JavascriptEnabled","JavaScript","JavaScript",True),("AutoLoadImages","Показывать изображения","Show images",True),("JavascriptCanOpenWindows","Всплывающие окна","Pop-ups",False),("JavascriptCanAccessClipboard","Доступ скриптов к буферу обмена","Script clipboard access",False),("LocalStorageEnabled","Локальное хранилище сайтов","Local site storage",True),("FullScreenSupportEnabled","Полноэкранный режим","Fullscreen",True),("PlaybackRequiresUserGesture","Запуск медиа только после нажатия","Require click for media",True)]),
            ("Данные","Data",[("history","Сохранять историю","Save browsing history",True),("cookies","Сохранять cookies между запусками","Persist cookies across sessions",True),("third","Блокировать сторонние cookies","Block third-party cookies",False),("WebRTCPublicInterfacesOnly","Ограничивать локальные адреса WebRTC","Limit local WebRTC addresses",True),("DnsPrefetchEnabled","Предзагрузка DNS","DNS prefetch",False),("HyperlinkAuditingEnabled","Отправлять уведомления о переходах","Hyperlink auditing",False)]),
            ("Система","System",[("WebGLEnabled","WebGL","WebGL",True),("ScrollAnimatorEnabled","Плавная прокрутка","Smooth scrolling",True),("PdfViewerEnabled","Открывать PDF в браузере","Open PDFs in browser",True),("ErrorPageEnabled","Встроенные страницы ошибок","Built-in error pages",True),("spell","Проверка орфографии","Spell check",False),("shortcuts","Ярлыки новой вкладки","New tab shortcuts",True)])]:
            pane=QWidget()
            self.sections.addTab(pane,en if LANG else ru)
            group=QVBoxLayout(pane)
            for key,ru_label,en_label,default in opts:
                box=Switch(en_label if LANG else ru_label)
                box.setChecked(self.pref(key,default))
                group.addWidget(box)
                self.options[key]=box
            if en=="Data":
                for ru_label,en_label,fn in [("Очистить кэш","Clear cache",lambda:browser.engine.clearHttpCache()),("Удалить cookies","Delete cookies",lambda:browser.engine.cookieStore().deleteAllCookies()),("Очистить историю","Clear history",lambda:browser.clear())]:
                    b=QPushButton(en_label if LANG else ru_label)
                    b.clicked.connect(lambda _,f=fn,t=b.text(): f() if t in ("Очистить историю","Clear history") or QMessageBox.question(self,"chrust",t+"?")==QMessageBox.Yes else None)
                    group.addWidget(b)
            group.addStretch()
        pane=QWidget()
        self.sections.addTab(pane,"Downloads" if LANG else "Загрузки")
        group=QVBoxLayout(pane)
        self.paths.setText(self.pref("path",QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)))
        pick=QPushButton("Choose folder" if LANG else "Выбрать папку")
        pick.clicked.connect(lambda: self.paths.setText(QFileDialog.getExistingDirectory(self,"chrust",self.paths.text()) or self.paths.text()))
        self.options["ask"]=Switch("Ask where to save files" if LANG else "Спрашивать, куда сохранить файл")
        self.options["ask"].setChecked(self.pref("ask",True))
        for w in (self.paths,pick,self.options["ask"]):group.addWidget(w)
        group.addStretch()
        self.values={k:w.isChecked() for k,w in self.options.items()}
        self.folder=self.paths.text()
        self.sections.currentChanged.connect(lambda i:reveal(self.sections.widget(i)))
        self.quick=json.loads(self.pref("quick09","null"))
        if self.quick is None:
            self.quick=[["Gmail","https://mail.google.com/"],["YouTube","https://www.youtube.com/"],["Maps" if LANG else "Карты","https://maps.google.com/"],["Drive" if LANG else "Диск","https://drive.google.com/"]]
        if self.store:
            for k in ("enabled","auto","exclusive","server"):self.store.remove(k)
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
    def pref(self,k,v):
        return self.store.value(k,v,type=type(v)) if self.store else v

    def update_engine(self):
        from PySide6.QtWebEngineCore import QWebEngineSettings as S
        p=self.parent().engine
        for key,val in self.values.items():
            attr=getattr(S.WebAttribute,key,None)
            if attr is not None:p.settings().setAttribute(attr,val)
        p.settings().setFontSize(S.DefaultFontSize,int(self.fontsize.currentText()))
        p.setSpellCheckEnabled(self.values["spell"])
        p.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies if self.values["cookies"] and self.store else QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        p.cookieStore().setCookieFilter(lambda req,block=self.values["third"]: not (block and req.thirdParty))
    def route(self,enabled,raw):
        from PySide6.QtNetwork import QNetworkProxyFactory
        QNetworkProxyFactory.setUseSystemConfiguration(False)
        proxy=QNetworkProxy(QNetworkProxy.NoProxy)
        if enabled:
            assert raw.startswith("socks5://127.0.0.1:")
            proxy=QNetworkProxy(QNetworkProxy.Socks5Proxy,"127.0.0.1",int(raw.rsplit(":",1)[1]))
        QNetworkProxy.setApplicationProxy(proxy)
        self.active,self.raw=enabled,raw
        self.vpn_button.setStyleSheet("color:#13b982; font-weight:700" if enabled else "")
        self.probe=QWebEnginePage(self.parent().engine,self)
        self.probe.loadFinished.connect(self.probe.deleteLater)
        self.probe.setUrl(QUrl("http://127.0.0.1:0/"))
    def apply(self):
        if self.sections.currentIndex()==1:
            self.accept()
            return
        if self.startup.currentIndex()==2 and not site(self.starturl.text()):
            QMessageBox.warning(self,"chrust","Invalid URL" if LANG else "Проверь адрес страницы запуска")
            return
        self.values={k:w.isChecked() for k,w in self.options.items()}
        self.folder=self.paths.text()
        self.engine_name=self.provider.currentText()
        self.lang=self.language.currentIndex()
        self.dark,self.zoom=self.night.isChecked(),int(self.scale.currentText()[:-1])
        if self.store:
            for k,v in dict(self.values,search=self.engine_name,lang=self.lang,dark=self.dark,zoom=self.zoom,path=self.folder,fontsize=int(self.fontsize.currentText()),startup=self.startup.currentIndex(),starturl=self.starturl.text()).items(): self.store.setValue(k,v)
            self.store.sync()
        self.update_engine()
        self.parent().configure()
        self.accept()
    def edit(self,suggest=False):
        caption(self,self.dark)
        self.sections.setCurrentIndex(int(suggest))
        self.language.setCurrentIndex(self.lang)
        self.provider.setCurrentText(self.engine_name)
        self.scale.setCurrentText(f"{self.zoom}%")
        self.night.setChecked(self.dark)
        for k,w in self.options.items():w.setChecked(self.values[k])
        self.paths.setText(self.folder)
        self.startup.setCurrentIndex(self.pref("startup",0))
        self.starturl.setText(self.pref("starturl",""))
        self.fontsize.setCurrentText(str(self.pref("fontsize",16)))
        return self.exec()==QDialog.Accepted

def site(value):
    value=value.strip()
    if not value or any(c.isspace() for c in value):return None
    u=QUrl(value if "://" in value else "https://"+value)
    if u.isValid() and u.scheme() in ("https","http") and u.host() and not u.userInfo() and ("." in u.host() or u.host()=="localhost"):return u.toString()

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
            self.details.setText(text)
            self.offer.setVisible(possible)
            self.offer.setText("VPN")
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
        def fullscreen(req):
            if req.toggleOn() and QMessageBox.question(self,"chrust",req.origin().host()+(" • Fullscreen?" if LANG else " • Разрешить полный экран?"))!=QMessageBox.Yes:
                req.reject()
                return
            req.accept()
            if req.toggleOn():browser.showFullScreen()
            else:browser.showNormal()
        self.view.page().fullScreenRequested.connect(fullscreen)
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
        layout.addSpacing(4)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.logo)
        layout.addSpacing(22)
        search = self.search = SearchBar()
        search.setObjectName("search")
        search.setMaximumWidth(630)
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
        from PySide6.QtWidgets import QGridLayout
        shortcuts=QWidget()
        self.links=QGridLayout(shortcuts)
        self.links.setSpacing(12)
        layout.addWidget(shortcuts,alignment=Qt.AlignHCenter)
        if browser.data.session:
            restore = QPushButton(("Restore session" if LANG else "Открыть прошлый сеанс"))
            restore.clicked.connect(browser.restore)
            layout.addWidget(restore, alignment=Qt.AlignCenter)
        layout.addStretch(5)
        self.configure(browser)
        reveal(self.home)
        self.failure = Failure(self, browser)
        self.urlChanged.connect(lambda url: self.stack.setCurrentIndex(int(not url.isEmpty())))
        self.view.loadStarted.connect(lambda: self.stack.setCurrentIndex(1))

    def shortcuts(self,browser):
        net=browser.network
        while self.links.count():
            old=self.links.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        if not net.values["shortcuts"]:return
        for i,(name,url) in enumerate(net.quick+[["＋",""]]):
            b=QPushButton(name.replace("&","&&"))
            b.setObjectName("quick")
            b.setCursor(Qt.PointingHandCursor)
            b.setMaximumWidth(146)
            b.setToolTip(url or ("Add shortcut" if LANG else "Добавить ярлык"))
            if url:
                if QUrl(url).host() in ("www.youtube.com","maps.google.com","drive.google.com","mail.google.com"):b.setIcon(shortcut_icon(url))
                b.clicked.connect(lambda _,u=url:self.setUrl(QUrl(u)))
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda pos,j=i,w=b:self.change(browser,j,w.mapToGlobal(pos)))
            else:
                b.clicked.connect(lambda:self.change(browser))
            self.links.addWidget(b,i//5,i%5,Qt.AlignCenter)

    def change(self,browser,index=None,pos=None):
        net=browser.network
        remove=False
        if index is not None:
            menu=QMenu(self)
            edit=menu.addAction("Edit" if LANG else "Изменить")
            delete=menu.addAction("Remove" if LANG else "Удалить")
            choice=menu.exec(pos)
            if choice is None:return
            remove=choice==delete
        if remove:
            net.quick.pop(index)
        else:
            d=QDialog(self)
            d.setWindowTitle("Shortcut" if LANG else "Ярлык сайта")
            f=QFormLayout(d)
            name,domain=QLineEdit(),QLineEdit()
            name.setMaxLength(32)
            domain.setPlaceholderText("example.org")
            if index is not None:
                name.setText(net.quick[index][0])
                domain.setText(net.quick[index][1])
            f.addRow("Name" if LANG else "Название",name)
            f.addRow("Domain or URL" if LANG else "Домен или URL",domain)
            save=QPushButton("Save" if LANG else "Сохранить")
            save.setObjectName("primary")
            f.addRow(save)
            def validate():
                save.setEnabled(bool(name.text().strip() and site(domain.text())))
            name.textChanged.connect(validate)
            domain.textChanged.connect(validate)
            validate()
            save.clicked.connect(d.accept)
            if not d.exec():return
            item=[name.text().strip(),site(domain.text())]
            if index is None:net.quick.append(item)
            else:net.quick[index]=item
        if net.store:
            net.store.setValue("quick09",json.dumps(net.quick))
            net.store.sync()
        for i in range(browser.tabs.count()):browser.tabs.widget(i).shortcuts(browser)

    def configure(self, browser):
        self.shortcuts(browser)
        word = browser.network.engine_name
        color = "#a7afff" if browser.network.dark else "#4857d6"
        self.logo.setText(f'<span style="font-size:54px;font-weight:600;letter-spacing:-2px">ch<span style="color:{color}">rust</span></span>')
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
        net=self.parent().network
        folder=net.folder
        if not net.values["ask"] and Path(folder).is_dir() and not (Path(folder)/suggested).exists():return str(Path(folder)/suggested)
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
        self.network.update_engine()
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
        bar.addWidget(self.network.vpn_button)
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
        if self.network.startup.currentIndex()==1 and self.data.session:
            self.tabs.currentWidget().setUrl(QUrl(self.data.session[0]))
            for u in self.data.session[1:]:self.open_url(u)
        elif self.network.startup.currentIndex()==2:
            u=site(self.network.starturl.text())
            if u:self.tabs.currentWidget().setUrl(QUrl(u))

    def configure(self):
        dark = self.network.dark
        self.setStyleSheet(theme(dark))
        caption(self, dark)
        for key in ("back", "forward", "reload", "new"):
            button = getattr(self, key)
            button.setText("")
            button.setIcon(symbol(key, dark))
        self.network.button.setText("")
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
        self.save(self.data.remember, urls if self.network.values["history"] else [])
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
            if ok and self.network.values["history"]:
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
    assert not app.windowIcon().isNull()
    assert window.provider == "Google" and window.strip.count() == 1
    assert window.new_title == ("New tab" if LANG else "Новая вкладка")
    page = window.tabs.currentWidget()
    def add_sample():
        dialog=QApplication.activeModalWidget()
        fields=dialog.findChildren(QLineEdit)
        fields[0].setText("Sample")
        fields[1].setText("example.org")
        dialog.findChild(QPushButton).click()
    QTimer.singleShot(30,add_sample)
    page.change(window)
    assert window.network.quick[-1]==["Sample","https://example.org"]
    assert json.loads(window.network.store.value("quick09"))[-1][0]=="Sample"
    assert page.links.count()==6
    from nacl.public import PublicKey,SealedBox
    pair_test=Pair(window.network.store)
    raw=base64.urlsafe_b64decode(pair_test.arg[2:]+"=")
    payload=[raw[32:].hex(),"https://example.org/test",time.time()+500,time.time()+300]
    token="CH1-"+base64.urlsafe_b64encode(SealedBox(PublicKey(raw[:32])).encrypt(json.dumps(payload).encode())).decode().rstrip("=")
    assert pair_test.accept(token)[0]==payload[1]
    for other in (pair_test,Pair(window.network.store)):
        try:other.accept(token)
        except Exception:pass
        else:raise AssertionError("Replayed token")
    if os.name=="nt":assert Pair(window.network.store).arg[:44]==pair_test.arg[:44]
    pair_test.close()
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
            assert not hasattr(net,"pool") and site("example.org")=="https://example.org"
            assert not site("javascript:alert(1)")
            key=Pair()
            key.close()
            net.route(True,f"socks5://127.0.0.1:{socks.server_address[1]}")
            test.loadFinished.connect(socks_done)
            QTimer.singleShot(800, lambda: test.setUrl(QUrl("http://chrust.test/verify")))

        def socks_done(ok):
            assert ok and socks.received
            window.network.route(False,"")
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
