use crate::consent::Consent;
use crate::password_csv as csv;
use pyo3::{exceptions::PyValueError, prelude::*};
use serde::{Deserialize, Serialize};
use std::{
    collections::HashMap,
    fs,
    io::Write,
    path::{Path, PathBuf},
};
use url::Url;

#[derive(Serialize, Deserialize, PartialEq, Eq, Clone)]
pub struct Login {
    pub name: String,
    pub url: String,
    pub username: String,
    pub password: String,
    pub note: String,
    #[serde(default)]
    pub tags: String,
}
type Identity = (String, String);

fn origin(value: &str) -> Result<String, &'static str> {
    if value.len() > 8192
        || value.contains('\\')
        || value.chars().any(|c| c.is_control() || c.is_whitespace())
    {
        return Err("url");
    }
    let parsed = Url::parse(value).map_err(|_| "url")?;
    if !matches!(parsed.scheme(), "http" | "https")
        || !parsed.has_host()
        || !parsed.username().is_empty()
        || parsed.password().is_some()
        || !value
            .to_ascii_lowercase()
            .starts_with(&format!("{}://", parsed.scheme()))
    {
        return Err("url");
    }
    Ok(parsed.origin().ascii_serialization())
}
impl Login {
    pub fn identity(&self) -> Result<Identity, &'static str> {
        if self.password.is_empty() {
            return Err("password");
        }
        for value in [
            &self.name,
            &self.url,
            &self.username,
            &self.password,
            &self.note,
            &self.tags,
        ] {
            if value.len() > 65536 {
                return Err("length");
            }
            if value
                .chars()
                .any(|c| c.is_control() && !matches!(c, '\n' | '\r' | '\t'))
            {
                return Err("control");
            }
        }
        if self
            .username
            .chars()
            .chain(self.name.chars())
            .any(|c| c.is_control() || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}'))
        {
            return Err("control");
        }
        Ok((origin(&self.url)?, self.username.clone()))
    }
}

fn error(code: &str) -> PyErr {
    PyValueError::new_err(format!("0:{code}"))
}
#[cfg(windows)]
fn crypt(data: &[u8], decrypt: bool) -> PyResult<Vec<u8>> {
    crate::vault::dpapi::transform(data, decrypt).map_err(|_| error("vault"))
}
#[cfg(not(windows))]
fn crypt(_: &[u8], _: bool) -> PyResult<Vec<u8>> {
    Err(error("platform"))
}

fn snapshot(path: &Path) -> PyResult<Vec<u8>> {
    match fs::symlink_metadata(path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Vec::new()),
        Ok(meta) if meta.is_file() && meta.len() > 0 && meta.len() < 64 * 1024 * 1024 => {
            fs::read(path).map_err(|_| error("vault"))
        }
        _ => Err(error("vault")),
    }
}

#[pyclass]
pub struct PasswordBook {
    path: PathBuf,
    original: Vec<u8>,
    records: Vec<Login>,
    pending: Vec<Login>,
}
impl PasswordBook {
    fn stage(&mut self, items: Vec<Login>) -> PyResult<(usize, usize, usize)> {
        let mut positions = HashMap::new();
        for (i, item) in self.records.iter().enumerate() {
            positions.insert(item.identity().map_err(error)?, i);
        }
        let (mut added, mut changed, mut skipped) = (0, 0, 0);
        for item in &items {
            match positions.get(&item.identity().map_err(error)?) {
                None => added += 1,
                Some(i) if self.records[*i] == *item => skipped += 1,
                _ => changed += 1,
            }
        }
        if added + self.records.len() > csv::MAX_ROWS {
            return Err(error("limit"));
        }
        self.pending = items;
        Ok((added, changed, skipped))
    }
    fn save(&mut self, next: Vec<Login>) -> PyResult<()> {
        csv::encode(&next).map_err(PyValueError::new_err)?;
        let plain = serde_json::to_vec(&next).map_err(|_| error("vault"))?;
        let encrypted = crypt(&plain, false)?;
        fs::create_dir_all(self.path.parent().unwrap()).map_err(|_| error("write"))?;
        let temp = self.path.with_extension("tmp");
        let mut out = fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(&temp)
            .map_err(|_| error("write"))?;
        let result = (|| -> PyResult<()> {
            if snapshot(&self.path)? != self.original {
                return Err(error("changed"));
            }
            out.write_all(&encrypted)
                .and_then(|_| out.sync_all())
                .map_err(|_| error("write"))?;
            drop(out);
            fs::rename(&temp, &self.path).map_err(|_| error("write"))?;
            Ok(())
        })();
        if result.is_err() {
            let _ = fs::remove_file(temp);
        }
        result?;
        self.original = encrypted;
        self.records = next;
        Ok(())
    }
}
#[pymethods]
impl PasswordBook {
    #[new]
    fn new(folder: PathBuf) -> PyResult<Self> {
        let path = folder.join("passwords.dpapi");
        let original = snapshot(&path)?;
        let records: Vec<Login> = if original.is_empty() {
            Vec::new()
        } else {
            serde_json::from_slice(&crypt(&original, true)?).map_err(|_| error("vault"))?
        };
        for item in &records {
            item.identity().map_err(error)?;
        }
        Ok(Self {
            path,
            original,
            records,
            pending: Vec::new(),
        })
    }
    #[staticmethod]
    fn current_origin(url: &str) -> String {
        origin(url).unwrap_or_default()
    }

    fn reveal_password(&self, index: usize, mut proof: PyRefMut<'_, Consent>) -> PyResult<String> {
        proof.consume("view")?;
        let login = self.records.get(index).ok_or_else(|| error("changed"))?;
        Ok(login.password.clone())
    }
    fn suggestions(&self, site: &str, prefix: &str) -> Vec<String> {
        if prefix.is_empty() || !site.starts_with("https://") {
            return Vec::new();
        }
        let key = prefix.to_lowercase();
        let mut names = self
            .records
            .iter()
            .filter(|entry| {
                entry.username.to_lowercase().starts_with(&key)
                    && origin(&entry.url).as_deref() == Ok(site)
            })
            .map(|entry| entry.username.clone())
            .collect::<Vec<_>>();
        names.sort_by_key(|user| (user.to_lowercase() != key, user.len()));
        names.truncate(4);
        names
    }
    fn entries(&self) -> PyResult<Vec<(usize, String, String, String)>> {
        self.records
            .iter()
            .enumerate()
            .map(|(i, r)| {
                Ok((
                    i,
                    origin(&r.url).map_err(error)?,
                    r.username.clone(),
                    format!("{} {}", r.name, r.tags),
                ))
            })
            .collect()
    }
    fn stage_csv(&mut self, path: PathBuf) -> PyResult<(usize, usize, usize)> {
        self.pending.clear();
        let data = csv::read(&path).map_err(PyValueError::new_err)?;
        self.stage(data)
    }
    fn stage_login(
        &mut self,
        url: String,
        username: String,
        password: String,
    ) -> PyResult<(usize, usize, usize)> {
        self.pending.clear();
        let key = origin(&url).map_err(error)?;
        let mut item = Login {
            name: key.clone(),
            url: key,
            username,
            password,
            note: String::new(),
            tags: String::new(),
        };
        let id = item.identity().map_err(error)?;
        if let Some(old) = self
            .records
            .iter()
            .find(|r| r.identity().ok().as_ref() == Some(&id))
        {
            item.name = old.name.clone();
            item.note = old.note.clone();
            item.tags = old.tags.clone();
            item.url = old.url.clone();
        }
        self.stage(vec![item])
    }
    fn cancel(&mut self) {
        self.pending.clear();
    }
    fn commit(&mut self, replace: bool, proof: Option<PyRefMut<'_, Consent>>) -> PyResult<()> {
        if replace {
            proof
                .ok_or_else(|| error("verification"))?
                .consume("replace")?;
        }
        if self.pending.is_empty() {
            return Ok(());
        }
        let mut next = self.records.clone();
        let mut positions = HashMap::new();
        for (i, r) in next.iter().enumerate() {
            positions.insert(r.identity().map_err(error)?, i);
        }
        for item in std::mem::take(&mut self.pending) {
            if let Some(i) = positions.get(&item.identity().map_err(error)?) {
                if replace {
                    next[*i] = item;
                }
            } else {
                next.push(item);
            }
        }
        if next != self.records {
            self.save(next)?;
        }
        Ok(())
    }
    fn remove(&mut self, index: usize, mut proof: PyRefMut<'_, Consent>) -> PyResult<()> {
        proof.consume("delete")?;
        if index >= self.records.len() {
            return Err(error("changed"));
        }
        let mut next = self.records.clone();
        next.remove(index);
        self.save(next)
    }
    fn export_csv(&self, path: PathBuf, mut proof: PyRefMut<'_, Consent>) -> PyResult<()> {
        proof.consume("export")?;
        csv::require_csv(&path).map_err(PyValueError::new_err)?;
        if self.records.is_empty() {
            return Err(error("empty"));
        }
        let bytes = csv::encode(&self.records).map_err(PyValueError::new_err)?;
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&path)
            .map_err(|_| error("newfile"))?;
        if file
            .write_all(&bytes)
            .and_then(|_| file.sync_all())
            .is_err()
        {
            drop(file);
            let _ = fs::remove_file(path);
            return Err(error("write"));
        }
        Ok(())
    }
    #[pyo3(signature=(index,current,proof,prefix=None))]
    fn fill_script(
        &self,
        index: usize,
        current: &str,
        mut proof: PyRefMut<'_, Consent>,
        prefix: Option<String>,
    ) -> PyResult<String> {
        proof.consume("fill")?;
        let item = self.records.get(index).ok_or_else(|| error("changed"))?;
        let site = origin(current).map_err(error)?;
        if !site.starts_with("https://") || origin(&item.url).map_err(error)? != site {
            return Err(error("site"));
        }
        if item.password.contains(['\n', '\r']) {
            return Err(error("field"));
        }
        if let Some(part) = prefix.as_ref() {
            if part.is_empty()
                || !item
                    .username
                    .to_lowercase()
                    .starts_with(&part.to_lowercase())
            {
                return Err(error("site"));
            }
        }
        let args = serde_json::to_string(&(&site, &item.username, &item.password, prefix))
            .map_err(|_| error("vault"))?;
        Ok(format!("({})({args})", include_str!("fill.js")))
    }
}
