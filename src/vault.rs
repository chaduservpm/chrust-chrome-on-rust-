//! Windows account-bound storage, compatible with the original DPAPI blobs.
//! No machine-wide key and no plaintext fallback.
use pyo3::{prelude::*, types::PyBytes};
#[cfg(windows)]
pub(crate) mod dpapi {
    use std::{
        ffi::c_void,
        io,
        ptr::{null, null_mut},
    };
    #[repr(C)]
    struct Blob {
        len: u32,
        ptr: *mut u8,
    }
    #[link(name = "crypt32")]
    unsafe extern "system" {
        fn CryptProtectData(
            input: *const Blob,
            description: *const u16,
            entropy: *const Blob,
            reserved: *mut c_void,
            prompt: *mut c_void,
            flags: u32,
            out: *mut Blob,
        ) -> i32;
        fn CryptUnprotectData(
            input: *const Blob,
            description: *mut *mut u16,
            entropy: *const Blob,
            reserved: *mut c_void,
            prompt: *mut c_void,
            flags: u32,
            out: *mut Blob,
        ) -> i32;
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn LocalFree(ptr: *mut c_void) -> *mut c_void;
    }
    struct Output(Blob);
    impl Drop for Output {
        fn drop(&mut self) {
            if !self.0.ptr.is_null() {
                // The Windows API owns the allocator for the output buffer.
                unsafe {
                    LocalFree(self.0.ptr.cast());
                }
            }
        }
    }
    pub fn transform(input: &[u8], decrypt: bool) -> io::Result<Vec<u8>> {
        let source = Blob {
            len: input
                .len()
                .try_into()
                .map_err(|_| io::ErrorKind::InvalidInput)?,
            ptr: input.as_ptr().cast_mut(),
        };
        let mut result = Output(Blob {
            len: 0,
            ptr: null_mut(),
        });
        const UI_FORBIDDEN: u32 = 1;
        // The input is borrowed for this synchronous call only. Both functions
        // read it and allocate a fresh output. No optional parameters are used.
        let ok = unsafe {
            if decrypt {
                CryptUnprotectData(
                    &source,
                    null_mut(),
                    null(),
                    null_mut(),
                    null_mut(),
                    UI_FORBIDDEN,
                    &mut result.0,
                )
            } else {
                CryptProtectData(
                    &source,
                    null(),
                    null(),
                    null_mut(),
                    null_mut(),
                    UI_FORBIDDEN,
                    &mut result.0,
                )
            }
        };
        if ok == 0 {
            return Err(io::Error::last_os_error());
        }
        if result.0.len == 0 {
            return Ok(Vec::new());
        }
        if result.0.ptr.is_null() {
            return Err(io::ErrorKind::InvalidData.into());
        }
        // Copy before Output releases the Windows allocation.
        Ok(unsafe { std::slice::from_raw_parts(result.0.ptr, result.0.len as usize) }.to_vec())
    }
    #[test]
    fn roundtrip() {
        let text = b"test data";
        let sealed = transform(text, false).unwrap();
        assert_ne!(sealed, text);
        assert_eq!(transform(&sealed, true).unwrap(), text);
    }
}
#[pyfunction(signature=(data,decode=false))]
pub fn protect<'py>(py: Python<'py>, data: &[u8], decode: bool) -> PyResult<Bound<'py, PyBytes>> {
    #[cfg(windows)]
    {
        Ok(PyBytes::new(py, &dpapi::transform(data, decode)?))
    }
    #[cfg(not(windows))]
    {
        let _ = (py, data, decode);
        Err(pyo3::exceptions::PyOSError::new_err(
            "Windows DPAPI required",
        ))
    }
}
