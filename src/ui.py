import os
from pathlib import Path
from PySide6.QtWidgets import QMenu, QMessageBox
from PySide6.QtCore import QUrl, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                               QToolBar, QLineEdit, QPushButton)


from PySide6.QtCore import Qt, QStandardPaths
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QDockWidget, QFileDialog, QScrollArea)


from PySide6.QtCore import QSettings
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWidgets import QDialog, QCheckBox
from PySide6.QtWidgets import QSizePolicy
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
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.position = 0.0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(180)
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
        p.drawRoundedRect(QRectF(self.width()-50, y, 44, 24), 12, 12)
        p.setBrush(Qt.white)
        p.drawEllipse(QRectF(self.width()-47 + 20*self.position, y+3, 18, 18))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#8198ff"), 1.5))
            p.drawRoundedRect(QRectF(self.width()-52, y-2, 48, 28), 14, 14)
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect().adjusted(2,0,-58,0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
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
        glow.setColor(QColor(108,109,255,140))
        glow.setOffset(0,2)
        glow.setBlurRadius(0)
        self.setGraphicsEffect(glow)
        self.pulse=QPropertyAnimation(glow,b"blurRadius",self)
        self.pulse.setDuration(245)
        self.pulse.setEasingCurve(QEasingCurve.OutCubic)
    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.animateGlow(36.)
    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.animateGlow(0.)
    def animateGlow(self,end):
        if os.getenv("CHRUST_REDUCED_MOTION"):return
        self.pulse.stop()
        self.pulse.setStartValue(self.graphicsEffect().blurRadius())
        self.pulse.setEndValue(end)
        self.pulse.start()

from PySide6.QtWidgets import QListWidget,QStackedWidget

class Sections(QStackedWidget):
    def __init__(self,rail):
        super().__init__()
        self.rail=rail
        rail.currentRowChanged.connect(self.setCurrentIndex)
        self.currentChanged.connect(rail.setCurrentRow)
    def addTab(self,page,name):
        page.setObjectName("settingsPage")
        page.setAttribute(Qt.WA_StyledBackground,True)
        self.rail.addItem(name)
        self.addWidget(page)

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
        self.setObjectName("settings")
        self.resize(820,636)
        self.sections=None
        read_settings(self,bool(LANG),QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        self.quick=json.loads(self.pref("quick09","null"))
        if self.quick is None:
            self.quick=[["Gmail","https://mail.google.com/"],["YouTube","https://www.youtube.com/"],["Maps" if LANG else "Карты","https://maps.google.com/"],["Drive" if LANG else "Диск","https://drive.google.com/"]]
        if self.store:
            for k in ("enabled","auto","exclusive","server"):self.store.remove(k)
    make_switch=staticmethod(Switch)
    def make_vpn(self):
        vpn_tab(self,LANG)
    def data_buttons(self,group):
        row=QHBoxLayout()
        for ru,en,fn in [("Кэш","Cache",lambda:self.parent().engine.clearHttpCache()),("Cookies","Cookies",lambda:self.parent().engine.cookieStore().deleteAllCookies()),("История","History",self.parent().clear)]:
            label=en if LANG else ru
            btn=QPushButton(label)
            btn.clicked.connect(lambda _,f=fn,t=label: f() if t in ("History","История") or QMessageBox.question(self,"chrust",("Clear " if LANG else "Удалить ")+t+"?")==QMessageBox.Yes else None)
            row.addWidget(btn)
        group.addLayout(row)
    def pick_folder(self):
        self.paths.setText(QFileDialog.getExistingDirectory(self,"chrust",self.paths.text()) or self.paths.text())
    def build(self):
        outer=QHBoxLayout(self)
        outer.setContentsMargins(18,18,18,18)
        outer.setSpacing(18)
        side=QVBoxLayout()
        brand=QLabel("ch<span style='color:#858eff'>rust</span>")
        brand.setObjectName("wordmark")
        side.addWidget(brand)
        side.addSpacing(22)
        rail=QListWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(172)
        rail.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.addWidget(rail)
        outer.addLayout(side)
        right=QVBoxLayout()
        right.setSpacing(16)
        self.sections=Sections(rail)
        right.addWidget(self.sections,1)
        outer.addLayout(right,1)
        build_settings(self,bool(LANG))
        footer=QHBoxLayout()
        save=QPushButton("Apply" if LANG else "Применить")
        save.clicked.connect(self.apply)
        save.setObjectName("primary")
        cancel=QPushButton("Cancel" if LANG else "Отмена")
        cancel.clicked.connect(self.reject)
        footer.addStretch()
        footer.addWidget(cancel)
        footer.addWidget(save)
        right.addLayout(footer)
        def select(index):
            cancel.setVisible(index!=1)
            save.setText(("Done" if LANG else "Готово") if index==1 else ("Apply" if LANG else "Применить"))
            reveal(self.sections.widget(index))
        self.sections.currentChanged.connect(select)
        rail.setCurrentRow(0)
        for btn in self.findChildren(QPushButton):btn.setAutoDefault(False)
    def pref(self,k,v):
        return self.store.value(k,v,type=type(v)) if self.store else v

    def update_engine(self):
        p=self.parent().engine
        apply_engine(self,p)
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
        for w in windows:w.vpn_button.setStyleSheet("color:#13b982; font-weight:700" if enabled else "")
        if self.parent()._engine is None:return
        self.probe=QWebEnginePage(self.parent().engine,self)
        self.probe.loadFinished.connect(self.probe.deleteLater)
        self.probe.setUrl(QUrl("http://127.0.0.1:0/"))
    def apply(self):
        if self.sections.currentIndex()==1:
            self.accept()
            return
        if not commit_form(self):
            QMessageBox.warning(self,"chrust","Invalid URL" if LANG else "Проверь адрес страницы запуска")
            return
        if self.parent()._engine is not None:self.update_engine()
        for w in windows:w.configure()
        self.accept()
    def edit(self,suggest=False):
        if self.sections is None:self.build()
        caption(self,self.dark)
        reset_form(self)
        self.sections.setCurrentIndex(int(suggest))
        return self.exec()==QDialog.Accepted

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
            if tab.browser.network.edit(True):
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
            match = tab.browser.domains.match(self.target)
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


from PySide6.QtCore import Signal
from shiboken6 import isValid

class Strip(QTabBar):
    def __init__(self,win):
        super().__init__(win)
        self.owner=win
        self.press=None
        self.ghost=None
        self.setElideMode(Qt.ElideRight)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.setMinimumWidth(140)
    def tabSizeHint(self,index):
        return QSize(tab_width(max(120,self.owner.width()-90),self.count()),39)
    def minimumTabSizeHint(self,index):
        return self.tabSizeHint(index)
    def mousePressEvent(self,event):
        self.end()
        super().mousePressEvent(event)
        point=event.position().toPoint()
        idx=self.tabAt(point)
        if idx<0:return
        if event.button()==Qt.MiddleButton:
            action(self.owner,"close",idx)
            return
        if event.button()==Qt.RightButton:
            page=self.owner.tabs.widget(idx)
            if not page:return
            menu=QMenu(self)
            pin=menu.addAction("Keep active" if LANG else "Не выгружать из памяти")
            pin.setCheckable(True)
            pin.setChecked(page.residency.protected)
            separate=menu.addAction("Move to new window" if LANG else "Перенести в новое окно")
            separate.setEnabled(self.count()>1)
            picked=menu.exec(event.globalPosition().toPoint())
            if picked==separate and isValid(page):
                self.owner.detach(self.owner.tabs.indexOf(page),event.globalPosition().toPoint())
            if picked==pin and isValid(page):
                page.residency.keep(pin.isChecked())
        elif event.button()==Qt.LeftButton:
            self.press=(idx,point)
    def mouseMoveEvent(self,event):
        if not self.press or not event.buttons() & Qt.LeftButton:
            self.end()
            return super().mouseMoveEvent(event)
        idx,origin=self.press
        point=event.position().toPoint()
        if idx>=self.count():return self.end()
        if not self.ghost:
            if (point-origin).manhattanLength()<QApplication.startDragDistance():return
            rect=self.tabRect(idx)
            self.motion=Drag(idx,origin.x()-rect.x(),rect.width())
            self.ghost=QLabel(self.owner)
            self.ghost.setTextFormat(Qt.PlainText)
            self.ghost.setObjectName("floatingTab")
            self.ghost.setFixedSize(rect.size())
            self.ghost.setText(self.fontMetrics().elidedText(self.tabText(idx).replace("&&","&"),Qt.ElideRight,rect.width()-34))
            self.ghost.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.ghost.show()
            self.ghost.raise_()
            self.marker=QWidget(self.owner)
            self.marker.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.marker.setStyleSheet("background:#8c91ff;border-radius:2px")
            self.marker.resize(4,30)
        cursor=self.mapTo(self.owner,point)
        self.ghost.move(self.motion.position(cursor.x(),self.owner.width()),self.mapTo(self.owner,QPoint(0,0)).y())
        rects=[self.tabRect(i) for i in range(self.count())]
        self.dest=self.motion.target(point.x(),[(r.x(),r.width()) for r in rects])
        r=rects[self.dest]
        self.marker.move(self.mapTo(self.owner,QPoint(r.left() if self.dest<idx else r.right()-3,5)))
        self.marker.setVisible(self.dest!=idx)
        self.marker.raise_()
        if self.outside(point):
            self.marker.hide()
            self.ghost.move(self.ghost.x(),max(0,min(self.owner.height()-self.ghost.height(),cursor.y()-18)))
            self.ghost.setText("↗  "+("New window" if LANG else "Новое окно"))
        else:
            self.ghost.setText(self.fontMetrics().elidedText(self.tabText(idx).replace("&&","&"),Qt.ElideRight,self.ghost.width()-34))
    def outside(self,point):
        cursor=self.mapTo(self.owner,point)
        return outside_strip(cursor.x(),point.y(),self.owner.width(),self.height(),self.count())
    def mouseReleaseEvent(self,event):
        move=(self.press[0],self.dest) if self.ghost and self.press else None
        self.end()
        super().mouseReleaseEvent(event)
        if move:
            pos=event.globalPosition().toPoint()
            for w in list(windows):
                if w!=self.owner and w.isVisible() and w.strip.rect().contains(w.strip.mapFromGlobal(pos)):
                    if transfer_tab(self.owner,w,move[0]):
                        w.raise_()
                        w.activateWindow()
                        return
            if self.outside(event.position().toPoint()):
                self.owner.detach(move[0],pos)
                return
        if move and max(move)<self.count() and move[0]!=move[1]:
            self.moveTab(*move)
            self.setCurrentIndex(move[1])
    def end(self):
        if self.ghost:
            for widget in (self.ghost,self.marker):
                widget.hide()
                widget.deleteLater()
        self.press=self.ghost=None
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:self.end()
        super().keyPressEvent(event)

class Tab(QWidget):
    loadFinished=Signal(bool)
    urlChanged=Signal(QUrl)
    iconChanged=Signal(QIcon)
    titleChanged=Signal(str)
    def url(self):return self.view.url() if self.view else self.pending
    def title(self):return self.view.title() if self.view else self.pending.host()
    def page(self):return self.view.page()
    def back(self):
        if self.view:self.view.back()
    def forward(self):
        if self.view:self.view.forward()
    def reload(self):
        if self.view:self.view.reload()
    def setUrl(self,url):
        if not self.view:self.create_web()
        self.view.setUrl(url)
    def create_web(self):
        browser=self.browser
        profile=browser.engine
        self.view=QWebEngineView(self)
        self.view.setPage(QWebEnginePage(profile,self.view))
        self.view.setZoomFactor(browser.network.zoom/100)
        self.view.setFocusPolicy(Qt.StrongFocus)
        self.setFocusProxy(self.view)
        self.stack.addWidget(self.view)
        self.stack.setCurrentWidget(self.view)
        self.failure=Failure(self,browser)
        self.failure.setGeometry(self.rect())
        self.view.loadStarted.connect(self.residency.navigated)
        for name in ("loadFinished","urlChanged","titleChanged","iconChanged"):
            getattr(self.view,name).connect(getattr(self,name).emit)
        def fullscreen(req):
            if req.toggleOn() and QMessageBox.question(self,"chrust",req.origin().host()+(" • Fullscreen?" if LANG else " • Разрешить полный экран?"))!=QMessageBox.Yes:
                req.reject()
                return
            req.accept()
            if req.toggleOn():self.browser.showFullScreen()
            else:self.browser.showNormal()
        self.page().fullScreenRequested.connect(fullscreen)
        self.page().lifecycleStateChanged.connect(self.lifecycle)
        if self.home:
            self.home.hide()
            self.stack.removeWidget(self.home)
            self.home.deleteLater()
        else:
            browser.strip.setTabTextColor(browser.tabs.indexOf(self),QColor())
        self.home=self.search=self.links=self.logo=None
    def lifecycle(self,state):
        i=self.browser.tabs.indexOf(self)
        if i>=0:
            asleep=state==QWebEnginePage.LifecycleState.Discarded
            self.browser.strip.setTabTextColor(i,QColor("#8691ac") if asleep else QColor())
            self.browser.strip.setTabToolTip(i,("Sleeping" if LANG else "Выгружена из памяти") if asleep else self.title())
    def selected(self,yes):
        self.residency.visible(yes)
        if not yes:return
        if not self.view and not self.pending.isEmpty():
            self.setUrl(self.pending)
        if self.view and self.page().lifecycleState()!=QWebEnginePage.LifecycleState.Active:
            self.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
    def reduce(self,delay):
        if not self.view:return
        ticket=self.residency.inspect(delay,blocked(self))
        if ticket is None:return
        def checked(clean):
            if not isValid(self) or not isValid(self.view):return
            if self.residency.approve(ticket,clean is True and not blocked(self) and self.browser.network.delay>0):
                self.page().setLifecycleState(QWebEnginePage.LifecycleState.Discarded)
        self.page().runJavaScript("globalThis.chrustCanSleep?.() === true",1,checked)

    def __init__(self, browser,pending=None):
        super().__init__(browser.tabs)
        from PySide6.QtWidgets import QStackedLayout
        self.stack = QStackedLayout(self)
        self.browser=browser
        self.residency=Residency()
        self.pending=pending or QUrl()
        self.view=self.home=None
        if pending:return
        self.home = QWidget(self)
        self.stack.addWidget(self.home)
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
            self.browser.address.setText(search.text())
            action(self.browser, "go", -1)

        search.returnPressed.connect(submit)
        from PySide6.QtWidgets import QGridLayout
        shortcuts=QWidget()
        self.links=QGridLayout(shortcuts)
        self.links.setSpacing(12)
        layout.addWidget(shortcuts,alignment=Qt.AlignHCenter)
        if browser.data.session:
            restore = QPushButton(("Restore session" if LANG else "Открыть прошлый сеанс"))
            restore.clicked.connect(lambda:self.browser.restore())
            layout.addWidget(restore, alignment=Qt.AlignCenter)
        layout.addStretch(5)
        self.configure(browser)
        reveal(self.home)

    def shortcuts(self,browser):
        if not self.home:return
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
                b.customContextMenuRequested.connect(lambda pos,j=i,w=b:self.change(self.browser,j,w.mapToGlobal(pos)))
            else:
                b.clicked.connect(lambda:self.change(self.browser))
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
        for w in windows:
            for i in range(w.tabs.count()):w.tabs.widget(i).shortcuts(w)

    def configure(self, browser):
        if self.view:
            self.view.setZoomFactor(browser.network.zoom/100)
            return
        if not self.home:return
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


windows=[]
class Browser(QMainWindow):
    url = QUrl

    def __init__(self,root=None,empty=False):
        super().__init__()
        private = bool(os.getenv("CHRUST_PRIVATE"))
        folder = Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share") / "iskra"
        self.root=root or self
        self.closed_tabs=root.closed_tabs if root else ClosedTabs()
        self.data = root.data if root else Profile(None if private else folder / "profile.json")
        self.domains = root.domains if root else DomainList()
        self.new_title = ("New tab" if LANG else "Новая вкладка")
        self.network = root.network if root else Network(self, None if private else folder)
        self.button = QPushButton("⚙", self)
        self.button.setToolTip(("Settings" if LANG else "Настройки"))
        self.button.clicked.connect(lambda: self.network.edit())
        self.vpn_button=QPushButton("VPN")
        self.vpn_button.setObjectName("vpnChip")
        self.vpn_button.setMinimumWidth(56)
        self.vpn_button.clicked.connect(lambda:self.network.edit(True))
        self.vpn_button.setStyleSheet("color:#13b982; font-weight:700" if self.network.active else "")
        if root:self.setAttribute(Qt.WA_DeleteOnClose)
        windows.append(self)
        QShortcut(QKeySequence("Ctrl+N"),self).activated.connect(self.new_window)

        self.private=private
        self._engine=None
        self.sweep=QTimer(self)
        self.sweep.setInterval(5000)
        self.sweep.timeout.connect(self.conserve)
        self.sweep.start()
        self.setWindowTitle(("chrust · Private window" if LANG else "chrust · Приватное окно") if private else ("chrust" if LANG else "chrust"))
        self.resize(1160, 780)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.strip = Strip(self)
        self.strip.setDrawBase(False)
        self.strip.setExpanding(False)
        self.strip.setUsesScrollButtons(True)
        self.strip.setTabsClosable(True)
        self.strip.setMovable(False)
        self.strip.currentChanged.connect(self.tabs.setCurrentIndex)
        self.strip.tabCloseRequested.connect(lambda i: action(self, "close", i))
        self.strip.tabMoved.connect(lambda a,b: self.tabs.tabBar().moveTab(a,b))
        self.tabs.currentChanged.connect(self.strip.setCurrentIndex)
        top = QToolBar()
        top.setMovable(False)
        top.setObjectName("strip")
        wrap=QWidget()
        strip_layout=QHBoxLayout(wrap)
        strip_layout.setContentsMargins(0,0,0,0)
        strip_layout.setSpacing(4)
        strip_layout.addWidget(self.strip)
        top.addWidget(wrap)
        self.addToolBar(top)
        self.addToolBarBreak()
        self.tabs.tabBar().hide()
        self.setCentralWidget(self.tabs)
        build_toolbar(self,strip_layout,Downloads,bool(LANG))
        self.configure()
        if empty:return
        action(self, "new", -1)
        if root:return
        if self.network.launch_mode==1 and self.data.session:
            self.restore()
        elif self.network.launch_mode==2:
            u=site(self.network.start_page)
            if u:self.tabs.currentWidget().setUrl(QUrl(u))

    def configure(self):
        dark = self.network.dark
        self.setStyleSheet(theme(dark)+"QLabel#floatingTab{background:#565cff;color:white;font-size:13px;border-radius:12px;padding:0 12px}")
        caption(self, dark)
        paint_toolbar(self,bool(LANG))
        for i in range(self.tabs.count()):
            self.tabs.widget(i).configure(self)

    @property
    def engine(self):
        global QWebEngineView,QWebEnginePage
        if self.root is not self:return self.root.engine
        if self._engine is not None:return self._engine
        from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage,QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self._engine = QWebEngineProfile(self) if self.private else QWebEngineProfile.defaultProfile()
        self.network.update_engine()
        script=QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(1)
        script.setSourceCode(guard_script())
        self.engine.scripts().insert(script)
        self._engine.downloadRequested.connect(self.dispatch_download)
        return self._engine

    def dispatch_download(self,job):
        for w in windows:
            if any(w.tabs.widget(i).view and w.tabs.widget(i).page()==job.page() for i in range(w.tabs.count())):
                return w.downloads.request(job)
        if windows:windows[-1].downloads.request(job)

    def new_window(self):
        w=Browser(self.root)
        w.show()
        w.address.setFocus()

    def detach(self,index,pos):
        return detach_window(self,index,pos)

    def callback(self,command):
        return lambda checked=False:action(self,command,-1)

    def selection(self,idx):
        for i in range(self.tabs.count()):self.tabs.widget(i).selected(i==idx)
    def conserve(self):
        if not self.network.delay:return
        for i in range(self.tabs.count()):
            if i!=self.tabs.currentIndex():self.tabs.widget(i).reduce(self.network.delay)
    def refresh(self, *args):
        page = self.tabs.currentWidget()
        if page:
            self.address.setText(page.url().toString())
            loaded = not page.url().isEmpty()
            self.back.setEnabled(loaded)
            self.forward.setEnabled(loaded)
        refresh_star(self)

    def save(self, method, *args):
        try:
            method(*args)
        except OSError as error:
            self.statusBar().showMessage(f"Не удалось сохранить профиль — {error}", 10000)

    def bookmark(self):
        page = self.tabs.currentWidget()
        if page:
            self.save(self.data.toggle, page.url().toString(), page.title())
            refresh_star(self)

    def open_url(self, url):
        action(self, "new", -1)
        self.tabs.currentWidget().setUrl(QUrl(url))

    def restore(self):
        restore_session(self,self.data.session)

    def populate(self):
        self.library.clear()
        self.library.addAction(("New window   Ctrl+N" if LANG else "Новое окно   Ctrl+N")).triggered.connect(self.new_window)
        self.library.addAction(("Reopen closed tab   Ctrl+Shift+T" if LANG else "Вернуть вкладку   Ctrl+Shift+T")).triggered.connect(self.callback("reopen"))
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
            self.closed_tabs.clear()
            self.save(self.data.clear_history)

    def closeEvent(self, event):
        urls = [self.tabs.widget(i).url().toString() for i in range(self.tabs.count())]
        if self in windows:windows.remove(self)
        if not windows:self.save(self.data.remember, urls if self.network.values["history"] else [])
        self.sweep.stop()
        if self.root is self and windows:
            while self.tabs.count():
                tab=self.tabs.widget(0)
                self.tabs.removeTab(0)
                tab.deleteLater()
            self.strip.hide()
        super().closeEvent(event)

    def make_page(self,pending=None):
        page = Tab(self,pending)

        def title(text):
            i = page.browser.tabs.indexOf(page)
            if i >= 0:
                page.browser.strip.setTabText(i, text[:32].replace("&", "&&") or ("New tab" if LANG else "Новая вкладка"))

        def sync(*args):
            if page == page.browser.tabs.currentWidget():
                page.browser.refresh()

        def finished(ok):
            if ok and page.browser.network.values["history"]:
                page.browser.save(page.browser.data.visit, page.url().toString(), page.title())
            if page == page.browser.tabs.currentWidget() and not page.browser.address.isModified():
                page.browser.refresh()

        def icon(value):
            i = page.browser.tabs.indexOf(page)
            if i >= 0:
                page.browser.strip.setTabIcon(i, value)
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


QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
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
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent,QPointF
    def drag_check():
        strip=window.strip
        original=window.tabs.currentWidget()
        window.new.click()
        app.processEvents()
        dest=window.tabs.currentWidget()
        start=strip.tabRect(0).center()
        end=QPoint(window.width()-40,start.y())
        def send(kind,pos,key,buttons):
            event=QMouseEvent(kind,QPointF(pos),QPointF(strip.mapToGlobal(pos)),key,buttons,Qt.NoModifier)
            QApplication.sendEvent(strip,event)
        send(QEvent.MouseButtonPress,start,Qt.LeftButton,Qt.LeftButton)
        send(QEvent.MouseMove,end,Qt.NoButton,Qt.LeftButton)
        assert strip.ghost and strip.ghost.width()==strip.tabRect(0).width()
        assert strip.ghost.geometry().right()<window.width()
        send(QEvent.MouseButtonRelease,end,Qt.LeftButton,Qt.NoButton)
        assert strip.ghost is None and window.tabs.widget(1)==original
        assert window.tabs.currentWidget()==original and window.tabs.widget(0)==dest
        start=strip.tabRect(0).center()
        end=QPoint(start.x(),start.y()+165)
        send(QEvent.MouseButtonPress,start,Qt.LeftButton,Qt.LeftButton)
        send(QEvent.MouseMove,end,Qt.NoButton,Qt.LeftButton)
        send(QEvent.MouseButtonRelease,end,Qt.LeftButton,Qt.NoButton)
        assert len(windows)==2 and windows[-1].tabs.currentWidget()==dest and dest.browser==windows[-1]
        windows[-1].close()
        assert window.tabs.currentWidget()==original and window._engine is None
    drag_check()
    window.network.build()
    reset_form(window.network)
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
    assert window.network.quick[-1]==["Sample",site("example.org")]
    assert json.loads(window.network.store.value("quick09"))[-1][0]=="Sample"
    assert page.links.count()==6
    from nacl.public import PublicKey,SealedBox
    pair_test=Pair(window.network.store)
    raw=base64.urlsafe_b64decode(pair_test.arg[2:]+"=")
    payload=["CH-AB12-CD34-EF56",raw[32:].hex(),"https://example.org/test",int(time.time())+500,int(time.time())+300]
    token="CH3-"+base64.urlsafe_b64encode(SealedBox(PublicKey(raw[:32])).encrypt(json.dumps(payload).encode())).decode().rstrip("=")
    grant=Path(os.environ["XDG_DATA_HOME"])/"test.chrustvpn"
    grant.write_text(token)
    try:pair_test.accept(token,"CH-AAAA-BBBB-CCCC")
    except ValueError:pass
    else:raise AssertionError("Wrong account code accepted")
    assert pair_test.accept(activation_file(grant,payload[0]),payload[0])[0]==payload[2]
    for other in (pair_test,Pair(window.network.store)):
        try:other.accept(token,payload[0])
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
        assert page.home is None
        renderer=page.page()
        action(window,"new",-1)
        other=window.detach(0,window.pos())
        assert other.tabs.currentWidget()==page and page.page()==renderer and page.title()=="Test"
        assert transfer_tab(other,window,0)
        assert page.page()==renderer and page.browser==window
        action(window,"close",0)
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
            assert not hasattr(net,"pool") and site("example.org")=="https://example.org/"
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
