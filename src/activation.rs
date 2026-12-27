//! A personal code is compared with the encrypted bot response for
//! a single outstanding Telegram request.
use pyo3::{exceptions::PyValueError, prelude::*};
use std::{
    fs::File,
    io::Read,
    path::PathBuf,
    time::{SystemTime, UNIX_EPOCH},
};
use url::Url;
fn valid_code(code: &str) -> bool {
    let Some(rest) = code.strip_prefix("CH-") else {
        return false;
    };
    let groups = rest.split('-');
    groups.clone().count() == 3
        && groups
            .into_iter()
            .all(|s| s.len() == 4 && s.bytes().all(|b| b.is_ascii_hexdigit()))
}
const MAX: u64 = 16384;

#[pyfunction]
pub fn activation_file(path: PathBuf, plan: &str) -> PyResult<String> {
    if !plan.is_empty() && !valid_code(&plan.trim().to_ascii_uppercase()) {
        return Err(invalid());
    }
    let mut buffer = String::new();
    let file = File::open(path)?;
    if !file.metadata()?.is_file() {
        return Err(invalid());
    }
    file.take(MAX + 1).read_to_string(&mut buffer)?;
    if buffer.len() as u64 > MAX || !buffer.starts_with("CH3-") {
        return Err(invalid());
    }
    Ok(buffer.trim().to_string())
}
fn invalid() -> PyErr {
    PyValueError::new_err("Invalid or expired chrust confirmation")
}
fn validate(data: &[u8], nonce: &str, code: &str, now: u64) -> Option<(String, u64)> {
    let (plan, challenge, link, expires, deadline): (String, String, String, u64, u64) =
        serde_json::from_slice(data).ok()?;
    if !valid_code(&plan)
        || (!code.is_empty() && plan != code.trim().to_ascii_uppercase())
        || challenge != nonce
        || expires <= now
        || deadline <= now
        || deadline > now + 330
        || expires > now + 32 * 86400
    {
        return None;
    }
    let url = Url::parse(&link).ok()?;
    if url.scheme() != "https"
        || url.host_str().is_none()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.fragment().is_some()
    {
        return None;
    }
    Some((url.into(), expires))
}
#[pyfunction]
pub fn verify_confirmation(data: &[u8], nonce: &str, code: &str) -> PyResult<(String, u64)> {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|_| invalid())?
        .as_secs();
    validate(data, nonce, code, now).ok_or_else(invalid)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn verify_request_and_expiry() {
        let data = br#"["CH-1234-ABCD-EF01","a","https://example.org/sub",900,300]"#;
        let code = "CH-1234-ABCD-EF01";
        assert!(validate(data, "a", code, 1).is_some());
        assert!(validate(data, "a", "CH-1234-ABCD-EF02", 1).is_none());
        assert!(validate(data, "b", code, 1).is_none());
        assert!(validate(data, "a", code, 300).is_none());
        assert!(!valid_code("CHRUST-10"));
        assert!(
            validate(
                br#"["CH-1234-ABCD-EF01","a","http://example.org",900,300]"#,
                "a",
                code,
                1
            )
            .is_none()
        );
    }
}
