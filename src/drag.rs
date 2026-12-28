use crate::{tabs::Drag, windows};
use pyo3::prelude::*;
type Obj<'a> = Bound<'a, PyAny>;
fn number(obj: &Obj, key: &str) -> PyResult<i32> {
    obj.call_method0(key)?.extract()
}
fn caption(strip: &Obj, index: usize, width: i32) -> PyResult<String> {
    let label = strip
        .call_method1("tabText", (index,))?
        .extract::<String>()?
        .replace("&&", "&");
    let qt = strip.py().import("PySide6.QtCore")?.getattr("Qt")?;
    strip
        .call_method0("fontMetrics")?
        .call_method1(
            "elidedText",
            (label, qt.getattr("ElideRight")?, (width - 34).max(0)),
        )?
        .extract()
}
fn preview(strip: &Obj, owner: &Obj, rect: &Obj) -> PyResult<()> {
    let py = strip.py();
    let widgets = py.import("PySide6.QtWidgets")?;
    let qt = py.import("PySide6.QtCore")?.getattr("Qt")?;
    let ghost = widgets.getattr("QLabel")?.call1((owner,))?;
    ghost.call_method1("setTextFormat", (qt.getattr("PlainText")?,))?;
    ghost.call_method1("setObjectName", ("floatingTab",))?;
    ghost.call_method1("setFixedSize", (rect.call_method0("size")?,))?;
    let marker = widgets.getattr("QWidget")?.call1((owner,))?;
    marker.call_method1("setStyleSheet", ("background:#8c91ff;border-radius:2px",))?;
    marker.call_method1("resize", (4, 30))?;
    for (name, widget) in [("ghost", &ghost), ("marker", &marker)] {
        widget.call_method1(
            "setAttribute",
            (qt.getattr("WA_TransparentForMouseEvents")?,),
        )?;
        strip.setattr(name, widget)?;
    }
    ghost.call_method0("show")?;
    ghost.call_method0("raise_")?;
    Ok(())
}
#[pyfunction]
pub fn drag_to(strip: &Obj, point: &Obj, en: bool) -> PyResult<()> {
    let press = strip.getattr("press")?;
    let index = press.get_item(0)?.extract::<usize>()?;
    let count = number(strip, "count")? as usize;
    if index >= count {
        strip.call_method0("end")?;
        return Ok(());
    }
    let origin = press.get_item(1)?;
    let py = strip.py();
    let owner = strip.getattr("owner")?;
    if strip.getattr("ghost")?.is_none() {
        let distance = number(
            &point.call_method1("__sub__", (&origin,))?,
            "manhattanLength",
        )?;
        let app = py.import("PySide6.QtWidgets")?.getattr("QApplication")?;
        if distance < number(&app, "startDragDistance")? {
            return Ok(());
        }
        let rect = strip.call_method1("tabRect", (index,))?;
        let offset = number(&origin, "x")? - number(&rect, "x")?;
        strip.setattr(
            "motion",
            Py::new(py, Drag::new(index, offset, number(&rect, "width")?))?,
        )?;
        strip.setattr("dest", index)?;
        preview(strip, &owner, &rect)?;
    }
    let motion = strip.getattr("motion")?;
    let drag = motion.extract::<PyRef<Drag>>()?;
    let cursor = strip.call_method1("mapTo", (&owner, point))?;
    let x = drag.position(number(&cursor, "x")?, number(&owner, "width")?);
    let ghost = strip.getattr("ghost")?;
    let marker = strip.getattr("marker")?;
    if strip.call_method1("outside", (point,))?.is_truthy()? {
        marker.call_method0("hide")?;
        let limit = (number(&owner, "height")? - number(&ghost, "height")?).max(0);
        let y = (number(&cursor, "y")? - 18).clamp(0, limit);
        ghost.call_method1("move", (x, y))?;
        ghost.call_method1(
            "setText",
            (if en {
                "↗  New window"
            } else {
                "↗  Новое окно"
            },),
        )?;
        return Ok(());
    }
    let point_type = py.import("PySide6.QtCore")?.getattr("QPoint")?;
    let zero = strip.call_method1("mapTo", (&owner, point_type.call0()?))?;
    ghost.call_method1("move", (x, number(&zero, "y")?))?;
    let label = caption(strip, index, number(&ghost, "width")?)?;
    ghost.call_method1("setText", (label,))?;
    let mut boxes = Vec::with_capacity(count);
    for i in 0..count {
        let rect = strip.call_method1("tabRect", (i,))?;
        boxes.push((number(&rect, "x")?, number(&rect, "width")?));
    }
    let dest = drag.target(number(point, "x")?, boxes);
    strip.setattr("dest", dest)?;
    let rect = strip.call_method1("tabRect", (dest,))?;
    let edge = if dest < index {
        number(&rect, "left")?
    } else {
        number(&rect, "right")? - 3
    };
    let pos = strip.call_method1("mapTo", (&owner, point_type.call1((edge, 5))?))?;
    marker.call_method1("move", (pos,))?;
    marker.call_method1("setVisible", (dest != index,))?;
    marker.call_method0("raise_")?;
    Ok(())
}

#[pyfunction]
pub fn drop_tab(strip: &Obj, event: &Obj, all: &Obj, movement: (i32, i32)) -> PyResult<()> {
    let (source, dest) = movement;
    let pos = event
        .call_method0("globalPosition")?
        .call_method0("toPoint")?;
    let owner = strip.getattr("owner")?;
    for target in all.try_iter()? {
        let target = target?;
        if owner.is(&target) || !target.call_method0("isVisible")?.is_truthy()? {
            continue;
        }
        let bar = target.getattr("strip")?;
        let local = bar.call_method1("mapFromGlobal", (&pos,))?;
        if bar
            .call_method0("rect")?
            .call_method1("contains", (local,))?
            .is_truthy()?
            && windows::transfer_tab(&owner, &target, source)?
        {
            target.call_method0("raise_")?;
            target.call_method0("activateWindow")?;
            return Ok(());
        }
    }
    let local = event.call_method0("position")?.call_method0("toPoint")?;
    if strip.call_method1("outside", (local,))?.is_truthy()? {
        owner.call_method1("detach", (source, pos))?;
    } else if source != dest && source.max(dest) < number(strip, "count")? {
        strip.call_method1("moveTab", (source, dest))?;
        strip.call_method1("setCurrentIndex", (dest,))?;
    }
    Ok(())
}
