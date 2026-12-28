//! Suggested names originate on a remote server. Never use a path supplied
//! by a site and never derive the warning solely from its claimed MIME type.
use crate::security;
use pyo3::prelude::*;
use std::path::{Path, PathBuf};

fn unsafe_char(c: char) -> bool {
    c.is_control()
        || matches!(c,'\u{061c}'|'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}')
}
fn device(name: &str) -> bool {
    let stem = name
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end()
        .to_ascii_uppercase();
    matches!(
        stem.as_str(),
        "CON" | "PRN" | "NUL" | "AUX" | "CONIN$" | "CONOUT$" | "CLOCK$"
    ) || ["COM", "LPT"].iter().any(|prefix| {
        stem.strip_prefix(prefix).is_some_and(|s| {
            matches!(
                s,
                "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
            )
        })
    })
}
pub fn sanitize(value: &str) -> String {
    let leaf = value.rsplit(['/', '\\']).next().unwrap_or("");
    let clean: String = leaf
        .chars()
        .filter(|c| !unsafe_char(*c))
        .map(|c| if "<>:\"|?*".contains(c) { '_' } else { c })
        .collect();
    let clean = clean.trim_matches(|c: char| c == '.' || c.is_whitespace());
    if clean.is_empty() {
        return "download".into();
    }
    let mut name = if device(clean) {
        format!("_{clean}")
    } else {
        clean.to_owned()
    };
    if name.len() > 224 {
        let suffix = name
            .rfind('.')
            .filter(|i| name.len() - i <= 24)
            .map(|i| name[i..].to_string())
            .unwrap_or_default();
        let mut end = 200;
        while !name.is_char_boundary(end) {
            end -= 1
        }
        name.truncate(end);
        name.push_str(&suffix);
    }
    name
}
fn active(name: &str) -> bool {
    let normalized = name.to_ascii_lowercase();
    normalized.split('.').skip(1).any(|part| {
        matches!(
            part.trim(),
            "exe"
                | "com"
                | "scr"
                | "msi"
                | "msix"
                | "msp"
                | "msixbundle"
                | "appx"
                | "appxbundle"
                | "appinstaller"
                | "application"
                | "bat"
                | "cmd"
                | "ps1"
                | "psm1"
                | "psd1"
                | "vbs"
                | "vbe"
                | "js"
                | "jse"
                | "wsf"
                | "wsh"
                | "wsc"
                | "hta"
                | "reg"
                | "inf"
                | "lnk"
                | "url"
                | "scf"
                | "pif"
                | "dll"
                | "ocx"
                | "cpl"
                | "sys"
                | "drv"
                | "jar"
                | "chm"
                | "msc"
                | "sct"
                | "gadget"
                | "iso"
                | "img"
                | "vhd"
                | "vhdx"
                | "docm"
                | "xlsm"
                | "pptm"
                | "xlam"
                | "xll"
                | "dotm"
                | "py"
                | "pyw"
                | "sh"
                | "desktop"
        )
    })
}
fn risky_mime(value: &str) -> bool {
    matches!(
        value
            .split(';')
            .next()
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase()
            .as_str(),
        "application/x-msdownload"
            | "application/x-msdos-program"
            | "application/x-executable"
            | "application/vnd.microsoft.portable-executable"
            | "application/x-msi"
            | "application/x-sh"
            | "application/x-bat"
            | "application/java-archive"
            | "application/x-powershell"
    )
}

#[pyfunction]
pub fn select_download(
    dock: &Bound<'_, PyAny>,
    suggested: &str,
    en: bool,
) -> PyResult<Option<String>> {
    let net = dock.call_method0("parent")?.getattr("network")?;
    let folder = PathBuf::from(net.getattr("folder")?.extract::<String>()?);
    let path = folder.join(suggested);
    let candidate = path.to_string_lossy().to_string();
    if !net.getattr("values")?.get_item("ask")?.is_truthy()?
        && folder.is_absolute()
        && folder.is_dir()
        && !path.exists()
        && !path.is_symlink()
    {
        return Ok(Some(candidate));
    }
    let dialog = dock
        .py()
        .import("PySide6.QtWidgets")?
        .getattr("QFileDialog")?;
    let title = if en {
        "Save file"
    } else {
        "Сохранить файл"
    };
    let result = dialog.call_method1("getSaveFileName", (dock, title, candidate))?;
    let value = result.get_item(0)?.extract::<String>()?;
    Ok((!value.is_empty()).then_some(value))
}
fn allowed_target(path: &Path) -> bool {
    let Some(name) = path.file_name().and_then(|s| s.to_str()) else {
        return false;
    };
    path.is_absolute()
        && !path.is_symlink()
        && !path.is_dir()
        && !device(name)
        && !name.ends_with([' ', '.'])
        && !name.contains(':')
        && !name.chars().any(unsafe_char)
}
fn prepare(
    dock: &Bound<'_, PyAny>,
    job: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<Option<(String, String)>> {
    let supplied = job.call_method0("suggestedFileName")?.extract::<String>()?;
    let suggested = sanitize(&supplied);
    let Some(selected) = dock
        .call_method1("choose", (&suggested,))?
        .extract::<Option<String>>()?
    else {
        return Ok(None);
    };
    let path = Path::new(&selected);
    if !allowed_target(path) {
        let text = if en {
            "Choose a regular file with a safe name."
        } else {
            "Выберите обычный файл с допустимым именем."
        };
        dock.py()
            .import("PySide6.QtWidgets")?
            .getattr("QMessageBox")?
            .call_method1("warning", (dock, "chrust", text))?;
        return Ok(None);
    }
    let name = path.file_name().unwrap().to_string_lossy().to_string();
    let mime = job.call_method0("mimeType")?.extract::<String>()?;
    let source = security::address(&job.call_method0("url")?)?;
    let insecure = source.as_ref().is_none_or(|s| !s.starts_with("https://"));
    let suspicious = suggested != supplied;
    if insecure || suspicious || active(&name) || active(&suggested) || risky_mime(&mime) {
        let mut reasons = Vec::new();
        if insecure {
            reasons.push(if en {
                "The source is not a direct HTTPS address."
            } else {
                "Источник не является прямым HTTPS-адресом."
            });
        }
        if suspicious {
            reasons.push(if en {
                "The suggested name was sanitized."
            } else {
                "Исходное имя пришлось изменить для безопасности."
            });
        }
        if active(&name) || active(&suggested) || risky_mime(&mime) {
            reasons.push(if en {
                "This file may run code when opened."
            } else {
                "При открытии файл может запустить код."
            });
        }
        let site = source.unwrap_or_else(|| {
            if en {
                "Unknown source".into()
            } else {
                "Неизвестный источник".into()
            }
        });
        let body = format!("{name}\n{site}\n\n{}", reasons.join("\n"));
        if !security::question(
            dock,
            if en {
                "Confirm download"
            } else {
                "Подтвердите загрузку"
            },
            &body,
            if en { "Save" } else { "Сохранить" },
            if en { "Cancel" } else { "Отмена" },
        )? {
            return Ok(None);
        }
    }
    let parent = path.parent().unwrap().to_string_lossy().to_string();
    job.call_method1("setDownloadDirectory", (parent,))?;
    job.call_method1("setDownloadFileName", (&name,))?;
    Ok(Some((name, selected)))
}
#[pyfunction]
pub fn prepare_download(
    dock: &Bound<'_, PyAny>,
    job: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<Option<(String, String)>> {
    let result = prepare(dock, job, en);
    if !matches!(result, Ok(Some(_))) {
        let _ = job.call_method0("cancel");
    }
    result
}
