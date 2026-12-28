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
        req=urllib.request.Request(url,headers={'Accept':'text/plain','User-Agent':'chrust/'+VERSION,'Hwid':hashlib.sha256((socket.gethostname()+os.getenv('USERNAME','')+'chrust').encode()).hexdigest()})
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
    from PySide6.QtWidgets import QApplication,QFileDialog
    from PySide6.QtCore import QTimer,QUrl
    from PySide6.QtGui import QDesktopServices
    def tr(ru,en):return en if lang else ru
    ui=vpn_panel(net,bool(lang))
    tab,orb,info,choices,paste,toggle,activate,latency=(ui[k] for k in ("tab","orb","info","choices","paste","toggle","activate","latency"))
    pair=proc=loading=checking=pinging=rows=None
    subscription=""
    expires=0
    mode=""
    port=0
    net.vpn_running=False
    timer=QTimer(tab)
    latency.hide()
    def render():
        ready=bool(rows)
        busy=bool(loading or checking)
        for k in ("key","file"):
            ui[k].setVisible(not proc and not loading)
        paste.setVisible(bool(pair and mode=="K4"))
        activate.setVisible(bool(pair))
        activate.setText(tr("Открыть файл .chrustvpn","Open .chrustvpn file") if mode=="F4" else tr("Активировать ключ","Activate key"))
        choices.setVisible(ready)
        choices.setEnabled(not proc and not loading)
        ui["refresh"].setVisible(bool(subscription))
        ui["refresh"].setEnabled(not busy and not pair)
        ui["ping"].setVisible(ready)
        ui["ping"].setEnabled(not busy and not pinging and not pair)
        toggle.setVisible(ready)
        toggle.setEnabled(not loading and not pair)
        toggle.setText(tr("Отмена","Cancel") if checking else tr("Отключить VPN","Disconnect VPN") if proc else tr("Подключить VPN","Connect VPN"))
        orb.setEnabled(ready and toggle.isEnabled())
        orb.setAccessibleName(toggle.text())
        color="#19cdad" if net.vpn_running else "#ffa644" if busy else "#777aff" if ready else "#677194"
        if orb.property("tone")!=color:
            orb.setProperty("tone",color)
            orb.setStyleSheet("QPushButton{font-size:46px;color:white;border:2px solid "+color+";border-radius:56px;background:qradialgradient(cx:.5,cy:.5,radius:.58,fx:.5,fy:.5,stop:0 #202541,stop:.68 #292e53,stop:1 "+color+");} QPushButton:hover{border:3px solid white;}")
        interval=180 if busy or pinging else 1000 if pair or expires or proc else 0
        if not interval:timer.stop()
        elif not timer.isActive() or timer.interval()!=interval:timer.start(interval)
    def cancel_pair():
        nonlocal pair
        if pair:pair.close()
        pair=None
        paste.clear()
    def disconnect():
        nonlocal proc,checking
        checking=None
        if net.vpn_running:net.route(False,"")
        net.vpn_running=False
        if proc:
            try:proc.stop()
            except OSError:pass
            proc=None
    def cleanup():
        cancel_pair()
        if proc:
            try:proc.stop()
            except OSError:pass
    QApplication.instance().aboutToQuit.connect(cleanup)
    def begin(kind):
        nonlocal pair,mode
        if proc or loading:return
        cancel_pair()
        if not net.store:
            info.setText(tr("Открой обычное окно chrust.","Open a regular window."))
            return
        try:pair=Pair(net.store)
        except Exception:
            info.setText(tr("Ошибка доступа к профилю","Could not access profile"))
            render()
            return
        mode=kind
        info.setText(tr("Вставь ключ CH3- из @chrustvpnbot в течение 5 минут.","Paste the CH3- key from @chrustvpnbot within 5 minutes.") if mode=="K4" else tr("Сохрани файл из @chrustvpnbot и открой здесь за 5 минут.","Save the file from @chrustvpnbot and open it here within 5 minutes."))
        render()
        if mode=="K4":paste.setFocus()
        if not QDesktopServices.openUrl(QUrl("https://t.me/chrustvpnbot?start="+kind+pair.arg[2:])):
            cancel_pair()
            info.setText(tr("Не удалось открыть Telegram","Could not open Telegram"))
            render()
    def load():
        nonlocal loading,pinging
        if not subscription or loading or checking:return
        pinging=None
        latency.hide()
        loading=queue.Queue()
        info.setText(tr("Обновляю список серверов…","Refreshing servers…"))
        threading.Thread(target=fetch,args=(subscription,loading),daemon=True).start()
        render()
    def manual():
        nonlocal subscription,expires,rows
        if not pair:return
        try:
            if mode=="F4":
                path=QFileDialog.getOpenFileName(tab,"chrust VPN","","chrust VPN (*.chrustvpn)")[0]
                if not path or not pair:return
                token=activation_file(path,"")
            else:token=paste.text().strip()
            subscription,expires=pair.accept(token,"")
        except Exception:
            info.setText(tr("Нужен ответ бота для текущего запроса. Срок действия — 5 минут.","Use the reply for this request within 5 minutes."))
            return
        cancel_pair()
        rows=None
        choices.clear()
        try:vault(net.store,"subscription10",json.dumps([subscription,expires]).encode())
        except Exception:pass
        load()
    def switch():
        nonlocal proc,checking,port
        if proc:
            disconnect()
            info.setText(tr("VPN выключен","VPN off"))
        elif rows and expires>time.time():
            try:proc,port=rows.start(choices.currentIndex())
            except Exception:
                info.setText(tr("Ошибка Xray. Выбери другую локацию.","Xray failed. Choose another location."))
                return
            checking=queue.Queue()
            threading.Thread(target=probe,args=(port,checking),daemon=True).start()
            info.setText(tr("Подключение…","Connecting…"))
        render()
    def measure():
        nonlocal pinging
        if pinging or not rows:return
        def worker(servers,index,out):
            try:value=servers.ping(index)
            except Exception:value=None
            out.put((index,value))
        pinging=queue.Queue()
        latency.setText("TCP …")
        latency.show()
        threading.Thread(target=worker,args=(rows,choices.currentIndex(),pinging),daemon=True).start()
        render()
    def tick():
        nonlocal loading,checking,rows,expires,subscription,pinging
        if expires and time.time()>=expires:
            disconnect()
            loading=rows=pinging=None
            subscription=""
            expires=0
            latency.hide()
            choices.clear()
            info.setText(tr("Подписка истекла. Повтори вход.","Subscription expired. Sign in again."))
        if pair and time.monotonic()>pair.end:
            cancel_pair()
            info.setText(tr("Время истекло. Повтори вход.","Login timed out. Try again."))
        if pinging and not pinging.empty():
            index,value=pinging.get()
            pinging=None
            if index==choices.currentIndex():
                latency.setText(("TCP "+str(value)+tr(" мс"," ms")) if value else tr("Нет ответа","Timeout"))
                latency.show()
        if loading and not loading.empty():
            result=loading.get()
            loading=None
            if result:
                previous=choices.currentText()
                labels=[name+"   ·   "+proto for name,proto in result.labels()]
                if proc and previous not in labels:
                    disconnect()
                rows=result
                choices.clear()
                choices.addItems(labels)
                if previous in labels:choices.setCurrentIndex(labels.index(previous))
                info.setText(tr("Подписка обновлена · 10 ГБ на пять стран","Subscription refreshed · 10 GB across five countries"))
            else:info.setText(tr("Ошибка обновления. Попробуй ещё раз.","Refresh failed. Try again."))
        if checking and not checking.empty():
            ok=checking.get()
            checking=None
            if ok and proc and proc.poll() is None:
                net.route(True,f"socks5://127.0.0.1:{port}")
                net.vpn_running=True
                info.setText(tr("VPN подключён","VPN connected"))
            else:
                disconnect()
                info.setText(tr("Ошибка HTTPS. Выбери другой сервер.","HTTPS failed. Choose another server."))
        if proc and not checking and proc.poll() is not None:
            info.setText(tr("Туннель прерван. Отключи VPN для возврата к обычной сети.","Tunnel interrupted. Disconnect VPN to restore direct access."))
        render()
    ui["key"].clicked.connect(lambda:begin("K4"))
    ui["file"].clicked.connect(lambda:begin("F4"))
    ui["refresh"].clicked.connect(load)
    ui["ping"].clicked.connect(measure)
    choices.currentIndexChanged.connect(lambda *_:latency.hide())
    orb.clicked.connect(toggle.click)
    toggle.clicked.connect(switch)
    activate.clicked.connect(manual)
    paste.returnPressed.connect(manual)
    timer.timeout.connect(tick)
    try:
        cached=vault(net.store,"subscription10")
        if cached:
            link,expiry=json.loads(cached)
            if expiry>time.time():
                subscription,expires=link,expiry
                load()
    except Exception:pass
    render()
