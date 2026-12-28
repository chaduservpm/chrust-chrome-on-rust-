use pyo3::prelude::*;
type Obj<'a> = Bound<'a, PyAny>;
/// Snapshot from the polling loop. Qt objects stay on the GUI thread.
struct State {
    ready: bool,
    loading: bool,
    checking: bool,
    pinging: bool,
    pair: bool,
    process: bool,
    subscribed: bool,
    expires: bool,
    online: bool,
}
impl State {
    fn busy(&self) -> bool {
        self.loading || self.checking
    }
    fn interval(&self) -> i32 {
        if self.busy() || self.pinging {
            180
        } else if self.pair || self.expires || self.process {
            1000
        } else {
            0
        }
    }
    fn tone(&self) -> &'static str {
        if self.online {
            "#19cdad"
        } else if self.busy() {
            "#ffa644"
        } else if self.ready {
            "#777aff"
        } else {
            "#677194"
        }
    }
    fn label(&self, en: bool) -> &'static str {
        match (self.checking, self.process, en) {
            (true, _, true) => "Cancel",
            (true, _, false) => "Отмена",
            (false, true, true) => "Disconnect VPN",
            (false, true, false) => "Отключить VPN",
            (false, false, true) => "Connect VPN",
            (false, false, false) => "Подключить VPN",
        }
    }
    fn render(&self, ui: &Obj, timer: &Obj, file: bool, en: bool) -> PyResult<()> {
        let idle = !self.process && !self.loading;
        let can_start = !self.loading && !self.pair;
        for (key, visible, enabled) in [
            ("key", idle, true),
            ("file", idle, true),
            ("paste", self.pair && !file, true),
            ("activate", self.pair, true),
            ("choices", self.ready, idle),
            ("refresh", self.subscribed, !self.busy() && !self.pair),
            (
                "ping",
                self.ready,
                !self.busy() && !self.pinging && !self.pair,
            ),
            ("toggle", self.ready, can_start),
        ] {
            let widget = ui.get_item(key)?;
            widget.call_method1("setVisible", (visible,))?;
            widget.call_method1("setEnabled", (enabled,))?;
        }
        let activate = match (file, en) {
            (true, true) => "Open .chrustvpn file",
            (true, false) => "Открыть файл .chrustvpn",
            (false, true) => "Activate key",
            (false, false) => "Активировать ключ",
        };
        ui.get_item("activate")?
            .call_method1("setText", (activate,))?;
        let text = self.label(en);
        ui.get_item("toggle")?.call_method1("setText", (text,))?;
        let orb = ui.get_item("orb")?;
        orb.call_method1("setEnabled", (self.ready && can_start,))?;
        orb.call_method1("setAccessibleName", (text,))?;
        let tone = self.tone();
        if !orb.call_method1("property", ("tone",))?.eq(tone)? {
            orb.call_method1("setProperty", ("tone", tone))?;
            let style = format!(
                "QPushButton{{font-size:46px;color:white;border:2px solid {tone};border-radius:56px;background:qradialgradient(cx:.5,cy:.5,radius:.58,fx:.5,fy:.5,stop:0 #202541,stop:.68 #292e53,stop:1 {tone});}} QPushButton:hover{{border:3px solid white;}}"
            );
            orb.call_method1("setStyleSheet", (style,))?;
        }
        let interval = self.interval();
        if interval == 0 {
            timer.call_method0("stop")?;
        } else if !timer.call_method0("isActive")?.is_truthy()?
            || timer.call_method0("interval")?.extract::<i32>()? != interval
        {
            timer.call_method1("start", (interval,))?;
        }
        Ok(())
    }
}

#[pyfunction]
pub fn render_connection(
    ui: &Obj,
    timer: &Obj,
    flags: (bool, bool, bool, bool, bool, bool, bool, bool, bool),
    file: bool,
    en: bool,
) -> PyResult<()> {
    let (ready, loading, checking, pinging, pair, process, subscribed, expires, online) = flags;
    State {
        ready,
        loading,
        checking,
        pinging,
        pair,
        process,
        subscribed,
        expires,
        online,
    }
    .render(ui, timer, file, en)
}
