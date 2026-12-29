import os
from pathlib import Path
from PySide6.QtWidgets import QMenu, QMessageBox, QStatusBar
from PySide6.QtCore import QUrl, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                               QToolBar, QLineEdit, QPushButton)


from PySide6.QtCore import Qt, QStandardPaths
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QDockWidget, QFileDialog, QScrollArea)


from PySide6.QtCore import QSettings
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
        self.toggled.connect(self.animate)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 74, 34)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def animate(self, on):
        slide_switch(self,on)
    def move_thumb(self, value):
        self.position = value
        self.update()

    def paintEvent(self, event):
        draw_switch(self)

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


def reveal(panel):
    if panel:fade(panel,lambda:panel.setGraphicsEffect(None))

from PySide6.QtGui import QRadialGradient,QLinearGradient,QPainterPath
from PySide6.QtCore import QPointF,QEasingCurve,QPropertyAnimation
from PySide6.QtWidgets import QToolButton,QGraphicsOpacityEffect

class GlassTile(QToolButton):
    def __init__(self):
        super().__init__()
        self.light=0.
        self.tween=None

    def animate(self,end):
        if os.getenv("CHRUST_REDUCED_MOTION"):return
        if self.tween is None:
            self.tween=QVariantAnimation(self)
            self.tween.setEasingCurve(QEasingCurve.OutCubic)
            self.tween.valueChanged.connect(self.intensity)
        self.tween.stop()
        self.tween.setDuration(270 if end else 185)
        self.tween.setStartValue(self.light)
        self.tween.setEndValue(end)
        self.tween.start()

    def intensity(self,value):
        self.light=value
        self.update()

    def enterEvent(self,event):
        super().enterEvent(event)
        self.animate(1.)

    def leaveEvent(self,event):
        super().leaveEvent(event)
        self.animate(0.)

    def paintEvent(self,event):
        super().paintEvent(event)
        t=self.light
        if t<=0.:return
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            shape=QPainterPath()
            shape.addRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),20,20)
            p.setClipPath(shape)
            shine=QRadialGradient(QPointF(self.width()*(.13+.62*t),1),self.width()*.72)
            shine.setColorAt(0,QColor(232,250,255,int(115*t)))
            shine.setColorAt(1,QColor(162,185,255,0))
            p.fillPath(shape,shine)
            p.setPen(QPen(QColor(246,254,255,int(205*t)),1.6))
            p.drawPath(shape)
        finally:p.end()


class GlassHome(QWidget):
    def __init__(self,tab):
        super().__init__(tab)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.brushes=None
        self.swell=1.
        if not os.getenv("CHRUST_REDUCED_MOTION"):
            self.swell=0.
            self.intro=QVariantAnimation(self)
            self.intro.setDuration(640)
            self.intro.setStartValue(0.)
            self.intro.setEndValue(1.)
            self.intro.setEasingCurve(QEasingCurve.OutCubic)
            self.intro.valueChanged.connect(self.flow)
            self.intro.start()

    def flow(self,value):
        self.swell=value
        self.update(0,int(self.height()*.39),self.width(),int(self.height()*.61)+2)

    def backdrop(self,dark):
        sky=QLinearGradient(0,0,1,1)
        for t,color in zip((0,.48,1),("#101831","#171731","#101f34") if dark else ("#e0eafe","#f6f5ff","#dff4ff")):
            sky.setColorAt(t,QColor(color))
        layers=[]
        for x,y,r,color in [(.09,.12,.58,"#5365ed"),(.92,.9,.57,"#168dbb"),(.73,.01,.46,"#9362ec")]:
            glow=QRadialGradient(QPointF(x,y),r)
            for stop,a in [(0,91 if dark else 60),(.56,36 if dark else 24),(1,0)]:
                ink=QColor(color)
                ink.setAlpha(a)
                glow.setColorAt(stop,ink)
            layers.append((QRectF(x-r,y-r,2*r,2*r),glow))
        return sky,layers

    def paintEvent(self,event):
        dark=self.parentWidget().browser.network.dark
        if self.brushes is None or self.last_dark!=dark:
            self.brushes=self.backdrop(dark)
            self.last_dark=dark
        sky,layers=self.brushes
        p=QPainter(self)
        try:
            p.scale(self.width(),self.height())
            p.fillRect(QRectF(0,0,1,1),sky)
            for rect,glow in layers:p.fillRect(rect,glow)
            p.setRenderHint(QPainter.Antialiasing)
            edge=QPen(QColor(255,255,255,35 if dark else 150))
            edge.setWidthF(1.0)
            edge.setCosmetic(True)
            p.setPen(edge)
            p.setBrush(QColor(255,255,255,8 if dark else 46))
            arc=QPainterPath(QPointF(-.05,.72))
            delta=(1.-self.swell)*.14
            arc.cubicTo(.26,.26+delta,.68,1.30-delta,1.06,.40+delta)
            arc.lineTo(1.06,1.1)
            arc.lineTo(-.05,1.1)
            arc.closeSubpath()
            p.drawPath(arc)
            ribbon=QPainterPath(QPointF(-.05,.72))
            ribbon.cubicTo(.26,.26+delta,.68,1.30-delta,1.06,.40+delta)
            ribbon.cubicTo(.70,1.43-delta,.31,.24+delta,-.05,.72)
            glint=QLinearGradient(0,.68,1,.76)
            for x,a in [(0,0),(.18,55),(.39,2),(.70,40),(.91,85),(1,0)]:
                glint.setColorAt(x,QColor(221,246,255,a if dark else min(240,a*3)))
            p.fillPath(ribbon,glint)
            p.setClipPath(arc)
            gleam=QRadialGradient(QPointF(.1+.78*self.swell,.78),.30)
            gleam.setColorAt(0,QColor(109,207,255,36 if dark else 49))
            gleam.setColorAt(1,QColor(134,126,255,0))
            p.fillPath(arc,gleam)
        finally:p.end()

class SearchBar(QLineEdit):
    def focusInEvent(self,event):
        super().focusInEvent(event)
        focus_glow(self,True)
    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        focus_glow(self,False)

class LinkEditor(QDialog):
    def validate(self,*_):validate_link(self,bool(LANG))

class Finder(QDialog):
    def filter_rows(self,text):
        self.catalog.filter(self,text)
    def choose(self,*_):
        if self.results.currentRow()>=0:self.accept()
    def step(self,d):
        if self.results.count():self.results.setCurrentRow((self.results.currentRow()+d)%self.results.count())
    def previous_row(self):self.step(-1)
    def next_row(self):self.step(1)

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
        direct_connection()
        self.store = QSettings(str(folder/"network.ini"), QSettings.IniFormat) if folder else None
        self.active = False
        self.raw = ""
        self.setObjectName("settings")
        self.resize(820,636)
        self.sections=None
        read_settings(self,bool(LANG),QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        self.quick=quick_links(self.pref("quick09","null"),bool(LANG))
        if self.store:
            for k in ("enabled","auto","exclusive","server"):self.store.remove(k)
    make_switch=staticmethod(Switch)
    def make_vpn(self):
        load_vpn(globals())
        vpn_tab(self,LANG)
    def data_buttons(self,group):
        data_controls(self,group,bool(LANG))
    def clear_cache(self):clear_data(self,self.parent(),"cache",bool(LANG))
    def clear_cookies(self):clear_data(self,self.parent(),"cookies",bool(LANG))
    def clear_history(self):clear_data(self,self.parent(),"history",bool(LANG))
    def pick_folder(self):
        self.paths.setText(QFileDialog.getExistingDirectory(self,"chrust",self.paths.text()) or self.paths.text())
    def build(self):
        settings_shell(self,Sections,bool(LANG))
    def section_changed(self,index):
        self.cancel_button.setVisible(index!=1)
        self.apply_button.setText(("Done" if LANG else "Готово") if index==1 else ("Apply" if LANG else "Применить"))
        reveal(self.sections.widget(index))
    def pref(self,k,v):
        return self.store.value(k,v,type=type(v)) if self.store else v

    def update_engine(self):
        p=self.parent().engine
        apply_engine(self,p)
        p.cookieStore().setCookieFilter(lambda req,block=self.values["third"]: not (block and req.thirdParty))
    def route(self,enabled,raw):
        change_route(self,windows,enabled,raw)
    def apply(self):
        apply_settings(self,windows,bool(LANG))
    def edit(self,suggest=False):
        if self.sections is None:self.build()
        caption(self,self.dark)
        reset_form(self)
        self.sections.setCurrentIndex(int(suggest))
        return self.exec()==QDialog.Accepted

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
            tab_menu(self,idx,event.globalPosition().toPoint(),bool(LANG))
        elif event.button()==Qt.LeftButton:
            self.press=(idx,point)
    def mouseMoveEvent(self,event):
        if not self.press or not event.buttons() & Qt.LeftButton:
            self.end()
            return super().mouseMoveEvent(event)
        drag_to(self,event.position().toPoint(),bool(LANG))
    def outside(self,point):
        cursor=self.mapTo(self.owner,point)
        return outside_strip(cursor.x(),point.y(),self.owner.width(),self.height(),self.count())
    def mouseReleaseEvent(self,event):
        move=(self.press[0],self.dest) if self.ghost and self.press else None
        self.end()
        super().mouseReleaseEvent(event)
        if move:drop_tab(self,event,list(windows),move)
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
    tile_type=GlassTile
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
        if hasattr(self,"draft"):del self.draft
        if not self.view:self.create_web()
        self.view.setUrl(url)
    def navigated(self):
        if self.browser.screen_tab is self:self.browser.exit_screen()
        self.navigation_id+=1
        if self.browser.hints and self.browser.tabs.currentWidget()==self:self.browser.hints.forget()
        self.residency.navigated()
    def loading_status(self,info):
        loading_status(self,info,bool(LANG))
    def retry_page(self):
        if self.failure:self.setUrl(self.failure.target)
    def error_vpn(self):
        if self.browser.network.edit(True):self.retry_page()
    def permission_requested(self,request):
        if self.permission_busy:
            request.deny()
            return
        self.permission_busy=True
        try:handle_permission(self,request,bool(LANG))
        finally:self.permission_busy=False
    def fullscreen(self,request):
        fullscreen_request(self,request,bool(LANG))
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
        self.failure=None
        self.navigation_id=0
        self.permission_busy=False
        self.page().loadingChanged.connect(self.loading_status)
        self.page().permissionRequested.connect(self.permission_requested)
        self.view.loadStarted.connect(self.navigated)
        self.view.loadProgress.connect(self.progress)
        self.page().findTextFinished.connect(self.search_result)
        for name in ("loadFinished","urlChanged","titleChanged","iconChanged"):
            getattr(self.view,name).connect(getattr(self,name).emit)
        self.page().fullScreenRequested.connect(self.fullscreen)
        self.page().lifecycleStateChanged.connect(self.lifecycle)
        if self.home:
            self.home.hide()
            self.stack.removeWidget(self.home)
            self.home.deleteLater()
        else:
            browser.strip.setTabTextColor(browser.tabs.indexOf(self),QColor())
        self.home=self.search=self.links=self.logo=None
    def search_result(self,result):
        w=self.browser
        if w.tabs.currentWidget()==self and getattr(w,"find_target",None)==self:
            w.find_count.setText(f"{result.activeMatch()} / {result.numberOfMatches()}" if w.find_input.text() else "")

    def update_title(self,text):page_event(self,"title",text)
    def update_icon(self,value):page_event(self,"icon",value)
    def update_address(self,url):page_event(self,"url",url)
    def finish_navigation(self,ok):page_event(self,"finished",ok)
    def progress(self,n):loading_line(self,n)
    def lifecycle(self,state):
        self.residency.set_discarded(state==QWebEnginePage.LifecycleState.Discarded)
        page_lifecycle(self,state,bool(LANG))
    def selected(self,yes):
        self.residency.visible(yes)
        if not yes:
            if self.home:release_home(self)
            return
        if not self.view and self.pending.isEmpty() and not self.home:
            build_home(self,SearchBar,GlassHome,bool(LANG))
            reveal(self.logo)
        if not self.view and not self.pending.isEmpty():
            self.setUrl(self.pending)
        if self.view and self.page().lifecycleState()!=QWebEnginePage.LifecycleState.Active:
            self.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
    def check_idle(self,ticket,manual):
        def checked(clean):
            if not isValid(self) or not isValid(self.view):return
            if self.residency.approve(ticket,clean is True and not blocked(self) and (manual or self.browser.network.delay>0)):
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
    def submit(self):
        self.browser.address.setText(self.search.text())
        action(self.browser,"go",-1)

    def restore_session(self):
        self.browser.restore()

    def shortcuts(self,browser):
        render_links(self,bool(LANG))

    def bind_link(self,button,index,url):
        if not url:
            button.clicked.connect(lambda:self.change(self.browser))
            return
        button.clicked.connect(lambda:self.setUrl(QUrl(url)))
        button.setContextMenuPolicy(Qt.CustomContextMenu)
        button.customContextMenuRequested.connect(lambda pos:self.change(self.browser,index,button.mapToGlobal(pos)))

    def change(self,browser,index=None,pos=None):
        change_link(self,windows,LinkEditor,bool(LANG),index,pos)

    def configure(self, browser):
        style_home(self,bool(LANG))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self,"loading_line",None):self.loading_line.resize(self.width(),3)
        if getattr(self,"failure",None):
            self.failure.setGeometry(self.rect())
            self.failure.raise_()


class Downloads(QDockWidget):
    def __init__(self, browser):
        super().__init__(("Downloads" if LANG else "Загрузки"), browser)
        browser.addDockWidget(Qt.BottomDockWidgetArea, self)
        self.hide()

        QShortcut(QKeySequence("Ctrl+J"), browser).activated.connect(self.toggle)

    def toggle(self):
        ensure_downloads(self,bool(LANG))
        self.setVisible(not self.isVisible())
        if self.isVisible():reveal(self.widget())

    def choose(self,suggested):
        return select_download(self,suggested,bool(LANG))
    def request(self,job):
        target=prepare_download(self,job,bool(LANG))
        if not target:return
        name,path=target
        status,cancel=download_row(self,job,name,path,bool(LANG))
        def update(*_):
            if not isValid(status) or not isValid(job):return
            if update_download(job,status,cancel,bool(LANG)):
                job.receivedBytesChanged.disconnect(update)
                job.stateChanged.disconnect(update)
                job.deleteLater()
        job.receivedBytesChanged.connect(update)
        job.stateChanged.connect(update)
        update()
        job.accept()

windows=[]
from PySide6.QtCore import QObject,QEvent

class LoginHints(QObject):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.serial=0
        self.bar=None
        self.wait=QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.timeout.connect(self.query)
        self.cached=None
        self.users=[]
        self.expiry=QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.forget)
        owner.tabs.currentChanged.connect(self.forget)
        app.focusChanged.connect(self.focus_changed)

    def forget(self,*_):
        self.cached=None
        self.users=[]
        self.expiry.stop()
        self.dismiss()

    def focus_changed(self,previous,current):
        if previous is not None and isValid(previous):previous.removeEventFilter(self)
        if current is None or current.window()!=self.owner:
            self.dismiss()
            return
        if self.bar and self.bar.isAncestorOf(current):return
        tab=self.owner.tabs.currentWidget()
        if tab and tab.view and (current==tab.view or tab.view.isAncestorOf(current)):
            current.installEventFilter(self)
        else:self.dismiss()

    def matches(self,site,prefix):
        stat=(PROFILE_FOLDER/"passwords.dpapi").stat()
        key=(site,stat.st_mtime_ns,stat.st_size,stat.st_ino)
        if self.cached!=key:
            self.users=PasswordBook(PROFILE_FOLDER).site_users(site)
            self.cached=key
        self.expiry.start(60000)
        part=prefix.lower()
        found=[]
        for user in self.users:
            if user.lower().startswith(part):
                found.append(user)
                if len(found)==4:break
        return found

    def dismiss(self,*_):
        self.serial+=1
        self.wait.stop()
        if self.bar:
            self.bar.hide()
            self.owner.removeToolBar(self.bar)
            self.bar.deleteLater()
            self.bar=None

    def eventFilter(self,obj,event):
        kind=event.type()
        if kind not in (QEvent.KeyRelease,QEvent.InputMethod,QEvent.MouseButtonPress):return False
        if not self.owner.isActiveWindow() or not isinstance(obj,QWidget):return False
        if self.bar and (obj==self.bar or self.bar.isAncestorOf(obj)):return False
        self.dismiss()
        if kind==QEvent.MouseButtonPress:return False
        tab=self.owner.tabs.currentWidget()
        if not tab or not tab.view or not (tab.view==obj or tab.view.isAncestorOf(obj)):return False
        if kind==QEvent.KeyRelease and event.key() in (Qt.Key_Escape,Qt.Key_Return,Qt.Key_Enter):return False
        if tab.url().scheme()=="https":self.wait.start(220)
        return False

    def current(self,tab,serial,nav):
        return (isValid(self) and isValid(tab) and self.serial==serial and
                self.owner.isActiveWindow() and self.owner.tabs.currentWidget()==tab and
                tab.navigation_id==nav and not tab.page().isLoading())

    def query(self):
        tab=self.owner.tabs.currentWidget()
        if not tab or not tab.view:return
        serial,nav=self.serial,tab.navigation_id
        def ready(prefix):
            if not isinstance(prefix,str) or not prefix or not self.current(tab,serial,nav):return
            site=PasswordBook.current_origin(bytes(tab.url().toEncoded()).decode("ascii"))
            try:users=self.matches(site,prefix)
            except Exception:return
            if not users:return
            bar=self.bar=QToolBar(self.owner)
            bar.setMovable(False)
            bar.setObjectName("findBar")
            label=QLabel(("Sign in · " if LANG else "Войти · ")+site)
            label.setTextFormat(Qt.PlainText)
            bar.addWidget(label)
            def pick(user):
                if not self.current(tab,serial,nav):return
                self.dismiss()
                load_passwords(globals())
                password_manager(self.owner,True,(site,user,prefix))
            for user in users:
                button=QPushButton(user.replace("&","&&"))
                button.setMaximumWidth(260)
                button.setFocusPolicy(Qt.NoFocus)
                button.clicked.connect(lambda checked=False,u=user:pick(u))
                bar.addWidget(button)
            close=QPushButton("×")
            close.clicked.connect(self.dismiss)
            bar.addWidget(close)
            self.owner.addToolBarBreak()
            self.owner.addToolBar(bar)
            bar.show()
        tab.page().runJavaScript(LOGIN_HINT,1,ready)

class Browser(QMainWindow):
    def zoom_in(self):page_control(self,"in",bool(LANG))
    def zoom_out(self):page_control(self,"out",bool(LANG))
    def reset_zoom(self):page_control(self,"reset",bool(LANG))
    def toggle_mute(self):page_control(self,"mute",bool(LANG))
    def close_tab(self,index):
        action(self,"close",index)
    def after_move(self,*_):
        QTimer.singleShot(0,self.refresh)
    url = QUrl

    def __init__(self,root=None,empty=False):
        super().__init__()
        private = bool(os.getenv("CHRUST_PRIVATE"))
        folder = PROFILE_FOLDER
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
        self.vpn_button.clicked.connect(self.open_vpn)
        self.vpn_button.setStyleSheet("color:#13b982; font-weight:700" if self.network.active else "")
        if root:self.setAttribute(Qt.WA_DeleteOnClose)
        windows.append(self)
        self.find_target=None
        self.screen_tab=None
        self.private=private
        self._engine=None
        build_chrome(self,Strip,Downloads,bool(LANG))
        self.hints=LoginHints(self) if os.name=="nt" and not private else None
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
        if getattr(self,"painted_dark",None)!=dark:
            self.setStyleSheet(theme(dark))
            caption(self, dark)
            self.painted_dark=dark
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
        self._engine.setPersistentPermissionsPolicy(QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime)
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

    def begin_find(self):find_action(self,"begin",bool(LANG))
    def end_find(self):find_action(self,"close",bool(LANG))
    def search_changed(self,*_):find_action(self,"change",bool(LANG))
    def find_next(self):find_action(self,"next",bool(LANG))
    def find_previous(self):find_action(self,"back",bool(LANG))
    def free_memory(self):sweep_all(self,list(windows),bool(LANG))
    def selection(self,idx):
        if self.screen_tab is not None and self.screen_tab!=self.tabs.currentWidget():self.exit_screen()
        select_page(self,idx)

    def enter_screen(self,tab,message):
        if self.screen_tab is not None:return
        self.screen_tab=tab
        self.screen_maximized=self.isMaximized()
        if self.hints:self.hints.dismiss()
        self.end_find()
        self.hidden_bars=[obj for cls in (QToolBar,QDockWidget,QStatusBar)
                          for obj in self.findChildren(cls) if obj.parent()==self and obj.isVisible()]
        for obj in self.hidden_bars:obj.hide()
        self.showFullScreen()
        tab.view.setFocus()
        app.installEventFilter(self)
        note=self.screen_note=QLabel(tab)
        note.setObjectName("screenHint")
        note.setTextFormat(Qt.PlainText)
        note.setAttribute(Qt.WA_TransparentForMouseEvents)
        note.setText(message)
        note.adjustSize()
        note.move(max(0,(tab.width()-note.width())//2),24)
        note.show()
        note.raise_()
        if os.getenv("CHRUST_REDUCED_MOTION"):
            timer=QTimer(note)
            timer.setSingleShot(True)
            timer.timeout.connect(note.hide)
            timer.start(2900)
        else:
            effect=QGraphicsOpacityEffect(note)
            note.setGraphicsEffect(effect)
            motion=QPropertyAnimation(effect,b"opacity",note)
            motion.setDuration(2900)
            motion.setStartValue(0.)
            motion.setKeyValueAt(.06,1.)
            motion.setKeyValueAt(.88,1.)
            motion.setEndValue(0.)
            motion.finished.connect(note.hide)
            motion.start()

    def restore_screen(self,tab):
        if self.screen_tab is not tab:return
        self.screen_tab=None
        app.removeEventFilter(self)
        if isValid(self.screen_note):
            self.screen_note.hide()
            self.screen_note.deleteLater()
        for obj in self.hidden_bars:
            if isValid(obj):obj.show()
        self.hidden_bars=[]
        if self.screen_maximized:self.showMaximized()
        else:self.showNormal()

    def exit_screen(self):
        tab=self.screen_tab
        if tab is None:return
        self.restore_screen(tab)
        if isValid(tab) and tab.view and isValid(tab.view):
            tab.page().triggerAction(QWebEnginePage.WebAction.ExitFullScreen)

    def eventFilter(self,obj,event):
        if getattr(self,"screen_tab",None) is not None and event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and self.isActiveWindow():
            if event.key() in (Qt.Key_Escape,Qt.Key_F11):
                event.accept()
                if event.type()==QEvent.KeyPress:self.exit_screen()
                return True
            if event.type()==QEvent.KeyPress and event.modifiers() & Qt.ControlModifier and event.key() in (Qt.Key_L,Qt.Key_F,Qt.Key_K):
                self.exit_screen()
        return False
    def conserve(self):
        if self.network.delay:reclaim(self,False)

    def refresh(self,*args):
        refresh_navigation(self)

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

    def open_callback(self,url):
        return lambda checked=False:self.open_url(url)

    def manage_passwords(self):
        load_passwords(globals())
        password_manager(self)

    def fill_password(self):
        load_passwords(globals())
        password_manager(self,True)

    def edit_preferences(self):
        self.network.edit()

    def populate(self):
        populate_library(self,bool(LANG))

    def open_vpn(self):
        self.network.edit(True)
    def find_tab(self):
        owners=[self]+[w for w in windows if w!=self]
        d=Finder(self)
        d.catalog=Palette(owners,bool(LANG))
        d.catalog.build(d)
        d.filter_rows("")
        caption(d,self.network.dark)
        reveal(d.results)
        if d.exec() and d.results.currentRow()>=0:
            d.catalog.run(d.results.currentRow(),owners)
        d.deleteLater()

    def clear(self):
        clear_data(self,self,"history",bool(LANG))

    def closeEvent(self, event):
        self.exit_screen()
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
        page=Tab(self,pending)
        bind_page(page)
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
    folder = PROFILE_FOLDER
    return QSettings(str(folder/"network.ini"), QSettings.IniFormat).value("lang", default, type=int)


QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
BASE_DIR=Path(os.getenv("XDG_DATA_HOME") or os.getenv("LOCALAPPDATA") or Path.home()/".local/share")
PROFILE_FOLDER=Path(profile_folder(BASE_DIR,bool(os.getenv("CHRUST_PRIVATE"))))
app = QApplication(["chrust"])
app.setApplicationVersion(VERSION)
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
