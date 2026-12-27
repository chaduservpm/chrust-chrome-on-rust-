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
    if !tab
        .getattr("failure")?
        .call_method0("isHidden")?
        .is_truthy()?
    {
        return Ok(true);
    }
    Ok(page
        .call_method0("recommendedState")?
        .getattr("name")?
        .extract::<String>()?
        == "Active")
}
