use pyo3::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, io, io::Write, path::PathBuf};
use url::Url;

type Entry = (String, String);

fn allowed(s: &str) -> bool {
    Url::parse(s).is_ok_and(|u| {
        matches!(u.scheme(), "http" | "https")
            && u.has_host()
            && u.username().is_empty()
            && u.password().is_none()
    })
}

#[pyclass]
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Profile {
    #[serde(skip)]
    path: Option<PathBuf>,
    #[pyo3(get)]
    bookmarks: Vec<Entry>,
    #[pyo3(get)]
    history: Vec<Entry>,
    #[pyo3(get)]
    session: Vec<String>,
}

impl Profile {
    pub fn open(path: Option<PathBuf>) -> io::Result<Self> {
        let mut data = Self::default();
        if let Some(file) = &path {
            match fs::read(file) {
                Ok(bytes) => data = serde_json::from_slice(&bytes)?,
                Err(e) if e.kind() == io::ErrorKind::NotFound => (),
                Err(e) => return Err(e),
            }
        }
        data.path = path;
        data.session.retain(|s| allowed(s));
        data.bookmarks.retain(|e| allowed(&e.0));
        data.history.retain(|e| allowed(&e.0));
        Ok(data)
    }
    fn save(&self) -> io::Result<()> {
        let Some(path) = &self.path else {
            return Ok(());
        };
        fs::create_dir_all(path.parent().unwrap())?;
        let tmp = path.with_extension(format!("{}.tmp", std::process::id()));
        let mut options = fs::OpenOptions::new();
        #[cfg(unix)]
        std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
        let mut f = options.write(true).create_new(true).open(&tmp)?;
        let result = (|| {
            f.write_all(&serde_json::to_vec(self)?)?;
            f.sync_all()?;
            fs::rename(&tmp, path)
        })();
        if result.is_err() {
            let _ = fs::remove_file(tmp);
        }
        result
    }
}

#[pymethods]
impl Profile {
    #[new]
    fn new(path: Option<PathBuf>) -> io::Result<Self> {
        Self::open(path)
    }
    #[getter]
    fn has_session(&self) -> bool {
        !self.session.is_empty()
    }
    fn marked(&self, url: &str) -> bool {
        self.bookmarks.iter().any(|e| e.0 == url)
    }
    fn toggle(&mut self, url: String, title: String) -> io::Result<()> {
        if !allowed(&url) {
            return Ok(());
        }
        if self.marked(&url) {
            self.bookmarks.retain(|e| e.0 != url)
        } else {
            self.bookmarks.insert(0, (url, title))
        }
        self.save()
    }
    fn visit(&mut self, url: String, title: String) -> io::Result<()> {
        if self.path.is_none() || !allowed(&url) {
            return Ok(());
        }
        self.history.retain(|e| e.0 != url);
        self.history.insert(0, (url, title));
        self.history.truncate(500);
        self.save()
    }
    fn remember(&mut self, urls: Vec<String>) -> io::Result<()> {
        self.session = urls.into_iter().filter(|s| allowed(s)).collect();
        self.save()
    }
    fn clear_history(&mut self) -> io::Result<()> {
        self.history.clear();
        self.session.clear();
        self.save()
    }
}

#[test]
fn roundtrip() {
    let path = std::env::temp_dir().join(format!("chrust-{}.json", std::process::id()));
    let mut p = Profile {
        path: Some(path.clone()),
        ..Default::default()
    };
    let s = "https://example.org/";
    p.toggle(s.into(), "Заголовок".into()).unwrap();
    for _ in 0..2 {
        p.visit(s.into(), "".into()).unwrap();
    }
    p.remember(vec![s.into(), "file:///etc".into()]).unwrap();
    let mut q = Profile::open(Some(path.clone())).unwrap();
    assert!(q.marked(s));
    assert_eq!(q.history.len(), 1);
    assert_eq!(q.session, [s]);
    q.toggle(s.into(), "".into()).unwrap();
    q.clear_history().unwrap();
    let q = Profile::open(Some(path.clone())).unwrap();
    assert!(q.history.is_empty() && q.session.is_empty() && !q.marked(s));
    fs::remove_file(path).unwrap();
}
#[test]
fn private() {
    let mut p = Profile::open(None).unwrap();
    p.visit("https://example.org/".into(), "".into()).unwrap();
    assert!(p.history.is_empty());
}

/// Import only the two known profile files, once. Never modify the source
/// directory or overwrite a profile created by a newer installation.
#[pyfunction]
pub fn profile_folder(base: PathBuf, private: bool) -> io::Result<PathBuf> {
    let dest = base.join("chrust");
    let source = base.join("iskra");
    let marker = dest.join(".profile-v1");
    if private || marker.exists() || !source.is_dir() {
        return Ok(dest);
    }
    fs::create_dir_all(&dest)?;
    for name in ["profile.json", "network.ini"] {
        let old = source.join(name);
        let new = dest.join(name);
        if new.exists() || !old.is_file() || old.is_symlink() {
            continue;
        }
        let temp = dest.join(format!(".import-{}-{name}", std::process::id()));
        let mut input = fs::File::open(old)?;
        let mut output = fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(&temp)?;
        let result = (|| -> io::Result<()> {
            io::copy(&mut input, &mut output)?;
            output.sync_all()?;
            drop(output);
            if !new.exists() {
                fs::rename(&temp, &new)?;
            }
            Ok(())
        })();
        let _ = fs::remove_file(temp);
        result?;
    }
    fs::write(marker, b"1")?;
    Ok(dest)
}
