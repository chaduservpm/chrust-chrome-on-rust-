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
            if self.path == "http://chrust.test/check":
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
            saved = Profile(Path(os.environ["XDG_DATA_HOME"])/"chrust/profile.json")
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
