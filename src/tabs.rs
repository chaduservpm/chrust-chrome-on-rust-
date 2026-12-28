use pyo3::prelude::*;
use std::fs::File;
use std::io::{BufRead, BufReader, Seek, SeekFrom};
use url::{Host, Url};

/// Move a full-width floating preview independently of Qt's narrow tab strip.
/// Only change logical order on drop. Off-edge dragging picks the closest tab.
#[pyclass]
pub struct Drag {
    source: usize,
    offset: i32,
    width: i32,
}
#[pymethods]
impl Drag {
    #[new]
    pub fn new(source: usize, offset: i32, width: i32) -> Self {
        Self {
            source,
            offset,
            width: width.max(1),
        }
    }
    pub fn position(&self, x: i32, window_width: i32) -> i32 {
        (x - self.offset).clamp(0, (window_width - self.width).max(0))
    }
    pub fn target(&self, x: i32, rects: Vec<(i32, i32)>) -> usize {
        let center = x - self.offset + self.width / 2;
        let mut dest = self.source;
        for (i, (left, width)) in rects.iter().enumerate() {
            let mid = left + width / 2;
            if i < self.source && center <= mid {
                return i;
            }
            if i > self.source && center >= mid {
                dest = i;
            }
        }
        dest
    }
}
#[pyfunction]
pub fn tab_width(available: i32, count: i32) -> i32 {
    (available / count.max(1)).clamp(110, 212)
}
#[pyfunction]
pub fn site(value: &str) -> Option<String> {
    let s = value.trim();
    if s.is_empty() || s.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return None;
    }
    let url = if s.contains("://") {
        Url::parse(s)
    } else {
        Url::parse(&format!("https://{s}"))
    }
    .ok()?;
    if !matches!(url.scheme(), "http" | "https")
        || !url.username().is_empty()
        || url.password().is_some()
    {
        return None;
    }
    match url.host()? {
        Host::Domain(host) if !host.contains('.') && host != "localhost" => None,
        _ => Some(url.into()),
    }
}
/// The sorted list is 38 MB. Only read the blocks containing the search path.
fn contains<R: BufRead + Seek>(data: &mut R, needle: &str) -> std::io::Result<bool> {
    let mut lo = 0;
    let mut hi = data.seek(SeekFrom::End(0))?;
    let mut buf = Vec::with_capacity(256);
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        data.seek(SeekFrom::Start(mid))?;
        if mid != lo {
            buf.clear();
            data.read_until(b'\n', &mut buf)?;
        }
        let pos = data.stream_position()?;
        if pos >= hi {
            // The interval ends on the same line. Inspect its first record.
            data.seek(SeekFrom::Start(lo))?;
        }
        let start = data.stream_position()?;
        buf.clear();
        let size = data.read_until(b'\n', &mut buf)?;
        if size == 0 {
            break;
        }
        while matches!(buf.last(), Some(b'\r' | b'\n')) {
            buf.pop();
        }
        match buf.as_slice().cmp(needle.as_bytes()) {
            std::cmp::Ordering::Equal => return Ok(true),
            std::cmp::Ordering::Less => lo = start + size as u64,
            std::cmp::Ordering::Greater => hi = start,
        }
    }
    Ok(false)
}
#[pyclass]
pub struct DomainList;
#[pymethods]
impl DomainList {
    #[new]
    fn new() -> Self {
        Self
    }
    #[pyo3(name = "match")]
    fn lookup(&self, url: &Bound<'_, PyAny>) -> PyResult<String> {
        let name: String = url.call_method0("host")?.extract()?;
        let Ok(Host::Domain(domain)) = Host::parse(name.trim_end_matches('.')) else {
            return Ok(String::new());
        };
        let Ok(file) = File::open("src/domains.txt") else {
            return Ok(String::new());
        };
        let mut data = BufReader::with_capacity(4096, file);
        let mut key = domain.as_str();
        while let Some((_, parent)) = key.split_once('.') {
            if contains(&mut data, key).unwrap_or(false) {
                return Ok(key.to_owned());
            }
            key = parent;
        }
        Ok(String::new())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn clipboard_addresses() {
        assert_eq!(site("example.org").unwrap(), "https://example.org/");
        assert!(site("file:///C:/Users").is_none());
        assert!(site("https://a:b@example.org").is_none());
        assert!(site("javascript:alert(1)").is_none());
    }
    #[test]
    fn drag_uses_full_preview_at_edges() {
        let drag = Drag::new(1, 80, 170);
        let tabs = vec![(0, 170), (170, 170), (340, 170)];
        assert_eq!(drag.position(-500, 800), 0);
        assert_eq!(drag.position(990, 800), 630);
        assert_eq!(drag.target(-50, tabs.clone()), 0);
        assert_eq!(drag.target(265, tabs.clone()), 1);
        assert_eq!(drag.target(780, tabs), 2);
        assert_eq!(tab_width(1500, 1), 212);
        assert_eq!(tab_width(400, 30), 110);
    }
    #[test]
    fn lookup_at_both_ends_and_after_missing_trailing_newline() {
        let mut data = std::io::Cursor::new(b"a.org\r\nb.com\r\nbbbb.cc\r\nz.net");
        for name in ["a.org", "b.com", "bbbb.cc", "z.net"] {
            assert!(contains(&mut data, name).unwrap());
        }
        for name in ["0", "b.co", "bb", "z.org"] {
            assert!(!contains(&mut data, name).unwrap());
        }
    }
}

/// Only the foreground page gets a renderer. The rest store a URL and
/// a caption until selected, even when restoring hundreds of tabs.
#[pyfunction]
pub fn restore_session(ui: &Bound<'_, PyAny>, urls: Vec<String>) -> PyResult<()> {
    let tabs = ui.getattr("tabs")?;
    let strip = ui.getattr("strip")?;
    if !ui.getattr("sweep")?.call_method0("isActive")?.is_truthy()? {
        ui.getattr("sweep")?.call_method0("start")?;
    }
    let mut valid = urls.iter().filter_map(|s| site(s));
    let Some(first) = valid.next() else {
        return Ok(());
    };
    let current = tabs.call_method0("currentWidget")?;
    if !current
        .call_method0("url")?
        .call_method0("isEmpty")?
        .is_truthy()?
    {
        crate::action(ui, "new", -1)?;
    }
    tabs.call_method0("currentWidget")?
        .call_method1("setUrl", (ui.call_method1("url", (first,))?,))?;
    let muted = ui
        .py()
        .import("PySide6.QtGui")?
        .getattr("QColor")?
        .call1(("#8691ac",))?;
    for address in valid {
        let url = ui.call_method1("url", (&address,))?;
        let label = url.call_method0("host")?.extract::<String>()?;
        let page = ui.call_method1("make_page", (url,))?;
        page.getattr("residency")?
            .call_method1("visible", (false,))?;
        tabs.call_method1("addTab", (&page, &label))?;
        let index = strip.call_method1("addTab", (&label,))?;
        strip.call_method1("setTabTextColor", (&index, &muted))?;
        strip.call_method1("setTabToolTip", (index, address))?;
    }
    Ok(())
}

/// Keep at most twenty addresses, never live pages or their renderers.
#[pyclass]
#[derive(Default)]
pub struct ClosedTabs(std::collections::VecDeque<String>);
#[pymethods]
impl ClosedTabs {
    #[new]
    fn new() -> Self {
        Self::default()
    }
    fn remember(&mut self, url: &str) {
        if url.len() > 8192 {
            return;
        }
        if let Some(address) = site(url) {
            if self.0.len() == 20 {
                self.0.pop_front();
            }
            self.0.push_back(address);
        }
    }
    fn pop(&mut self) -> Option<String> {
        self.0.pop_back()
    }
    fn clear(&mut self) {
        self.0.clear();
    }
}

#[test]
fn recent_addresses_are_bounded() {
    let mut list = ClosedTabs::default();
    for n in 0..30 {
        list.remember(&format!("https://example.org/{n}"));
    }
    list.remember("javascript:alert(1)");
    assert_eq!(list.0.len(), 20);
    assert_eq!(list.pop().as_deref(), Some("https://example.org/29"));
    list.clear();
    assert!(list.pop().is_none());
}
