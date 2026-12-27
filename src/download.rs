use pyo3::prelude::*;

#[pyfunction]
pub fn filename(s: &str) -> String {
    let base = s.rsplit(['/', '\\']).next().unwrap_or("");
    let clean: String = base
        .chars()
        .filter(|c| {
            !c.is_control() && !matches!(*c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
        })
        .collect();
    let name = clean.trim().trim_start_matches('.');
    if name.is_empty() || name.len() > 240 {
        "download".into()
    } else {
        name.into()
    }
}

#[pyfunction]
pub fn progress(received: i64, total: i64) -> String {
    let bytes = received.max(0);
    if total <= 0 {
        return format!("{bytes} Б");
    }
    format!(
        "{}% · {bytes} / {total} Б",
        (bytes as i128 * 100 / total as i128).min(100)
    )
}

#[test]
fn names() {
    assert_eq!(filename("../.folder/данные.csv"), "данные.csv");
    assert_eq!(filename(".."), "download");
    assert_eq!(filename("x\u{202e}test"), "xtest");
}
#[test]
fn sizes() {
    assert_eq!(progress(5, -1), "5 Б");
    assert_eq!(progress(5, 10), "50% · 5 / 10 Б");
}
