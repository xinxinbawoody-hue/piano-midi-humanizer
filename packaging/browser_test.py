"""Open the running app in WebKit (Safari's engine), load the sample song and play it."""

import subprocess
import sys
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

PORT = 8791
URL = f"http://127.0.0.1:{PORT}"

proc = subprocess.Popen([str(Path(sys.argv[1]).resolve()), "--no-browser", "--port", str(PORT)])
try:
    for _ in range(60):
        try:
            requests.get(f"{URL}/api/health", timeout=2)
            break
        except requests.RequestException:
            time.sleep(1)
    with sync_playwright() as p:
        browser = p.webkit.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        page.click("#btnLoadSample")
        page.wait_for_selector("#btnPlayHumanized:enabled")
        page.click("#btnPlayHumanized")
        page.wait_for_selector("#btnPause:enabled")
        page.wait_for_timeout(2000)
        page.click("#btnStop")
        assert not errors, errors
        browser.close()
    print("Sample loads and plays in WebKit")
finally:
    proc.terminate()
