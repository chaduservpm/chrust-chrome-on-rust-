use pyo3::{exceptions::PyRuntimeError, prelude::*};
#[cfg(windows)]
mod native {
    use windows::{
        Win32::{
            Foundation::{GlobalFree, HANDLE, HWND},
            System::{
                DataExchange::*,
                Memory::{GMEM_MOVEABLE, GlobalAlloc, GlobalLock, GlobalUnlock},
            },
        },
        core::{Error, Result, w},
    };
    struct Open;
    impl Drop for Open {
        fn drop(&mut self) {
            unsafe {
                let _ = CloseClipboard();
            }
        }
    }
    // Windows owns each movable block only after SetClipboardData succeeds.
    fn put(format: u32, bytes: &[u8]) -> Result<()> {
        unsafe {
            let block = GlobalAlloc(GMEM_MOVEABLE, bytes.len())?;
            let ptr = GlobalLock(block).cast::<u8>();
            if ptr.is_null() {
                let err = Error::from_thread();
                let _ = GlobalFree(Some(block));
                return Err(err);
            }
            std::ptr::copy_nonoverlapping(bytes.as_ptr(), ptr, bytes.len());
            let _ = GlobalUnlock(block);
            if let Err(e) = SetClipboardData(format, Some(HANDLE(block.0))) {
                let _ = GlobalFree(Some(block));
                return Err(e);
            }
            Ok(())
        }
    }
    pub fn copy(hwnd: usize, value: &str) -> Result<u32> {
        unsafe {
            let private =
                RegisterClipboardFormatW(w!("ExcludeClipboardContentFromMonitorProcessing"));
            if private == 0 {
                return Err(Error::from_thread());
            }
            let data: Vec<u8> = value
                .encode_utf16()
                .chain([0])
                .flat_map(u16::to_le_bytes)
                .collect();
            OpenClipboard(Some(HWND(hwnd as *mut _)))?;
            let _lock = Open;
            EmptyClipboard()?;
            put(private, &1u32.to_le_bytes())?;
            put(13, &data)?; // CF_UNICODETEXT
            let seq = GetClipboardSequenceNumber();
            if seq == 0 {
                EmptyClipboard()?;
                return Err(Error::from_thread());
            }
            Ok(seq)
        }
    }
    pub fn expire(seq: u32) -> bool {
        unsafe {
            if OpenClipboard(None).is_err() {
                return false;
            }
            let _lock = Open;
            // Compare under the same lock as EmptyClipboard, even for identical text.
            seq == 0 || GetClipboardSequenceNumber() != seq || EmptyClipboard().is_ok()
        }
    }
}
#[pyfunction]
pub fn private_copy(hwnd: usize, value: &str) -> PyResult<u32> {
    #[cfg(windows)]
    if hwnd != 0 && !value.is_empty() && !value.contains('\0') {
        if let Ok(seq) = native::copy(hwnd, value) {
            return Ok(seq);
        }
    }
    let _ = (hwnd, value);
    Err(PyRuntimeError::new_err("Clipboard unavailable"))
}
#[pyfunction]
pub fn expire_copy(seq: u32) -> bool {
    #[cfg(windows)]
    {
        native::expire(seq)
    }
    #[cfg(not(windows))]
    {
        let _ = seq;
        true
    }
}
