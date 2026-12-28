//! Background page policy. Timers use a monotonic clock, never wall time.
//! Qt owns the renderer; only the UI thread may change its lifecycle.
use pyo3::prelude::*;
use std::time::{Duration, Instant};

#[derive(Debug, Default)]
#[pyclass]
pub struct Residency {
    hidden: Option<Instant>,
    revision: u64,
    outstanding: Option<u64>,
    last_check: Option<Instant>,
    pinned: bool,
    discarded: bool,
}
impl Residency {
    fn invalidate(&mut self) {
        self.revision = self.revision.wrapping_add(1);
        self.outstanding = None;
        self.last_check = None;
    }
    fn visibility(&mut self, visible: bool, now: Instant) {
        match (self.hidden, visible) {
            (Some(_), true) => {
                self.invalidate();
                self.hidden = None;
            }
            (None, false) => {
                self.invalidate();
                self.hidden = Some(now);
            }
            _ => {}
        }
    }
    fn due(&mut self, now: Instant, delay: Duration, blocked: bool) -> Option<u64> {
        if self.pinned || blocked || delay.is_zero() {
            if self.outstanding.is_some() {
                self.invalidate();
            }
            return None;
        }
        let hidden = self.hidden?;
        if now.duration_since(hidden) < delay {
            return None;
        }
        if self
            .last_check
            .is_some_and(|t| now.duration_since(t) < Duration::from_secs(30))
        {
            return None;
        }
        self.revision = self.revision.wrapping_add(1);
        self.outstanding = Some(self.revision);
        self.last_check = Some(now);
        self.outstanding
    }
    fn finish(&mut self, token: u64, safe: bool) -> bool {
        if self.outstanding != Some(token) {
            return false;
        }
        self.outstanding = None;
        safe && !self.pinned && self.hidden.is_some()
    }
}
#[pymethods]
impl Residency {
    #[new]
    fn new() -> Self {
        Self::default()
    }
    fn set_discarded(&mut self, discarded: bool) {
        self.discarded = discarded;
        if discarded {
            self.invalidate();
        }
    }
    fn visible(&mut self, visible: bool) {
        self.visibility(visible, Instant::now())
    }
    fn navigated(&mut self) {
        self.invalidate();
        if self.hidden.is_some() {
            self.hidden = Some(Instant::now());
        }
    }
    #[getter]
    fn protected(&self) -> bool {
        self.pinned
    }
    fn keep(&mut self, value: bool) {
        self.pinned = value;
        self.navigated();
    }
    fn inspect(&mut self, delay: u64, blocked: bool) -> Option<u64> {
        self.due(Instant::now(), Duration::from_secs(delay), blocked)
    }
    fn approve(&mut self, token: u64, safe: bool) -> bool {
        self.finish(token, safe)
    }
}

// Injected in Qt's isolated application world. Do not copy form contents to the host.
#[pyfunction]
pub fn guard_script() -> &'static str {
    r#"(()=>{
    let changed=false;
    const mark=()=>{changed=true};
    document.addEventListener('input',mark,true);
    document.addEventListener('change',mark,true);
    globalThis.chrustCanSleep=()=>{
        if(changed||document.visibilityState!=='hidden'||document.pictureInPictureElement)return false;
        if(document.querySelector('iframe,object,embed,[contenteditable=true]'))return false;
        for(const m of document.querySelectorAll('audio,video'))
            if(!m.paused||m.srcObject)return false;
        for(const el of document.querySelectorAll('input,textarea,select')){
            if(el.type==='hidden')continue;
            if(el.type==='radio'||el.type==='checkbox'){
                if(el.checked!==el.defaultChecked)return false;
            }else if(el.tagName==='SELECT'){
                if([...el.options].some(o=>o.selected!==o.defaultSelected))return false;
            }else if(el.value!==el.defaultValue)return false;
        }
        return true;
    };
    })()"#
}
#[cfg(test)]
mod tests {
    use super::*;
    const MIN: Duration = Duration::from_secs(60);
    #[test]
    fn never_discard_foreground_or_protected() {
        let mut p = Residency::default();
        let start = Instant::now();
        assert_eq!(p.due(start, MIN, false), None);
        p.visibility(false, start);
        assert!(p.due(start + MIN, MIN, true).is_none());
        p.keep(true);
        assert!(p.due(start + MIN * 3, MIN, false).is_none());
    }
    #[test]
    fn returning_to_a_page_invalidates_script_callbacks() {
        let mut p = Residency::default();
        let t = Instant::now();
        p.visibility(false, t);
        assert!(
            p.due(t + MIN - Duration::from_secs(1), MIN, false)
                .is_none()
        );
        let ticket = p.due(t + MIN, MIN, false).unwrap();
        p.visibility(true, t + MIN);
        p.visibility(false, t + MIN);
        assert!(!p.finish(ticket, true));
        let next = p.due(t + MIN * 2, MIN, false).unwrap();
        assert!(!p.finish(ticket, true));
        assert!(p.finish(next, true));
        assert!(!p.finish(next, true));
    }
    #[test]
    fn no_automatic_sleep_when_disabled() {
        let mut p = Residency::default();
        let t = Instant::now();
        p.visibility(false, t);
        assert!(p.due(t + MIN * 60, Duration::ZERO, false).is_none());
        let id = p.due(t + MIN, MIN, false).unwrap();
        assert!(!p.finish(id, false));
        assert!(p.due(t + MIN, MIN, false).is_none());
    }
}

/// Recheck state after the async DOM query. Chromium's recommendation also
/// protects pages with active device access and live capture sessions.
#[pyfunction]
pub fn blocked(tab: &Bound<'_, PyAny>) -> PyResult<bool> {
    let tabs = tab.getattr("browser")?.getattr("tabs")?;
    if tabs.call_method0("currentWidget")?.is(tab) {
        return Ok(true);
    }
    let page = tab.call_method0("page")?;
    if page
        .call_method0("lifecycleState")?
        .getattr("name")?
        .extract::<String>()?
        != "Active"
    {
        return Ok(true);
    }
    for condition in ["isVisible", "isLoading", "recentlyAudible"] {
        if page.call_method0(condition)?.is_truthy()? {
            return Ok(true);
        }
    }
    let scheme = tab
        .call_method0("url")?
        .call_method0("scheme")?
        .extract::<String>()?;
    if !matches!(scheme.as_str(), "http" | "https") {
        return Ok(true);
    }
    if !page.call_method0("devToolsPage")?.is_none() {
        return Ok(true);
    }
    let failure = tab.getattr("failure")?;
    if !failure.is_none() && !failure.call_method0("isHidden")?.is_truthy()? {
        return Ok(true);
    }
    Ok(page
        .call_method0("recommendedState")?
        .getattr("name")?
        .extract::<String>()?
        == "Active")
}

/// Ask Windows once per sweep, independently of the number of tabs.
/// Processes on other platforms use the user-selected timeout.
#[cfg(windows)]
fn low_memory() -> bool {
    #[repr(C)]
    #[derive(Default)]
    struct Status {
        size: u32,
        load: u32,
        total: u64,
        available: u64,
        total_page: u64,
        free_page: u64,
        total_virtual: u64,
        free_virtual: u64,
        extended: u64,
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GlobalMemoryStatusEx(status: *mut Status) -> i32;
    }
    let mut status = Status {
        size: std::mem::size_of::<Status>() as u32,
        ..Default::default()
    };
    // SAFETY: size and layout match MEMORYSTATUSEX and the OS does not
    // retain the pointer after the synchronous call.
    let success = unsafe { GlobalMemoryStatusEx(&mut status) };
    success != 0 && (status.load >= 88 || status.available < 512 * 1024 * 1024)
}
#[cfg(not(windows))]
fn low_memory() -> bool {
    false
}

#[pyfunction]
pub fn reclaim(window: &Bound<'_, PyAny>, manual: bool) -> PyResult<usize> {
    let configured = window
        .getattr("network")?
        .getattr("delay")?
        .extract::<u64>()?;
    if configured == 0 && !manual {
        return Ok(0);
    }
    let pressure = low_memory();
    let timeout = if manual {
        0
    } else if pressure {
        configured.min(15)
    } else {
        configured
    };
    let tabs = window.getattr("tabs")?;
    let count = tabs.call_method0("count")?.extract::<i32>()?;
    let current = tabs.call_method0("currentIndex")?.extract::<i32>()?;
    let now = Instant::now();
    let mut pending = Vec::new();
    for index in 0..count {
        if index == current {
            continue;
        }
        let tab = tabs.call_method1("widget", (index,))?;
        if tab.getattr("view")?.is_none() {
            continue;
        }
        let state = tab.getattr("residency")?;
        let state = state.extract::<PyRef<'_, Residency>>()?;
        let Some(hidden) = state.hidden else { continue };
        if state.discarded
            || state.pinned
            || state.outstanding.is_some()
            || now.duration_since(hidden).as_secs() < timeout
        {
            continue;
        }
        if !manual
            && state
                .last_check
                .is_some_and(|last| now.duration_since(last) < Duration::from_secs(30))
        {
            continue;
        }
        pending.push((hidden, tab));
    }
    pending.sort_by_key(|(hidden, _)| *hidden);
    let mut checks = 0;
    for (_, tab) in pending {
        if blocked(&tab)? {
            // Avoid polling media and busy tabs every five seconds.
            if !manual && !pressure {
                tab.getattr("residency")?
                    .extract::<PyRefMut<'_, Residency>>()?
                    .last_check = Some(now);
            }
            continue;
        }
        let handle = tab.getattr("residency")?;
        let ticket = {
            let mut state = handle.extract::<PyRefMut<'_, Residency>>()?;
            if manual {
                state.last_check = None;
            }
            state.due(
                now,
                if manual {
                    Duration::from_nanos(1)
                } else {
                    Duration::from_secs(timeout)
                },
                false,
            )
        };
        if let Some(ticket) = ticket {
            tab.call_method1("check_idle", (ticket, manual))?;
            checks += 1;
            if !manual && checks >= if pressure { 8 } else { 3 } {
                break;
            }
        }
    }
    Ok(checks)
}
