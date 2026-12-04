"""Museum browser regression. Pass --live to use configured APIs instead of fixtures."""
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
live = '--live' in sys.argv
output = Path(os.environ.get('MUSEUM_SCREENSHOTS', str(ROOT / 'work' / 'museum-screenshots')))
output.mkdir(parents=True, exist_ok=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
environment={**os.environ,'DOCAGENT_DATABASE':str(ROOT/'work'/'museum-live-browser.sqlite3')}
if not live:
    environment['LLM_PROVIDER']='demo'
target='main:app' if live else 'tests.browser_museum_app:app'
process=subprocess.Popen([sys.executable,'-m','uvicorn',target,'--host','127.0.0.1','--port',str(port)],
    cwd=ROOT,env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
try:
    for _ in range(100):
        try:
            if urlopen(url+'/api/health',timeout=1).status==200:break
        except OSError:
            if process.poll() is not None:raise RuntimeError('Browser test server did not start.')
            time.sleep(.1)
    else:raise RuntimeError('Startup timed out.')
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1100},device_scale_factor=1)
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(url)
        expect(page.locator('#archive-year-count')).to_contain_text('8 dans votre période')
        expect(page.locator('#chat-input')).to_be_visible()
        expect(page.locator('#chat-input')).to_be_in_viewport()
        assert page.locator('#assistant').bounding_box()['y'] < page.locator('#explorer').bounding_box()['y']
        if not live:
            page.locator('#chat-input').fill('La Nuit de l’Info existe-t-elle encore en 2046 ?')
            page.locator('#chat-send').click()
            expect(page.locator('.message.assistant')).to_have_count(1)
        page.locator('#period-start').fill('2031')
        page.locator('#period-end').fill('2040')
        page.locator('#apply-period').click()
        expect(page.locator('#archive-year-count')).to_contain_text('4 dans votre période')
        expect(page.locator('.message.assistant')).to_have_count(0)
        expect(page.locator('#chat-context')).to_contain_text('2031–2040')
        page.locator('#period-start').fill('2040')
        page.locator('#period-end').fill('2031')
        page.locator('#apply-period').click()
        expect(page.locator('#period-error')).to_be_visible()
        expect(page.locator('#archive-year-count')).to_contain_text('4 dans votre période')
        page.locator('#period-start').fill('2006')
        page.locator('#period-end').fill('2046')
        page.locator('#apply-period').click()
        expect(page.locator('#archive-year-count')).to_contain_text('8 dans votre période')
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(output/'museum-home.png'),full_page=True)
        page.locator('#year').fill('2006');page.locator('#year').dispatch_event('change')
        expect(page.locator('.exhibit')).to_have_count(0)
        expect(page.locator('#empty-era')).to_be_visible()
        page.locator('#year').fill('2031');page.locator('#year').dispatch_event('change')
        expect(page.locator('#archive-year-count')).to_contain_text('2 dans votre période')
        page.locator('#year').fill('2046');page.locator('#year').dispatch_event('change')
        expect(page.locator('#archive-year-count')).to_contain_text('8 dans votre période')
        page.locator('#archive-year').fill('2046');page.locator('#archive-year').dispatch_event('input')
        page.locator('.exhibit[data-id="nuit-2046"]').click()
        expect(page.locator('#exhibit-title')).to_have_text('La Nuit des possibles')
        page.locator('#hint-button').click();expect(page.locator('#quiz-hint')).to_be_visible()
        page.locator('.choice[data-choice="b"]').click()
        expect(page.locator('#quiz-result')).to_contain_text('Bien vu')
        page.locator('#chat-input').fill('La Nuit de l’Info existe-t-elle encore en 2046 dans notre futur imaginé ? Cite un passage exact.')
        page.locator('#chat-send').click()
        expect(page.locator('.message.assistant')).to_have_count(1,timeout=100000)
        expect(page.locator('.message.assistant .standard-answer')).to_contain_text('Français clair')
        expect(page.locator('.message.assistant .future-answer')).to_contain_text('Parler 2046')
        expect(page.locator('.message.assistant .future-content')).not_to_be_empty()
        expect(page.locator('.message.assistant details')).to_be_visible()
        page.locator('.message.assistant summary').click()
        expect(page.locator('.message.assistant .citation')).to_be_visible()
        expect(page.locator('#agent-trace')).to_contain_text('Archiviste')
        page.locator('#assistant').scroll_into_view_if_needed()
        page.screenshot(path=str(output/'museum-conservateur.png'),full_page=True)
        if not live:
            page.locator('#chat-route').select_option('web')
            page.locator('#chat-input').fill('Quel est le contexte historique ?')
            page.locator('#chat-send').click()
            expect(page.locator('.message.assistant')).to_have_count(1)
            expect(page.locator('#agent-trace')).to_contain_text('Éclaireur')
        page.locator('#damaged-memory').click()
        expect(page.locator('#memory')).to_have_value(re.compile('habitant'))
        page.locator('#restore').click()
        page.wait_for_url(re.compile('/review#'),timeout=100000)
        expect(page.locator('#museum-context')).to_contain_text('FUTUR IMAGINÉ')
        expect(page.locator('.issue')).not_to_have_count(0,timeout=10000)
        accept=page.locator('button[data-status="accepted"]').first
        expect(accept).to_be_visible();accept.click()
        expect(page.locator('#approved-count')).to_contain_text('1 modification acceptée')
        page.locator('#tab-current').click()
        expect(page.locator('#document')).to_contain_text('Les habitants ne participent')
        page.locator('#generate-future').click()
        expect(page.locator('#export-future')).to_be_visible(timeout=100000)
        expect(page.locator('#future-standard-text')).to_contain_text('Les habitants ne participent')
        with page.expect_download() as future_download:
            page.locator('#export-future').click()
        assert 'Parler 2046' in Path(future_download.value.path()).read_text(encoding='utf-8')
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(output/'museum-memory-review.png'),full_page=True)
        with page.expect_download() as download:
            page.locator('#export-json').click()
        import json
        card=json.loads(Path(download.value.path()).read_text(encoding='utf-8'))
        assert card['kind']=='fiction' and card['accepted_edits']==1
        page.locator('#edit-source').click()
        page.wait_for_url(re.compile('/#explorer'))
        expect(page.locator('#explorer')).to_be_visible()
        page.set_viewport_size({'width':390,'height':844})
        expect(page.locator('#chat-input')).to_be_visible()
        assert page.locator('#assistant').bounding_box()['y'] < page.locator('#explorer').bounding_box()['y']
        page.evaluate('window.scrollTo(0,0)')
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        expect(page.locator('#chat-input')).to_be_in_viewport()
        page.screenshot(path=str(output/'museum-mobile.png'),full_page=True)
        assert not errors,errors
        browser.close()
    print('Museum browser passed: time filter, exhibits, quiz, hints, RAG citations, review, approved card export, return to archives and mobile.' + (' Live Groq used.' if live else ' Test responses used.'))
finally:
    process.terminate();process.wait(timeout=10)
