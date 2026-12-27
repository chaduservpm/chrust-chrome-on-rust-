import base64, hashlib, json, os, queue, socket, subprocess, threading, time, uuid
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, unquote
import urllib.request
def protect(data,decode=False):
    import ctypes as c
    class Blob(c.Structure):
        _fields_=[("size",c.c_uint32),("ptr",c.c_void_p)]
    buf=c.create_string_buffer(data)
    source=Blob(len(data),c.addressof(buf))
    output=Blob()
    fn=c.windll.crypt32.CryptUnprotectData if decode else c.windll.crypt32.CryptProtectData
    if not fn(c.byref(source),None,None,None,None,1,c.byref(output)):
        raise c.WinError()
    try:return c.string_at(output.ptr,output.size)
    finally:c.windll.kernel32.LocalFree(c.c_void_p(output.ptr))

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
        self.arg="K1"+base64.urlsafe_b64encode(bytes(self.key.public_key)+self.nonce).decode().rstrip("=")
        self.end=time.monotonic()+300
    def accept(self,token):
        from nacl.public import SealedBox
        if not self.key or time.monotonic()>self.end or not token.startswith("CH1-"):raise ValueError()
        clear=SealedBox(self.key).decrypt(base64.urlsafe_b64decode(token[4:]+"==="))
        nonce,url,expires,deadline=json.loads(clear)
        if nonce!=self.nonce.hex() or min(deadline,expires)<=time.time() or not url.startswith("https://"):raise ValueError()
        self.close()
        return url,expires
    def close(self):
        self.key=None

def parse_subscription(data):
    if b'vless://' not in data:
        data=base64.urlsafe_b64decode(data.strip()+b'===')
    rows=[]
    for line in data.decode('utf-8-sig').splitlines():
      try:
        if not line.startswith('vless://'): continue
        u=urlsplit(line.strip())
        q=dict(parse_qsl(u.query))
        net=q.get('type','tcp')
        if net not in ('tcp','grpc','xhttp') or q.get('security')!='reality': continue
        reality=dict(serverName=q['sni'],fingerprint=q.get('fp','chrome'),publicKey=q['pbk'],shortId=q.get('sid',''))
        stream=dict(network=net,security='reality',realitySettings=reality)
        if net=='grpc':
            stream['grpcSettings']=dict(serviceName=q.get('serviceName',''),multiMode=q.get('mode')=='multi')
        if net=='xhttp':
            stream['xhttpSettings']=dict(path=q.get('path','/'),host=q.get('host',''),mode=q.get('mode','auto'))
        user=dict(id=str(uuid.UUID(u.username)),encryption='none',flow=q.get('flow',''))
        rows.append((unquote(u.fragment) or net,dict(protocol='vless',settings=dict(address=u.hostname,port=u.port,**user),streamSettings=stream)))
      except (KeyError,ValueError,TypeError,AttributeError):continue
    if not rows: raise ValueError()
    return rows

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def fetch(url,results):
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        req=urllib.request.Request(url,headers={'Accept':'text/plain','User-Agent':'chrust/0.10','Hwid':hashlib.sha256((socket.gethostname()+os.getenv('USERNAME','')+'chrust').encode()).hexdigest()})
        with opener.open(req,timeout=15) as response:
            rows=parse_subscription(response.read(524288))
        results.put(rows)
    except Exception:
        results.put([])

def launch(out):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    config=dict(log=dict(loglevel='none'),inbounds=[dict(listen='127.0.0.1',port=port,protocol='socks',settings=dict(udp=False))],outbounds=[out])
    p=subprocess.Popen([str(Path.cwd()/('xray.exe' if os.name=='nt' else 'xray')),'run','-c','stdin:'],
        stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        p.stdin.write(json.dumps(config).encode())
        p.stdin.close()
        for i in range(40):
            if p.poll() is not None: break
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.05):
                    return p,port
            except OSError: time.sleep(.025)
        raise ValueError()
    except Exception:
        p.kill()
        raise

import re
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
    layout.setSpacing(14)
    title=QLabel('chrust VPN')
    title.setStyleSheet('font-size:23px;font-weight:600')
    layout.addWidget(title)
    info=QLabel(tr("Общий лимит 10 ГБ в месяц на пять стран. Расход — /traffic в Telegram.","10 GB per month across all five countries. Check /traffic in Telegram."))
    info.setWordWrap(True)
    layout.addWidget(info)
    login=QPushButton(tr('Получить ключ в Telegram','Get key via Telegram'))
    login.setObjectName('primary')
    layout.addWidget(login)
    paste=QLineEdit()
    paste.setPlaceholderText(tr("Вставь ключ CH1-…","Paste your CH1-… key"))
    paste.setEchoMode(QLineEdit.Password)
    activate=QPushButton(tr("Активировать ключ","Activate key"))
    activate.setObjectName("primary")
    choices=QComboBox()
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
            proc.kill()
            proc.wait()
            proc=None
    QApplication.instance().aboutToQuit.connect(cleanup)
    def begin():
        nonlocal pair,loading,rows,expires
        cleanup()
        rows=[]
        expires=0
        loading=None
        choices.clear()
        choices.hide()
        toggle.hide()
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
        info.setText(tr('Нажми «Запустить» в Telegram. Вставь одноразовый ключ в течение 5 минут, не закрывая chrust.','Press Start in Telegram and paste your one-time key here within 5 minutes.'))
        activate.show()
        paste.setFocus()
        QDesktopServices.openUrl(QUrl('https://t.me/chrustvpnbot?start='+pair.arg))
    def load(url,expiry):
        nonlocal expires,loading
        expires=expiry
        info.setText(tr('Загружаю серверы…','Loading servers…'))
        loading=queue.Queue()
        threading.Thread(target=fetch,args=(url,loading),daemon=True).start()
    def manual():
        nonlocal pair
        if not pair:return
        try:
            url,expiry=pair.accept(paste.text().strip())
        except Exception:
            info.setText(tr('Ключ недействителен, уже использован или выдан другому запросу.','Invalid key, already used or issued for a different request.'))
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
                proc,port=launch(rows[choices.currentIndex()][1])
            except Exception:
                info.setText(tr('Не удалось запустить Xray. Попробуй другое подключение.','Xray failed to start. Try another location.'))
                return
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
                choices.addItems([x[0] for x in rows])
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
    login.clicked.connect(begin)
    toggle.clicked.connect(switch)
    activate.clicked.connect(manual)
    paste.returnPressed.connect(manual)
    try:
        cached=vault(net.store,"subscription10")
        if cached:
            link,expiry=json.loads(cached)
            if expiry>time.time():load(link,expiry)
    except Exception:pass
    timer=QTimer(tab)
    timer.timeout.connect(tick)
    timer.start(250)
