"""Start a dedicated installed Chrome profile for manual sign-in."""

import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


class ChromeLoginError(RuntimeError):
    pass


def installed_chrome():
    windows = [Path(directory) / "Google/Chrome/Application/chrome.exe"
               for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
               if (directory := os.environ.get(key))]
    paths = [*windows, Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")]
    return next((str(path) for path in paths if path.is_file()), None) or shutil.which("google-chrome") or shutil.which("chrome")


def debug_endpoint(profile):
    try:
        port, path, *_ = (profile / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return None
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 0 < int(port) <= 65535:
        return None
    if not re.fullmatch(r"/devtools/browser/[0-9a-f-]+", path, re.I):
        return None
    return f"ws://127.0.0.1:{port}{path}"


@contextmanager
def open_chrome_for_login(profile, url):
    chrome = installed_chrome()
    if not chrome:
        raise ChromeLoginError("Google Chrome could not be found.")
    previous = debug_endpoint(profile)
    try:
        process = subprocess.Popen([
            chrome, f"--user-data-dir={profile}", "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check", url,
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise ChromeLoginError("Google Chrome could not be started.") from error
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and process.poll() is None:
            endpoint = debug_endpoint(profile)
            if endpoint and endpoint != previous:
                yield endpoint
                return
            time.sleep(0.2)
        raise ChromeLoginError("Chrome did not start. Close any window already using this login profile and try again.")
    finally:
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
