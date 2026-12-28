//! System verification only. No Windows credential is passed to the browser.
use pyo3::{exceptions::PyValueError, prelude::*};
#[cfg(windows)]
use windows::{
    Security::Credentials::UI::{UserConsentVerificationResult as ResultCode, UserConsentVerifier},
    Win32::{
        Foundation::HWND,
        System::WinRT::{
            IUserConsentVerifierInterop, RO_INIT_SINGLETHREADED, RoInitialize, RoUninitialize,
        },
    },
    core::{HSTRING, factory},
};
#[cfg(windows)]
use windows_future::{AsyncStatus, IAsyncOperation};

fn denied() -> PyErr {
    PyValueError::new_err("0:verification")
}

#[cfg(windows)]
struct Apartment;
#[cfg(windows)]
impl Drop for Apartment {
    fn drop(&mut self) {
        unsafe { RoUninitialize() }
    }
}

/// Bound to one action. No reusable unlocked session.
#[pyclass(unsendable)]
pub struct Consent {
    purpose: String,
    #[cfg(windows)]
    operation: Option<IAsyncOperation<ResultCode>>,
    #[cfg(windows)]
    _apartment: Apartment,
}
#[cfg(windows)]
impl Drop for Consent {
    fn drop(&mut self) {
        if let Some(op) = self.operation.take() {
            let _ = op.Cancel();
        }
    }
}
#[pymethods]
impl Consent {
    #[new]
    fn new(hwnd: usize, purpose: String, en: bool) -> PyResult<Self> {
        #[cfg(not(windows))]
        {
            let _ = (hwnd, purpose, en);
            Err(denied())
        }
        #[cfg(windows)]
        {
            if hwnd == 0 {
                return Err(denied());
            }
            let (ru, eng) = match purpose.as_str() {
                "view" => ("Показать сохранённый пароль", "Show saved password"),
                "fill" => ("Заполнить форму входа", "Fill login form"),
                "export" => (
                    "Экспортировать все пароли без шифрования",
                    "Export all passwords in plain text",
                ),
                "delete" => ("Удалить пароль", "Delete password"),
                "replace" => ("Заменить сохранённые пароли", "Replace saved passwords"),
                _ => return Err(denied()),
            };
            let message = HSTRING::from(format!("chrust · {}", if en { eng } else { ru }));
            unsafe { RoInitialize(RO_INIT_SINGLETHREADED) }.map_err(|_| denied())?;
            let apartment = Apartment;
            let interop = factory::<UserConsentVerifier, IUserConsentVerifierInterop>()
                .map_err(|_| denied())?;
            let operation = unsafe {
                interop.RequestVerificationForWindowAsync::<IAsyncOperation<ResultCode>>(
                    HWND(hwnd as *mut _),
                    &message,
                )
            }
            .map_err(|_| denied())?;
            Ok(Self {
                purpose,
                operation: Some(operation),
                _apartment: apartment,
            })
        }
    }
    fn pending(&self) -> PyResult<bool> {
        #[cfg(windows)]
        {
            let op = self.operation.as_ref().ok_or_else(denied)?;
            return Ok(op.Status().map_err(|_| denied())? == AsyncStatus::Started);
        }
        #[cfg(not(windows))]
        Err(denied())
    }
}
impl Consent {
    pub fn consume(&mut self, expected: &str) -> PyResult<()> {
        if self.purpose != expected {
            return Err(denied());
        }
        #[cfg(windows)]
        {
            let op = self.operation.take().ok_or_else(denied)?;
            if op.Status().ok() == Some(AsyncStatus::Completed)
                && op.GetResults().ok() == Some(ResultCode::Verified)
            {
                return Ok(());
            }
        }
        Err(denied())
    }
}
