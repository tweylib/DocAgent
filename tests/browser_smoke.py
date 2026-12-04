"""Real browser regression: desktop/mobile review, reload, export and errors.

Run: .venv/Scripts/python.exe tests/browser_smoke.py [screenshot-directory]
Uses installed Microsoft Edge headlessly; no browser download or API key needed.
"""
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'work' / 'screenshots'
output.mkdir(parents=True, exist_ok=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
environment = {**os.environ, 'LLM_PROVIDER': 'demo',
               'DOCAGENT_DATABASE': str(ROOT / 'work' / 'browser.sqlite3')}
url = f'http://127.0.0.1:{port}'
process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(port)],
    cwd=ROOT, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
try:
    for _ in range(100):
        try:
            if urlopen(url + '/api/health', timeout=1).status == 200:
                break
        except OSError:
            if process.poll() is not None:
                raise RuntimeError('Test server failed to start.')
            time.sleep(0.1)
    else:
        raise RuntimeError('Test server startup timed out.')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width':1440, 'height':1050}, device_scale_factor=1)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(url + '/review')
        expect(page.locator('#file')).to_be_hidden()
        expect(page.locator('#mode')).to_contain_text('Démo guidée')
        page.locator('#sample').click()
        expect(page.locator('#text')).to_have_value(re.compile('inscription'))
        page.screenshot(path=str(output / 'docagent-editor.png'), full_page=True)
        page.locator('#analyze').click()
        expect(page.locator('.issue')).to_have_count(4)
        page.locator('.issue').first.locator('summary').click()
        expect(page.locator('.issue').first.locator('.evidence')).to_be_visible()
        page.locator('.issue').first.get_by_role('button', name='Accepter').click()
        expect(page.locator('#approved-count')).to_contain_text('1 modification acceptée')
        page.locator('#tab-current').click()
        expect(page.locator('#document')).to_contain_text('Les inscriptions sont ouvertes')
        corrected = page.locator('#document').inner_text()
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(output / 'docagent-review.png'), full_page=True)
        with page.expect_download() as download_info:
            page.locator('#export-txt').click()
        assert Path(download_info.value.path()).read_text(encoding='utf-8') == corrected
        page.reload()
        expect(page.locator('#approved-count')).to_contain_text('1 modification acceptée')
        page.locator('.issue').first.get_by_role('button', name='Annuler la décision').click()
        expect(page.locator('#approved-count')).to_contain_text('0 modification')
        page.locator('#tab-current').click()
        expect(page.locator('#document')).to_contain_text('Les inscription sont ouverte')
        page.locator('#tab-original').click()
        page.locator('mark').first.focus()
        page.keyboard.press('Enter')
        expect(page.locator('.issue.focused')).to_have_count(1)
        page.set_viewport_size({'width':390,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.screenshot(path=str(output / 'docagent-mobile-review.png'), full_page=True)
        page.locator('#edit-source').click()
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(output / 'docagent-mobile-editor.png'), full_page=True)
        page.locator('#text').fill('Un document personnel à examiner.')
        page.locator('#analyze').click()
        expect(page.locator('#alert')).to_contain_text('Démo guidée')
        expect(page.locator('#compose')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        assert not errors, errors
        browser.close()
    print('Browser smoke passed: review, evidence, accept, undo, export, reload, keyboard, mobile and explicit demo errors.')
finally:
    process.terminate()
    process.wait(timeout=10)
