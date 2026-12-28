use pyo3::{prelude::*, types::PyBytes};
type Obj<'a> = Bound<'a, PyAny>;
pub fn reduced() -> bool {
    std::env::var_os("CHRUST_REDUCED_MOTION").is_some_and(|s| !s.is_empty())
}
pub fn animation<'a>(effect: &Obj<'a>, key: &[u8], ms: i32) -> PyResult<Obj<'a>> {
    let py = effect.py();
    let core = py.import("PySide6.QtCore")?;
    let motion =
        core.getattr("QPropertyAnimation")?
            .call1((effect, PyBytes::new(py, key), effect))?;
    motion.call_method1("setDuration", (ms,))?;
    motion.call_method1(
        "setEasingCurve",
        (core.getattr("QEasingCurve")?.getattr("OutCubic")?,),
    )?;
    Ok(motion)
}
#[pyfunction]
pub fn fade(panel: &Obj, finish: &Obj) -> PyResult<()> {
    if reduced() || panel.is_none() || !panel.call_method0("graphicsEffect")?.is_none() {
        return Ok(());
    }
    let effect = panel
        .py()
        .import("PySide6.QtWidgets")?
        .getattr("QGraphicsOpacityEffect")?
        .call1((panel,))?;
    panel.call_method1("setGraphicsEffect", (&effect,))?;
    let motion = animation(&effect, b"opacity", 175)?;
    motion.call_method1("setStartValue", (0.32,))?;
    motion.call_method1("setEndValue", (1.0,))?;
    motion
        .getattr("finished")?
        .call_method1("connect", (finish,))?;
    motion.call_method0("start")?;
    Ok(())
}

#[pyfunction]
pub fn focus_glow(field: &Obj, active: bool) -> PyResult<()> {
    if reduced() {
        return Ok(());
    }
    if !field.hasattr("pulse")? {
        if !active {
            return Ok(());
        }
        let py = field.py();
        let glow = py
            .import("PySide6.QtWidgets")?
            .getattr("QGraphicsDropShadowEffect")?
            .call1((field,))?;
        let color = py
            .import("PySide6.QtGui")?
            .getattr("QColor")?
            .call1((102, 115, 255, 124))?;
        glow.call_method1("setColor", (color,))?;
        glow.call_method1("setOffset", (0, 2))?;
        glow.call_method1("setBlurRadius", (0,))?;
        field.call_method1("setGraphicsEffect", (&glow,))?;
        field.setattr("pulse", animation(&glow, b"blurRadius", 220)?)?;
    }
    let glow = field.call_method0("graphicsEffect")?;
    let pulse = field.getattr("pulse")?;
    pulse.call_method0("stop")?;
    pulse.call_method1("setStartValue", (glow.call_method0("blurRadius")?,))?;
    pulse.call_method1("setEndValue", (if active { 32.0 } else { 0.0 },))?;
    pulse.call_method0("start")?;
    Ok(())
}

#[pyfunction]
pub fn slide_switch(widget: &Obj, on: bool) -> PyResult<()> {
    let target = if on { 1.0 } else { 0.0 };
    if reduced() || !widget.call_method0("isVisible")?.is_truthy()? {
        widget.call_method1("move_thumb", (target,))?;
        return Ok(());
    }
    if !widget.hasattr("slide")? {
        let qt = widget.py().import("PySide6.QtCore")?;
        let motion = qt.getattr("QVariantAnimation")?.call1((widget,))?;
        motion.call_method1("setDuration", (190,))?;
        motion.call_method1(
            "setEasingCurve",
            (qt.getattr("QEasingCurve")?.getattr("InOutCubic")?,),
        )?;
        motion
            .getattr("valueChanged")?
            .call_method1("connect", (widget.getattr("move_thumb")?,))?;
        widget.setattr("slide", motion)?;
    }
    let motion = widget.getattr("slide")?;
    motion.call_method0("stop")?;
    motion.call_method1("setStartValue", (widget.getattr("position")?,))?;
    motion.call_method1("setEndValue", (target,))?;
    motion.call_method0("start")?;
    Ok(())
}

#[pyfunction]
pub fn draw_switch(widget: &Obj) -> PyResult<()> {
    let py = widget.py();
    let core = py.import("PySide6.QtCore")?;
    let qt = core.getattr("Qt")?;
    let rect = core.getattr("QRectF")?;
    let gui = py.import("PySide6.QtGui")?;
    let paint = gui.getattr("QPainter")?;
    let color = gui.getattr("QColor")?;
    let x = widget.call_method0("width")?.extract::<f64>()? - 50.;
    let y = (widget.call_method0("height")?.extract::<f64>()? - 24.) / 2.;
    let t = widget.getattr("position")?.extract::<f64>()?.clamp(0., 1.);
    let track = color.call1((
        (136. - 51. * t) as i32,
        (149. - 49. * t) as i32,
        (170. + 72. * t) as i32,
    ))?;
    let p = paint.call1((widget,))?;
    let draw = || -> PyResult<()> {
        p.call_method1("setRenderHint", (paint.getattr("Antialiasing")?,))?;
        p.call_method1("setPen", (qt.getattr("NoPen")?,))?;
        p.call_method1("setBrush", (track,))?;
        p.call_method1("drawRoundedRect", (rect.call1((x, y, 44, 24))?, 12, 12))?;
        let width = 18. + 3. * (1. - (2. * t - 1.).abs());
        let left = x + 3. + (38. - width) * t;
        p.call_method1("setBrush", (color.call1((27, 32, 70, 50))?,))?;
        p.call_method1(
            "drawRoundedRect",
            (rect.call1((left, y + 4.5, width, 18))?, 9, 9),
        )?;
        p.call_method1("setBrush", (qt.getattr("white")?,))?;
        p.call_method1(
            "drawRoundedRect",
            (rect.call1((left, y + 3., width, 18))?, 9, 9),
        )?;
        if widget.call_method0("hasFocus")?.is_truthy()? {
            p.call_method1("setBrush", (qt.getattr("NoBrush")?,))?;
            p.call_method1(
                "setPen",
                (gui.getattr("QPen")?
                    .call1((color.call1(("#8198ff",))?, 1.5))?,),
            )?;
            p.call_method1(
                "drawRoundedRect",
                (rect.call1((x - 2., y - 2., 48, 28))?, 14, 14),
            )?;
        }
        p.call_method1(
            "setPen",
            (widget
                .call_method0("palette")?
                .call_method0("windowText")?
                .call_method0("color")?,),
        )?;
        let area = widget
            .call_method0("rect")?
            .call_method1("adjusted", (2, 0, -58, 0))?;
        let flags = qt
            .getattr("AlignVCenter")?
            .call_method1("__or__", (qt.getattr("AlignLeft")?,))?;
        p.call_method1("drawText", (area, flags, widget.call_method0("text")?))?;
        Ok(())
    };
    let result = draw();
    p.call_method0("end")?;
    result
}
