import base64, hashlib, json, os, queue, socket, subprocess, threading, time
from pathlib import Path
import urllib.request
def vault(store,key,value=None):
    if not store or os.name!="nt":return None
    if value is not None:
        store.setValue(key,base64.b64encode(protect(value)).decode())
        store.sync()
        if store.status().value:raise OSError()
    item=store.value(key,"")
    return protect(base64.b64decode(item),True) if item else None

class Pair:
    def __init__(self,store=None):
        from nacl.public import PrivateKey
        if store is not None and os.name=="nt":
            seed=vault(store,"device10") or vault(store,"device10",os.urandom(32))
        else:seed=os.urandom(32)
        self.key=PrivateKey(seed)
        self.nonce=os.urandom(12)
        self.arg="K3"+base64.urlsafe_b64encode(bytes(self.key.public_key)+self.nonce).decode().rstrip("=")
        self.end=time.monotonic()+300
    def accept(self,token,code):
        from nacl.public import SealedBox
        if not self.key or time.monotonic()>self.end or not token.startswith("CH3-"):raise ValueError()
        clear=SealedBox(self.key).decrypt(base64.urlsafe_b64decode(token[4:]+"==="))
        url,expires=verify_confirmation(clear,self.nonce.hex(),code)
        self.close()
        return url,expires
    def close(self):
        self.key=None

def parse_subscription(data):
    if b'vless://' not in data:
        data=base64.urlsafe_b64decode(data.strip()+b'===')
    return Servers(data.decode('utf-8-sig'))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def fetch(url,results):
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        req=urllib.request.Request(url,headers={'Accept':'text/plain','User-Agent':'chrust/0.13','Hwid':hashlib.sha256((socket.gethostname()+os.getenv('USERNAME','')+'chrust').encode()).hexdigest()})
        with opener.open(req,timeout=15) as response:
            rows=parse_subscription(response.read(524288))
        results.put(rows)
    except Exception:
        results.put([])

def probe(port,result):
    import ssl
    def read(sock,n):
        data=b''
        while len(data)<n:
            part=sock.recv(n-len(data))
            if not part:raise OSError()
            data+=part
        return data
    for host in (b'www.google.com',b'www.cloudflare.com'):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=7) as s:
                s.sendall(bytes([5,1,0]))
                if read(s,2)!=bytes([5,0]):continue
                s.sendall(bytes([5,1,0,3,len(host)])+host+bytes([1,187]))
                header=read(s,4)
                if header[:2]!=bytes([5,0]):continue
                length={1:4,4:16}.get(header[3])
                if header[3]==3:length=read(s,1)[0]
                if not length:continue
                read(s,length+2)
                with ssl.create_default_context().wrap_socket(s,server_hostname=host.decode()) as tls:
                    tls.sendall(b'HEAD / HTTP/1.1\r\nHost: '+host+b'\r\nConnection: close\r\n\r\n')
                    if read(tls,5)==b'HTTP/':
                        result.put(True)
                        return
        except Exception:continue
    result.put(False)

def vpn_tab(net,lang):
    from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QComboBox,QLineEdit,QApplication
    from PySide6.QtCore import QTimer,QUrl
    from PySide6.QtGui import QDesktopServices
    def tr(ru,en): return en if lang else ru
    tab=QWidget()
    net.sections.addTab(tab,'VPN')
    layout=QVBoxLayout(tab)
    layout.setSpacing(12)
    layout.setContentsMargins(40,12,40,12)
    title=QLabel('chrust VPN')
    title.setStyleSheet('font-size:23px;font-weight:600')
    title.setAlignment(Qt.AlignCenter)
    title.setObjectName("vpnState")
    layout.addWidget(title)
    orb=QPushButton("⏻")
    orb.setFixedSize(126,126)
    orb.setEnabled(False)
    orb.setAccessibleName(tr("Подключить VPN","Connect VPN"))
    def power(color):
        orb.setStyleSheet("QPushButton{font-size:52px;color:white;border:2px solid "+color+";border-radius:63px;background:qradialgradient(cx:.5,cy:.5,radius:.58,fx:.5,fy:.5,stop:0 #202541,stop:.68 #292e53,stop:1 "+color+");}")
    power("#677194")
    layout.addWidget(orb,0,Qt.AlignCenter)
    info=QLabel(tr("Общий лимит 10 ГБ в месяц на пять стран. Расход — /traffic в Telegram.","10 GB per month across all five countries. Check /traffic in Telegram."))
    info.setWordWrap(True)
    info.setObjectName("vpnHelp")
    info.setAlignment(Qt.AlignCenter)
    layout.addWidget(info)
    login=QPushButton(tr('Подтвердить в Telegram','Confirm via Telegram'))
    login.setObjectName('primary')
    layout.addWidget(login)
    paste=QLineEdit()
    paste.setPlaceholderText(tr("Личный код из Telegram · CH-XXXX-XXXX-XXXX","Personal Telegram code · CH-XXXX-XXXX-XXXX"))
    paste.setMaxLength(32)
    activate=QPushButton(tr("Открыть файл .chrustvpn","Open .chrustvpn file"))
    activate.setObjectName("primary")
    choices=QComboBox()
    choices.setObjectName('location')
    toggle=QPushButton(tr('Подключить VPN','Connect VPN'))
    for widget in (paste,activate,choices,toggle):
        layout.addWidget(widget)
        widget.hide()
    layout.addStretch()
    pair=proc=loading=checking=None
    port=0
    expires=0
    rows=[]
    net.vpn_running=False
    def cleanup():
        nonlocal pair,proc
        if pair:
            pair.close()
            pair=None
        if proc:
            proc.stop()
            proc=None
    QApplication.instance().aboutToQuit.connect(cleanup)
    def begin():
        nonlocal pair,loading,rows,expires
        timer.start(1000)
        cleanup()
        rows=[]
        expires=0
        loading=None
        choices.clear()
        choices.hide()
        toggle.hide()
        sync_power()
        paste.hide()
        try:
            if not net.store:
                info.setText(tr("Открой обычное окно chrust.","Open a regular chrust window."))
                return
            pair=Pair(net.store)
        except Exception as exc:
            info.setText(type(exc).__name__+' • '+tr('Не удалось начать вход. Проверь установку.','Cannot start login. Check installation.'))
            return
        paste.clear()
        paste.show()
        info.setText(tr("Нажми «Запустить» в @chrustvpnbot. Введи личный код, сохрани файл из ответа и открой его здесь в течение 5 минут. Не открывай файлы из других чатов.","Press Start in @chrustvpnbot. Enter your code, save the file and open it here within 5 minutes. Never import files from other chats."))
        activate.show()
        paste.setFocus()
        QDesktopServices.openUrl(QUrl('https://t.me/chrustvpnbot?start='+pair.arg))
    def load(url,expiry):
        nonlocal expires,loading
        timer.start(200)
        expires=expiry
        info.setText(tr('Загружаю серверы…','Loading servers…'))
        loading=queue.Queue()
        threading.Thread(target=fetch,args=(url,loading),daemon=True).start()
    def manual():
        nonlocal pair
        if not pair:return
        try:
            path=QFileDialog.getOpenFileName(tab,"chrust VPN","","chrust VPN (*.chrustvpn)")[0]
            if not path or not pair:return
            url,expiry=pair.accept(activation_file(path,paste.text()),paste.text())
        except Exception:
            info.setText(tr('Проверь код и файл. Подтверждение действует только для текущего запроса.','Check the plan and use the file for this request.'))
            return
        pair=None
        paste.clear()
        paste.hide()
        activate.hide()
        try:vault(net.store,"subscription10",json.dumps([url,expiry]).encode())
        except Exception:pass
        load(url,expiry)
    def switch():
        nonlocal proc,checking,port
        if proc:
            checking=None
            cleanup()
            if net.vpn_running:net.route(False,"")
            net.vpn_running=False
            login.show()
            choices.setEnabled(True)
            toggle.setText(tr('Подключить VPN','Connect VPN'))
            info.setText(tr('VPN выключен','VPN off'))
        elif rows and expires>time.time():
            try:
                proc,port=rows.start(choices.currentIndex())
            except Exception:
                info.setText(tr('Не удалось запустить Xray. Попробуй другое подключение.','Xray failed to start. Try another location.'))
                return
            timer.start(200)
            checking=queue.Queue()
            threading.Thread(target=probe,args=(port,checking),daemon=True).start()
            login.hide()
            choices.setEnabled(False)
            toggle.setText(tr('Отмена','Cancel'))
            info.setText(tr('Проверяю HTTPS через выбранный сервер…','Testing HTTPS through the selected server…'))
    def tick():
        nonlocal pair,loading,rows,expires,checking
        if checking and not checking.empty():
            ok=checking.get()
            checking=None
            if ok and proc and proc.poll() is None:
                net.previous_route=(False,"")
                net.route(True,f'socks5://127.0.0.1:{port}')
                net.vpn_running=True
                toggle.setText(tr('Отключить VPN','Disconnect VPN'))
                info.setText(tr('VPN подключён • ','VPN connected • ')+choices.currentText())
            else:
                switch()
                info.setText(tr('Сервер не прошёл проверку HTTPS. Выбери другой.','HTTPS check failed. Choose another server.'))
        if pair:
            if time.monotonic()>pair.end:
                cleanup()
                paste.hide()
                info.setText(tr('Время истекло. Повтори вход.','Login timed out. Try again.'))
                activate.hide()
                paste.clear()
        if loading and not loading.empty():
            rows=loading.get()
            loading=None
            if rows:
                choices.addItems([name+'   ·   '+proto for name,proto in rows.labels()])
                choices.show()
                toggle.show()
                info.setText(tr('Подписка подключена • 10 ГБ на все страны. Выбери подключение.','Subscription active • 10 GB shared. Choose a connection.'))
            else:
                info.setText(tr('Не удалось загрузить VLESS Reality. Повтори вход.','Failed to load VLESS Reality. Sign in again.'))
        if proc and not checking and proc.poll() is not None:
            info.setText(tr('Xray остановлен. Нажми «Отключить» для возврата к прежней сети.','Xray stopped. Disconnect to restore previous settings.'))
        if expires and time.time()>=expires:
            if proc: switch()
            choices.hide()
            toggle.hide()
            rows=[]
            expires=0
            info.setText(tr('Подписка истекла. Повтори вход.','Subscription expired. Sign in again.'))
        sync_power()
        if not (pair or loading or checking or expires or proc):timer.stop()
        elif not checking and not loading and timer.interval()!=1000:timer.setInterval(1000)
    def sync_power():
        orb.setEnabled(not toggle.isHidden())
        orb.setAccessibleName(toggle.text())
        color="#19cdad" if net.vpn_running else "#ffa644" if checking else "#777aff" if rows else "#677194"
        if orb.property("tone")!=color:
            orb.setProperty("tone",color)
            power(color)
    orb.clicked.connect(toggle.click)
    login.clicked.connect(begin)
    toggle.clicked.connect(switch)
    activate.clicked.connect(manual)
    paste.returnPressed.connect(manual)
    timer=QTimer(tab)
    timer.timeout.connect(tick)
    try:
        cached=vault(net.store,"subscription10")
        if cached:
            link,expiry=json.loads(cached)
            if expiry>time.time():load(link,expiry)
    except Exception:pass

