//! Strict UTF-8 CSV for the password interchange format. Never include a
//! field value in diagnostics: an invalid field might itself be a password.
use crate::passwords::Login;
use std::collections::HashMap;
use std::io::Read;
use std::path::Path;
pub const LIMIT: usize = 8 * 1024 * 1024;
pub const MAX_ROWS: usize = 10000;

#[derive(Clone, Copy)]
enum State {
    Start,
    Field,
    Quoted,
    End,
}

fn parse(input: &str, separator: char) -> Result<Vec<Vec<String>>, String> {
    let mut rows = Vec::new();
    let mut row = Vec::new();
    let mut field = String::new();
    let mut state = State::Start;
    let mut chars = input.chars().peekable();
    while let Some(c) = chars.next() {
        let n = rows.len() + 1;
        if c == '\0' || (c.is_control() && !matches!(c, '\t' | '\r' | '\n')) {
            return Err(format!("{n}:control"));
        }
        if matches!(state, State::Quoted) {
            if c == '"' {
                state = State::End
            } else {
                field.push(c)
            }
        } else if c == separator || matches!(c, '\r' | '\n') {
            row.push(std::mem::take(&mut field));
            if row.len() > 16 {
                return Err(format!("{n}:columns"));
            }
            if c != separator {
                if c == '\r' && chars.peek() == Some(&'\n') {
                    chars.next();
                }
                rows.push(std::mem::take(&mut row));
                if rows.len() > MAX_ROWS + 1 {
                    return Err(format!("{n}:limit"));
                }
            }
            state = State::Start;
        } else {
            match (state, c) {
                (State::Start, '"') => state = State::Quoted,
                (State::End, '"') => {
                    field.push('"');
                    state = State::Quoted
                }
                (State::End, _) | (State::Field, '"') => return Err(format!("{n}:quotes")),
                _ => {
                    field.push(c);
                    state = State::Field
                }
            }
        }
        if field.len() > 65536 {
            return Err(format!("{n}:length"));
        }
    }
    if matches!(state, State::Quoted) {
        return Err(format!("{}:quotes", rows.len() + 1));
    }
    if !row.is_empty() || !matches!(state, State::Start) {
        row.push(field);
        rows.push(row);
    }
    if rows.len() < 2 {
        return Err("1:empty".into());
    }
    if rows.len() > MAX_ROWS + 1 {
        return Err("0:limit".into());
    }
    Ok(rows)
}

pub fn require_csv(path: &Path) -> Result<(), String> {
    if path
        .extension()
        .and_then(|v| v.to_str())
        .is_some_and(|v| v.eq_ignore_ascii_case("csv"))
    {
        Ok(())
    } else {
        Err("0:extension".into())
    }
}
pub fn read(path: &Path) -> Result<Vec<Login>, String> {
    require_csv(path)?;
    if !path.is_file() {
        return Err("0:read".into());
    }
    let file = std::fs::File::open(path).map_err(|_| "0:read")?;
    let mut bytes = Vec::new();
    file.take(LIMIT as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "0:read")?;
    if bytes.len() > LIMIT {
        return Err("0:limit".into());
    }
    let input = std::str::from_utf8(&bytes)
        .map_err(|_| "0:utf8")?
        .trim_start_matches('\u{feff}');
    decode(input)
}

fn decode(input: &str) -> Result<Vec<Login>, String> {
    let first = input.lines().next().unwrap_or("");
    let sep = if first.contains(';') && !first.contains(',') {
        ';'
    } else {
        ','
    };
    let rows = parse(input, sep)?;
    let mut fields = HashMap::new();
    for (i, column) in rows[0].iter().enumerate() {
        let key = column.trim().to_ascii_lowercase();
        let key = match key.as_str() {
            "name" | "url" | "username" | "password" | "tags" | "note" => key.as_str(),
            "comment" | "notes" => "note",
            _ => return Err("1:headers".into()),
        };
        if fields.insert(key.to_owned(), i).is_some() {
            return Err("1:headers".into());
        }
    }
    for key in ["url", "username", "password"] {
        if !fields.contains_key(key) {
            return Err("1:headers".into());
        }
    }
    let mut result: Vec<Login> = Vec::new();
    let mut unique = HashMap::new();
    for (i, row) in rows.into_iter().enumerate().skip(1) {
        let n = i + 1;
        if row.len() != fields.len() {
            return Err(format!("{n}:columns"));
        }
        let get = |key: &str| fields.get(key).map(|p| row[*p].clone()).unwrap_or_default();
        let item = Login {
            name: get("name"),
            url: get("url"),
            username: get("username"),
            password: get("password"),
            note: get("note"),
            tags: get("tags"),
        };
        let identity = item.identity().map_err(|reason| format!("{n}:{reason}"))?;
        if let Some(&j) = unique.get(&identity) {
            if result[j] != item {
                return Err(format!("{n}:duplicate"));
            }
        } else {
            unique.insert(identity, result.len());
            result.push(item);
        }
    }
    Ok(result)
}
pub fn encode(items: &[Login]) -> Result<Vec<u8>, String> {
    let mut csv = String::from("url,username,password,comment,tags\r\n");
    for item in items {
        for (i, value) in [
            &item.url,
            &item.username,
            &item.password,
            &item.note,
            &item.tags,
        ]
        .into_iter()
        .enumerate()
        {
            if i > 0 {
                csv.push(',')
            }
            csv.push('"');
            csv.push_str(&value.replace('"', "\"\""));
            csv.push('"');
        }
        csv.push_str("\r\n");
        if csv.len() > LIMIT {
            return Err("0:limit".into());
        }
    }
    Ok(csv.into_bytes())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn csv_roundtrip() {
        let text = "name,url,username,password,note\r\nСайт,https://example.org/login,имя,\"p,\"\"a\",\"multi\nline\"\r\n";
        let a = decode(text).unwrap();
        assert_eq!(a[0].password, "p,\"a");
        let bytes = encode(&a).unwrap();
        assert!(
            decode(std::str::from_utf8(&bytes).unwrap()).unwrap()
                == vec![Login {
                    name: String::new(),
                    ..a[0].clone()
                }]
        );
        assert!(decode("url;username;password\nhttps://example.org;;test").is_ok());
    }
    #[test]
    fn csv_errors() {
        for value in [
            "url,username,password\n",
            "url,username,password\nhttps://a.com,u,",
            "url,username,password\nhttps://a.com,u,\"x",
            "url,username,password\nhttps://a.com,u,x,y",
            "url,username,password\njavascript:x,u,v",
            "url,username,password\nhttps://a.com,u,v\nhttps://a.com,u,w",
            "url,username,password,password\nhttps://a.com,u,w,w",
        ] {
            assert!(decode(value).is_err());
        }
    }
}
