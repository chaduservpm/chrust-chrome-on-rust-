//! Compile with rustc --edition 2021. The setup preflight and uninstaller
//! must cover exactly the same files as the staged distribution.
use std::fmt::Write;
use std::{env, fs, io, path::Path};

#[derive(Default)]
struct Manifest {
    probe: String,
    remove: String,
    files: usize,
}
fn component(name: &str) -> io::Result<&str> {
    if name.is_empty()
        || name.ends_with(['.', ' '])
        || name
            .chars()
            .any(|c| c.is_control() || r#"$"<>:|/\*?"#.contains(c))
    {
        Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!("unsafe installer filename {name:?}"),
        ))
    } else {
        Ok(name)
    }
}
impl Manifest {
    fn visit(&mut self, root: &Path, prefix: &str) -> io::Result<()> {
        let mut entries = fs::read_dir(root)?.collect::<io::Result<Vec<_>>>()?;
        entries.sort_by_key(|e| e.file_name());
        for e in entries {
            let name = e.file_name();
            let part = component(
                name.to_str()
                    .ok_or_else(|| io::Error::from(io::ErrorKind::InvalidData))?,
            )?;
            let dest = format!(r"{prefix}\{part}");
            let kind = e.file_type()?;
            if kind.is_dir() {
                self.visit(&e.path(), &dest)?;
                writeln!(self.remove, r#"RMDir "{dest}""#).unwrap();
            } else if kind.is_file() {
                self.files += 1;
                writeln!(self.probe, r#"!insertmacro Probe "{dest}""#).unwrap();
                writeln!(self.remove, r#"Delete "{dest}""#).unwrap();
            } else {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    format!("unsupported entry {dest}"),
                ));
            }
        }
        Ok(())
    }
}
fn main() -> io::Result<()> {
    let root = env::args().nth(1).unwrap_or_else(|| "/tmp/setup".into());
    let mut list = Manifest::default();
    list.visit(Path::new(&root), "$INSTDIR")?;
    if !Path::new(&root).join("chrust.exe").is_file() {
        return Err(io::Error::new(
            io::ErrorKind::NotFound,
            "missing chrust.exe",
        ));
    }
    fs::write("/tmp/probe-list.nsh", list.probe)?;
    fs::write("/tmp/files.nsh", list.remove)?;
    println!("{} installer files", list.files);
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_directives_and_traversal() {
        for value in ["..", "..\\a", "a\nb", "$OUTDIR", "x:stream", "*.dll", "x."] {
            assert!(component(value).is_err());
        }
        assert!(component("настройки 1.ini").is_ok());
    }
}
