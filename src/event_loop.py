app.exec()
if os.getenv("CHRUST_TEST") and not passed:
    raise RuntimeError("Browser test failed")
window.tabs.clear()
del window
