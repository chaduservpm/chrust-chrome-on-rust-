//! Keep VLESS credentials out of the Qt model. Only the selected outbound is
//! serialized, and the short-lived configuration goes straight to Xray's stdin.
use percent_encoding::percent_decode_str;
use pyo3::{
    exceptions::{PyRuntimeError, PyValueError},
    prelude::*,
};
use serde_json::{Value, json};
use std::{
    collections::{HashMap, HashSet},
    io::{self, Write},
    net::{SocketAddr, TcpListener, TcpStream, ToSocketAddrs},
    process::{Child, Command, Stdio},
    time::{Duration, Instant},
};
use url::Url;

#[derive(Clone, PartialEq, Eq, Hash, Debug)]
enum Transport {
    Tcp,
    Grpc {
        service: String,
        multi: bool,
    },
    Xhttp {
        host: String,
        path: String,
        mode: String,
    },
}
type Query = HashMap<String, String>;
fn field(q: &Query, k: &str, fallback: &str) -> String {
    q.get(k)
        .filter(|s| !s.is_empty())
        .cloned()
        .unwrap_or_else(|| fallback.to_owned())
}
impl Transport {
    fn parse(q: &Query) -> Option<Self> {
        match q.get("type").map(String::as_str).unwrap_or("tcp") {
            "tcp" | "raw" => Some(Self::Tcp),
            "grpc" => Some(Self::Grpc {
                service: field(q, "serviceName", ""),
                multi: q.get("mode").is_some_and(|s| s == "multi"),
            }),
            "xhttp" => Some(Self::Xhttp {
                host: field(q, "host", ""),
                path: field(q, "path", "/"),
                mode: field(q, "mode", "auto"),
            }),
            _ => None,
        }
    }
    fn name(&self) -> &'static str {
        match self {
            Self::Tcp => "TCP",
            Self::Grpc { .. } => "gRPC",
            Self::Xhttp { .. } => "XHTTP",
        }
    }
    fn write_to(&self, stream: &mut Value) {
        stream["network"] = self.name().to_ascii_lowercase().into();
        match self {
            Self::Tcp => {}
            Self::Grpc { service, multi } => {
                stream["grpcSettings"] = json!({"serviceName":service,"multiMode":multi})
            }
            Self::Xhttp { host, path, mode } => {
                stream["xhttpSettings"] = json!({"host":host,"path":path,"mode":mode})
            }
        }
    }
}
fn canonical_id(input: &str) -> Option<String> {
    let uuid = input.strip_prefix("urn:uuid:").unwrap_or(input);
    let hex = uuid.replace('-', "");
    if hex.len() != 32 || !hex.bytes().all(|c| c.is_ascii_hexdigit()) {
        return None;
    }
    Some(
        format!(
            "{}-{}-{}-{}-{}",
            &hex[..8],
            &hex[8..12],
            &hex[12..16],
            &hex[16..20],
            &hex[20..]
        )
        .to_ascii_lowercase(),
    )
}

#[derive(Hash, Eq, PartialEq)]
struct Endpoint {
    address: String,
    port: u16,
    id: String,
    flow: String,
    transport: Transport,
    server_name: String,
    fingerprint: String,
    reality_key: String,
    short_id: String,
}
impl Endpoint {
    fn parse(line: &str) -> Option<(String, Self)> {
        if line.len() > 8192 || !line.starts_with("vless://") {
            return None;
        }
        let u = Url::parse(line).ok()?;
        if u.password().is_some() {
            return None;
        }
        let address = u.host_str()?.trim_matches(['[', ']']).to_owned();
        let port = u.port().filter(|v| *v != 0)?;
        let id = canonical_id(u.username())?;
        let q: Query = u.query_pairs().into_owned().collect();
        if q.get("security")? != "reality" {
            return None;
        }
        let transport = Transport::parse(&q)?;
        let label = percent_decode_str(u.fragment().unwrap_or(""))
            .decode_utf8_lossy()
            .chars()
            .filter(|c| !c.is_control() && !matches!(*c, '<' | '>' | '\u{202e}'))
            .take(72)
            .collect::<String>();
        let label = if label.trim().is_empty() {
            address.clone()
        } else {
            label
        };
        let reality_key = q.get("pbk").filter(|s| !s.is_empty())?.clone();
        let server_name = q.get("sni").filter(|s| !s.is_empty())?.clone();
        Some((
            label,
            Self {
                address,
                port,
                id,
                transport,
                flow: field(&q, "flow", ""),
                server_name,
                fingerprint: field(&q, "fp", "chrome"),
                reality_key,
                short_id: field(&q, "sid", ""),
            },
        ))
    }
    fn config(&self, port: u16) -> Value {
        let mut stream = json!({"security":"reality","realitySettings":{
            "serverName":self.server_name,"fingerprint":self.fingerprint,
            "publicKey":self.reality_key,"shortId":self.short_id
        }});
        self.transport.write_to(&mut stream);
        json!({
            "log":{"loglevel":"none"},
            "inbounds":[{"listen":"127.0.0.1","port":port,"protocol":"socks","settings":{"udp":false}}],
            "outbounds":[{"protocol":"vless","settings":{
                "address":self.address,"port":self.port,"id":self.id,"encryption":"none","flow":self.flow
            },"streamSettings":stream}]
        })
    }
}
#[pyclass]
pub struct Servers(Vec<(String, Endpoint)>);
impl Servers {
    fn parse(data: &str) -> Self {
        let mut rows = Vec::new();
        let mut seen = HashSet::new();
        for line in data.trim_start_matches('\u{feff}').lines().take(512) {
            if let Some((title, e)) = Endpoint::parse(line.trim()) {
                let index = (
                    e.address.clone(),
                    e.port,
                    e.transport.clone(),
                    e.server_name.clone(),
                );
                if seen.insert(index) {
                    rows.push((title, e))
                }
            }
        }
        Self(rows)
    }
}
#[pymethods]
impl Servers {
    #[new]
    fn new(data: &str) -> PyResult<Self> {
        let result = Self::parse(data);
        if result.0.is_empty() {
            return Err(PyValueError::new_err("No compatible Reality servers"));
        }
        Ok(result)
    }
    fn __len__(&self) -> usize {
        self.0.len()
    }
    fn labels(&self) -> Vec<(String, &'static str)> {
        self.0
            .iter()
            .map(|(name, e)| {
                let protocol = e.transport.name();
                let title = name
                    .trim_end_matches(protocol)
                    .trim_end_matches([' ', '·', '-', '|']);
                (
                    if title.is_empty() {
                        name.clone()
                    } else {
                        title.to_owned()
                    },
                    protocol,
                )
            })
            .collect()
    }
    /// One TCP handshake to the selected endpoint. DNS lookup is excluded
    /// from the reported latency. Never send credentials during a ping.
    fn ping(&self, py: Python<'_>, index: usize) -> PyResult<Option<u64>> {
        let (_, endpoint) = self
            .0
            .get(index)
            .ok_or_else(|| PyValueError::new_err("Select a server"))?;
        let host = endpoint.address.clone();
        let port = endpoint.port;
        Ok(py.allow_threads(move || {
            let addresses = (host.as_str(), port).to_socket_addrs().ok()?;
            let deadline = Instant::now() + Duration::from_secs(5);
            for address in addresses.take(6) {
                let remaining = deadline.checked_duration_since(Instant::now())?;
                let start = Instant::now();
                if TcpStream::connect_timeout(&address, remaining.min(Duration::from_secs(2)))
                    .is_ok()
                {
                    return Some((start.elapsed().as_millis() as u64).max(1));
                }
            }
            None
        }))
    }
    fn start(&self, py: Python<'_>, index: usize) -> PyResult<(Tunnel, u16)> {
        let (_, endpoint) = self
            .0
            .get(index)
            .ok_or_else(|| PyValueError::new_err("Select a server"))?;
        py.allow_threads(|| Tunnel::start(endpoint))
            .map_err(|_| PyRuntimeError::new_err("Xray failed to start"))
    }
}
#[pyclass]
pub struct Tunnel(Child);
impl Drop for Tunnel {
    fn drop(&mut self) {
        if let Ok(None) = self.0.try_wait() {
            let _ = self.0.kill();
        }
        let _ = self.0.wait();
    }
}
impl Tunnel {
    fn start(endpoint: &Endpoint) -> io::Result<(Self, u16)> {
        let bind = TcpListener::bind(("127.0.0.1", 0))?;
        let address: SocketAddr = bind.local_addr()?;
        let path = std::env::current_dir()?.join(if cfg!(windows) { "xray.exe" } else { "xray" });
        let mut cmd = Command::new(path);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        cmd.args(["run", "-c", "stdin:"])
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let config = endpoint.config(address.port());
        let mut child = Self(cmd.spawn()?);
        let mut input = child
            .0
            .stdin
            .take()
            .ok_or_else(|| io::Error::other("stdin unavailable"))?;
        drop(bind);
        serde_json::to_writer(&mut input, &config)?;
        input.flush()?;
        drop(input);
        let started = Instant::now();
        while started.elapsed() < Duration::from_secs(2) {
            if child.0.try_wait()?.is_some() {
                break;
            }
            if TcpStream::connect_timeout(&address, Duration::from_millis(40)).is_ok() {
                return Ok((child, address.port()));
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        Err(io::Error::other("listener unavailable"))
    }
}
#[pymethods]
impl Tunnel {
    fn poll(&mut self) -> io::Result<Option<i32>> {
        Ok(self.0.try_wait()?.map(|s| s.code().unwrap_or(-1)))
    }
    fn stop(&mut self) -> io::Result<()> {
        if self.0.try_wait()?.is_none() {
            self.0.kill()?;
        }
        self.0.wait().map(|_| ())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn line(mode: &str) -> String {
        format!(
            "vless://11111111-2222-4333-8444-555555555555@example.org:443?security=reality&type={mode}&sni=example.org&pbk=sample#Test%20City"
        )
    }
    #[test]
    fn never_return_secrets_in_labels() {
        let input = format!("bad\n{}\n{}\n{}", line("tcp"), line("tcp"), line("grpc"));
        let servers = Servers::parse(&input);
        assert_eq!(
            servers.labels(),
            vec![("Test City".into(), "TCP"), ("Test City".into(), "gRPC")]
        );
    }
    #[test]
    fn incompatible_rows_are_ignored() {
        for value in [
            line("unknown"),
            line("tcp").replace("reality", "none"),
            line("tcp").replace(":443", ":0"),
            line("tcp").replace("pbk=", "x="),
        ] {
            assert!(Endpoint::parse(&value).is_none());
        }
    }
    #[test]
    fn transport_settings_stay_local_to_their_protocol() {
        for kind in ["tcp", "xhttp", "grpc"] {
            let (_, e) =
                Endpoint::parse(&line(kind).replace("#Test", "&path=%2Fa&serviceName=video#Test"))
                    .unwrap();
            let value = e.config(12000);
            assert_eq!(value["inbounds"][0]["listen"], "127.0.0.1");
            assert_eq!(value["inbounds"][0]["port"], 12000);
            let out = &value["outbounds"][0];
            assert_eq!(out["settings"]["port"], 443);
            let stream = &out["streamSettings"];
            assert_eq!(stream["network"], kind);
            assert_eq!(stream.get("grpcSettings").is_some(), kind == "grpc");
            assert_eq!(stream.get("xhttpSettings").is_some(), kind == "xhttp");
            if kind == "grpc" {
                assert_eq!(stream["grpcSettings"]["serviceName"], "video");
            }
            if kind == "xhttp" {
                assert_eq!(stream["xhttpSettings"]["path"], "/a");
            }
        }
    }
}
