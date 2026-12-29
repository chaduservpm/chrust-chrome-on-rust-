//! Permission decisions and download warnings are native dialogs. No
//! untrusted web content may supply rich text or choose the default button.
use pyo3::prelude::*;
use url::Url;

pub fn question(
    parent: &Bound<'_, PyAny>,
    title: &str,
    body: &str,
    accept: &str,
    cancel: &str,
) -> PyResult<bool> {
    let py = parent.py();
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let class = py.import("PySide6.QtWidgets")?.getattr("QMessageBox")?;
    let dialog = class.call1((parent,))?;
    dialog.call_method1("setWindowTitle", (title,))?;
    dialog.call_method1("setTextFormat", (qt.getattr("PlainText")?,))?;
    dialog.call_method1("setIcon", (class.getattr("Warning")?,))?;
    dialog.call_method1("setText", (body,))?;
    let yes = dialog.call_method1("addButton", (accept, class.getattr("AcceptRole")?))?;
    let no = dialog.call_method1("addButton", (cancel, class.getattr("RejectRole")?))?;
    dialog.call_method1("setDefaultButton", (&no,))?;
    dialog.call_method1("setEscapeButton", (&no,))?;
    dialog.call_method0("exec")?;
    let selected = dialog.call_method0("clickedButton")?.is(&yes);
    dialog.call_method0("deleteLater")?;
    Ok(selected)
}
pub fn address(url: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    let bytes = url
        .call_method0("toEncoded")?
        .call_method0("data")?
        .extract::<Vec<u8>>()?;
    let Ok(value) = Url::parse(&String::from_utf8_lossy(&bytes)) else {
        return Ok(None);
    };
    if !matches!(value.scheme(), "http" | "https")
        || !value.has_host()
        || !value.username().is_empty()
        || value.password().is_some()
    {
        return Ok(None);
    }
    Ok(Some(value.origin().ascii_serialization()))
}
fn permission_label(kind: &str, en: bool) -> Option<&'static str> {
    let (ru, eng) = match kind {
        "MediaAudioCapture" => ("микрофон", "microphone"),
        "MediaVideoCapture" => ("камеру", "camera"),
        "MediaAudioVideoCapture" => ("камеру и микрофон", "camera and microphone"),
        "Geolocation" => ("местоположение", "location"),
        _ => return None,
    };
    Some(if en { eng } else { ru })
}
fn eligible(tab: &Bound<'_, PyAny>, site: &str) -> PyResult<bool> {
    let owner = tab.getattr("browser")?;
    if !owner.call_method0("isActiveWindow")?.is_truthy()?
        || !owner
            .getattr("tabs")?
            .call_method0("currentWidget")?
            .is(tab)
        || !tab.call_method0("isVisible")?.is_truthy()?
    {
        return Ok(false);
    }
    let page = tab.call_method0("page")?;
    if page.call_method0("isLoading")?.is_truthy()? {
        return Ok(false);
    }
    Ok(site.starts_with("https://")
        && address(&page.call_method0("url")?)?.as_deref() == Some(site))
}
fn decide(tab: &Bound<'_, PyAny>, request: &Bound<'_, PyAny>, en: bool) -> PyResult<bool> {
    let kind = request
        .call_method0("permissionType")?
        .getattr("name")?
        .extract::<String>()?;
    let Some(label) = permission_label(&kind, en) else {
        return Ok(false);
    };
    let Some(site) = address(&request.call_method0("origin")?)? else {
        return Ok(false);
    };
    if !eligible(tab, &site)? {
        return Ok(false);
    }
    let epoch = tab.getattr("navigation_id")?.extract::<u64>()?;
    let body = if en {
        format!(
            "{site}\n\nAllow this site to use your {label}?\nThis decision is not saved to disk."
        )
    } else {
        format!("{site}\n\nРазрешить сайту использовать {label}?\nРешение не сохраняется на диске.")
    };
    let allowed = question(
        &tab.getattr("browser")?,
        if en {
            "Site permission"
        } else {
            "Доступ сайта"
        },
        &body,
        if en { "Allow" } else { "Разрешить" },
        if en { "Block" } else { "Запретить" },
    )?;
    // Navigation and focus can change while the modal event loop runs.
    if !allowed
        || !request.call_method0("isValid")?.is_truthy()?
        || epoch != tab.getattr("navigation_id")?.extract::<u64>()?
    {
        return Ok(false);
    }
    eligible(tab, &site)
}

#[pyfunction]
pub fn handle_permission(
    tab: &Bound<'_, PyAny>,
    request: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    if !request.call_method0("isValid")?.is_truthy()? {
        return Ok(());
    }
    let granted = decide(tab, request, en).unwrap_or(false);
    if request.call_method0("isValid")?.is_truthy()? {
        request.call_method0(if granted { "grant" } else { "deny" })?;
    }
    Ok(())
}

#[pyfunction]
pub fn fullscreen_request(
    tab: &Bound<'_, PyAny>,
    request: &Bound<'_, PyAny>,
    en: bool,
) -> PyResult<()> {
    let owner = tab.getattr("browser")?;
    if !request.call_method0("toggleOn")?.is_truthy()? {
        request.call_method0("accept")?;
        owner.call_method1("restore_screen", (tab,))?;
        return Ok(());
    }
    // Chromium checks user activation and the embedding frame's fullscreen
    // policy. An embedded player may have a different origin from its host.
    let origin = address(&request.call_method0("origin")?)?;
    let top = address(&tab.call_method0("url")?)?;
    let foreground = owner.call_method0("isActiveWindow")?.is_truthy()?
        && owner
            .getattr("tabs")?
            .call_method0("currentWidget")?
            .is(tab)
        && tab.call_method0("isVisible")?.is_truthy()?;
    if let (Some(site), Some(host)) = (origin, top) {
        if foreground
            && (site == host || (site.starts_with("https://") && host.starts_with("https://")))
        {
            let label = if en {
                "Esc to exit full screen"
            } else {
                "Esc — выйти из полноэкранного режима"
            };
            request.call_method0("accept")?;
            owner.call_method1("enter_screen", (tab, format!("{site}   ·   {label}")))?;
            return Ok(());
        }
    }
    request.call_method0("reject")?;
    Ok(())
}
