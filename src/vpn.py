import base64, hashlib, json, os, queue, socket, subprocess, threading, time, uuid
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.request

PAGE = """<!doctype html><meta charset=utf-8><title>chrust VPN</title>
<style>body{background:#151824;color:white;text-align:center;margin:20vh auto;font:18px system-ui}</style>
<h1>chrust VPN</h1><p>Передача в chrust…</p>
<script>
const body=location.hash.slice(1);history.replaceState(null,'','/');
fetch('/',{method:'POST',headers:{'X-Chrust':'1'},body}).then(r=>{
document.querySelector('p').textContent=r.ok?'Вернись в chrust • Return to chrust':'Повтори вход • Try again'})
</script>"""

class Local(ThreadingHTTPServer):
    def get_request(self):
        sock, addr=super().get_request()
        sock.settimeout(3)
        return sock,addr

class Return(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path!='/' or self.headers.get('Host')!=self.server.host:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(PAGE.encode())
    def do_POST(self):
        if (self.path!='/' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or self.headers.get('X-Chrust')!='1'):
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<6000: raise ValueError()
            self.server.receive(self.rfile.read(n))
        except Exception:
            return self.send_error(400)
        self.send_response(204)
        self.end_headers()

class Pair:
    def __init__(self):
        from nacl.public import PrivateKey,SealedBox
        key=PrivateKey.generate()
        box=SealedBox(key)
        self.result=queue.Queue(1)
        self.end=time.monotonic()+300
        self.server=Local(('127.0.0.1',0),Return)
        port=self.server.server_port
        self.server.host=f'127.0.0.1:{port}'
        self.arg=base64.urlsafe_b64encode(port.to_bytes(2,'big')+bytes(key.public_key)).decode().rstrip('=')
        self.code=hashlib.sha256(self.arg.encode()).hexdigest()[:6].upper()
        def receive(encoded):
            url,expires=json.loads(box.decrypt(base64.urlsafe_b64decode(encoded)))
            if time.monotonic()>self.end or expires<=time.time() or not url.startswith('https://'):
                raise ValueError()
            self.result.put_nowait((url,expires))
        self.server.receive=receive
        threading.Thread(target=self.server.serve_forever,args=(.05,),daemon=True).start()
    def close(self):
        self.server.shutdown()
        self.server.server_close()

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
        req=urllib.request.Request(url,headers={'Accept':'text/plain','User-Agent':'chrust/0.9','Hwid':hashlib.sha256((socket.gethostname()+os.getenv('USERNAME','')+'chrust').encode()).hexdigest()})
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
def forward(activation):
    m=re.fullmatch(r'chrust://activate/([0-9]{4,5})\.([A-Za-z0-9_=-]{50,6000})',activation)
    if not m or not 1024<=int(m[1])<=65535:return False
    origin='http://127.0.0.1:'+m[1]
    req=urllib.request.Request(origin+'/',m[2].encode(),{'Origin':origin,'X-Chrust':'1'})
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=3) as resp:return resp.status==204
    except Exception:return False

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
    info=QLabel(tr('Закрытый тест • 2 ГБ на страну до конца месяца UTC. Вход действует до закрытия браузера.','Private pilot • 2 GB per country until month end UTC. Sign in again after closing the browser.'))
    info.setWordWrap(True)
    layout.addWidget(info)
    login=QPushButton(tr('Войти через Telegram','Sign in with Telegram'))
    login.setObjectName('primary')
    layout.addWidget(login)
    paste=QLineEdit()
    paste.setPlaceholderText(tr('Или вставь ссылку от бота и нажми Enter','Or paste the bot link and press Enter'))
    choices=QComboBox()
    toggle=QPushButton(tr('Подключить VPN','Connect VPN'))
    for widget in (paste,choices,toggle):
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
            pair=Pair()
        except Exception as exc:
            info.setText(type(exc).__name__+' • '+tr('Не удалось начать вход. Проверь установку.','Cannot start login. Check installation.'))
            return
        paste.clear()
        paste.show()
        info.setText(tr('Сверь код в Telegram и подтверди вход за 5 минут • ','Check the code in Telegram and confirm within 5 minutes • ')+pair.code)
        QDesktopServices.openUrl(QUrl('https://t.me/chrustvpnbot?start='+pair.arg))
    def manual():
        if not pair: return
        try:
            pair.server.receive(paste.text().strip().split('#')[-1].split('.')[-1].encode())
        except Exception:
            info.setText(tr('Ссылка не подходит. Проверь код • ','Invalid link. Check code • ')+pair.code)
        paste.clear()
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
            elif not pair.result.empty():
                url,expires=pair.result.get()
                cleanup()
                paste.hide()
                net.sections.setCurrentWidget(tab)
                if net.parent() and net.parent().isMinimized():net.parent().showNormal()
                net.show()
                net.raise_()
                net.activateWindow()
                info.setText(tr('Загружаю подписку…','Loading subscription…'))
                loading=queue.Queue()
                threading.Thread(target=fetch,args=(url,loading),daemon=True).start()
        if loading and not loading.empty():
            rows=loading.get()
            loading=None
            if rows:
                choices.addItems([x[0] for x in rows])
                choices.show()
                toggle.show()
                info.setText(tr('Подписка подключена • 2 ГБ на страну. Выбери подключение.','Subscription active • 2 GB per country. Choose a connection.'))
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
    paste.returnPressed.connect(manual)
    timer=QTimer(tab)
    timer.timeout.connect(tick)
    timer.start(250)
