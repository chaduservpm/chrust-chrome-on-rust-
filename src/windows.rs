//! Window transfer keeps the same QWidget, page, navigation stack and renderer.
use pyo3::prelude::*;

#[pyfunction]
pub fn outside_strip(x: i32, y: i32, width: i32, height: i32, count: usize) -> bool {
    count > 1 && (y < -28 || y > height + 28 || x < -32 || x > width + 32)
}
#[pyfunction]
pub fn transfer_tab(
    source: &Bound<'_, PyAny>,
    target: &Bound<'_, PyAny>,
    index: i32,
) -> PyResult<bool> {
    if source.is(target) || !source.getattr("root")?.is(&target.getattr("root")?) {
        return Ok(false);
    }
    let old = source.getattr("tabs")?;
    let count = old.call_method0("count")?.extract::<i32>()?;
    if index < 0 || index >= count {
        return Ok(false);
    }
    let page = old.call_method1("widget", (index,))?;
    let bar = source.getattr("strip")?;
    let label = bar.call_method1("tabText", (index,))?;
    let icon = bar.call_method1("tabIcon", (index,))?;
    let tip = bar.call_method1("tabToolTip", (index,))?;
    let color = bar.call_method1("tabTextColor", (index,))?;
    let tabs = target.getattr("tabs")?;
    let strip = target.getattr("strip")?;
    // Suppress intermediate selections while the content and the two
    // visual strips have different indices.
    let first = bar.call_method1("blockSignals", (true,))?;
    let second = strip.call_method1("blockSignals", (true,))?;
    let result = (|| -> PyResult<()> {
        old.call_method1("removeTab", (index,))?;
        bar.call_method1("removeTab", (index,))?;
        bar.call_method1("setCurrentIndex", (old.call_method0("currentIndex")?,))?;
        page.setattr("browser", target)?;
        let dest = strip.call_method1("addTab", (icon, &label))?;
        strip.call_method1("setTabToolTip", (&dest, tip))?;
        strip.call_method1("setTabTextColor", (&dest, color))?;
        tabs.call_method1("addTab", (&page, label))?;
        tabs.call_method1("setCurrentWidget", (&page,))?;
        strip.call_method1("setCurrentIndex", (dest,))?;
        Ok(())
    })();
    bar.call_method1("blockSignals", (first,))?;
    strip.call_method1("blockSignals", (second,))?;
    result?;
    target.call_method0("refresh")?;
    if count == 1 {
        source.call_method0("close")?;
    }
    Ok(true)
}

#[test]
fn threshold_keeps_small_movements_inside() {
    assert!(!outside_strip(124, 48, 900, 40, 2));
    assert!(outside_strip(124, 100, 900, 40, 2));
    assert!(outside_strip(-40, 10, 900, 40, 2));
    assert!(!outside_strip(-40, 10, 900, 40, 1));
}

/// Clamp the new window to the monitor under the pointer. Virtual desktops
/// may have negative coordinates, and monitors need not have the same DPI.
fn bounds(origin: i32, available: i32, requested: i32, pointer: i32, offset: i32) -> (i32, i32) {
    let size = requested.min(available);
    let at = (pointer - offset).clamp(origin, origin + available - size);
    (at, size)
}
#[pyfunction]
pub fn detach_window<'py>(
    source: &Bound<'py, PyAny>,
    index: i32,
    point: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let count = source
        .getattr("tabs")?
        .call_method0("count")?
        .extract::<i32>()?;
    if count < 2 || index < 0 || index >= count {
        return Ok(None);
    }
    let py = source.py();
    let app = py.import("PySide6.QtWidgets")?.getattr("QApplication")?;
    let screen = app.call_method1("screenAt", (point,))?;
    let screen = if screen.is_none() {
        source.call_method0("screen")?
    } else {
        screen
    };
    let area = screen.call_method0("availableGeometry")?;
    let axis = |coord: &str, dimension: &str, offset| -> PyResult<_> {
        Ok(bounds(
            area.call_method0(coord)?.extract()?,
            area.call_method0(dimension)?.extract()?,
            source.call_method0(dimension)?.extract()?,
            point.call_method0(coord)?.extract()?,
            offset,
        ))
    };
    let (left, width) = axis("x", "width", 100)?;
    let (top, height) = axis("y", "height", 36)?;
    let child = source.get_type().call1((source.getattr("root")?, true))?;
    child.call_method1("resize", (width, height))?;
    child.call_method1("move", (left, top))?;
    if !transfer_tab(source, &child, index)? {
        child.call_method0("close")?;
        return Ok(None);
    }
    child.call_method0("show")?;
    child.call_method0("raise_")?;
    child.call_method0("activateWindow")?;
    if std::env::var_os("CHRUST_REDUCED_MOTION").is_none() {
        let core = py.import("PySide6.QtCore")?;
        let animation = core.getattr("QPropertyAnimation")?;
        let prop = pyo3::types::PyBytes::new(py, b"windowOpacity");
        let fade = animation.call1((&child, prop, &child))?;
        fade.call_method1("setDuration", (145,))?;
        fade.call_method1("setStartValue", (0.78,))?;
        fade.call_method1("setEndValue", (1.0,))?;
        fade.call_method1("start", (animation.getattr("DeleteWhenStopped")?,))?;
    }
    Ok(Some(child))
}

#[test]
fn secondary_monitor() {
    assert_eq!(bounds(-1920, 1920, 1200, -40, 100), (-1200, 1200));
    assert_eq!(bounds(0, 900, 1200, 150, 100), (0, 900));
    assert_eq!(bounds(0, 1920, 900, 500, 100), (400, 900));
}
