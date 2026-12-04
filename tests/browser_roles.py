"""CV import, editable profile, role outlook, exports and temporal museum styling."""
import os
import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
live='--live' in sys.argv
output=Path(os.environ.get('ROLE_SCREENSHOTS',str(ROOT/'work'/'role-screenshots')))
output.mkdir(parents=True,exist_ok=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
environment={**os.environ,'DOCAGENT_DATABASE':str(ROOT/'work'/'roles-browser-live.sqlite3')}
if not live:environment['LLM_PROVIDER']='demo'
process=subprocess.Popen([sys.executable,'-m','uvicorn','main:app' if live else 'tests.browser_roles_app:app',
    '--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=environment,
    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
try:
    for _ in range(100):
        try:
            if urlopen(url+'/api/health',timeout=1).status==200:break
        except OSError:
            if process.poll() is not None:raise RuntimeError('Test server failed to start.')
            time.sleep(.1)
    else:raise RuntimeError('Test server startup timed out.')
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1050})
        page.emulate_media(reduced_motion='reduce')
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(url);expect(page.locator('#archive-year-count')).to_contain_text('8 dans votre période')
        expect(page.locator('#chat-input')).to_be_in_viewport()
        hatch=[]
        for year,era in [(2006,'traditional'),(2026,'transition'),(2046,'future')]:
            page.locator('#year').fill(str(year));page.locator('#year').dispatch_event('change')
            expect(page.locator('#museum-tour')).to_have_attribute('data-era',era)
            expect(page.locator('#era-context')).to_contain_text(str(year))
            if year==2046:expect(page.locator('#archive-year-count')).to_contain_text('8 dans votre période')
            else:expect(page.locator('#empty-era')).to_be_visible()
            hatch.append(page.locator('#museum-tour').evaluate('(e)=>getComputedStyle(e).getPropertyValue("--future-hatch-opacity").trim()'))
            if year in (2006,2046):
                page.locator('#museum-tour').screenshot(path=str(output/f'museum-era-{year}.png'))
        assert hatch==['0','0','1']
        assert page.locator('#museum-tour').evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(247, 246, 242)'
        page.locator('#theme-toggle').click()
        expect(page.locator('html')).to_have_attribute('data-theme','dark')
        assert page.locator('#museum-tour').evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(20, 20, 19)'
        page.locator('#museum-tour').screenshot(path=str(output/'museum-dark-2046.png'))
        page.locator('#theme-toggle').click()
        cv='Ingénieur logiciel\nPython, tests automatisés, architecture.\nIntérêts : accessibilité.\nContact : test@example.org +33 6 12 34 56 78'
        page.locator('#cv-file').set_input_files({'name':'cv-exemple.txt','mimeType':'text/plain','buffer':cv.encode('utf-8')})
        expect(page.locator('#cv-text')).to_have_value(cv)
        expect(page.locator('#cv-status')).to_contain_text('Aucun appel au modèle')
        page.locator('#extract-profile').click()
        expect(page.locator('#cv-error')).to_contain_text('Confirmez')
        page.locator('#cv-consent').check();page.locator('#extract-profile').click()
        expect(page.locator('#cv-status')).to_contain_text('Extraction terminée',timeout=130000)
        expect(page.locator('#profile-role')).not_to_have_value('')
        expect(page.locator('#profile-skills')).to_have_value(re.compile('Python',re.I))
        page.locator('#cv-evidence summary').click()
        expect(page.locator('.role-quote').first).to_be_visible()
        page.locator('#profile-role').fill('Ingénieur logiciel')
        page.locator('#profile-ai').select_option('prefer_without')
        page.locator('#profile-tasks').fill('Concevoir et tester des applications, vérifier le code et documenter les choix.')
        page.locator('#role-year').fill('2040')
        page.locator('#project-role').click()
        expect(page.locator('#role-error')).to_contain_text('confirmez')
        page.locator('#profile-consent').check();page.locator('#project-role').click()
        expect(page.locator('#role-result')).to_be_visible(timeout=130000)
        expect(page.locator('#role-result')).to_contain_text('2040')
        expect(page.locator('#role-result .role-actions section')).not_to_have_count(0)
        expect(page.locator('#role-result .future-answer')).to_contain_text('Parler 2046')
        page.locator('#roles').screenshot(path=str(output/'role-cv-projection.png'))
        with page.expect_download() as download:
            page.locator('#role-export-json').click()
        data=json.loads(Path(download.value.path()).read_text(encoding='utf-8'))
        assert data['kind']=='role_scenario' and data['year']==2040
        assert data['profile_basis']['ai_attitude']=='prefer_without'
        assert data['projection']['actions']
        assert data['future_content'] and data['future_notice']
        with page.expect_download() as download_md:
            page.locator('#role-export-md').click()
        text=Path(download_md.value.path()).read_text(encoding='utf-8')
        assert '2040' in text and 'Hypothèses' in text and 'Parler 2046' in text
        if live:
            download_md.value.save_as(str(output/'role-projection-example.md'))
            download.value.save_as(str(output/'role-projection-example.json'))
        if not live:
            page.locator('#profile-tasks').fill('__provider_unavailable__')
            page.locator('#profile-consent').check();page.locator('#project-role').click()
            expect(page.locator('#role-result')).to_contain_text('MODE SECOURS')
            expect(page.locator('#role-result')).to_contain_text('développement logiciel')
            expect(page.locator('#role-result')).to_contain_text('prédéfini')
            expect(page.locator('#role-exports')).to_be_hidden()
            expect(page.locator('#role-error')).to_be_hidden()
            expect(page.locator('#role-result .future-answer')).to_have_count(0)
            expect(page.locator('#role-result .role-actions')).to_have_count(0)
            page.locator('#role-result').screenshot(path=str(output/'role-fallback-desktop.png'))
            page.locator('#profile-role').fill('Enseignante')
            page.locator('#role-year').fill('2046')
            page.locator('#profile-ai').select_option('curious')
            page.locator('#profile-consent').check();page.locator('#project-role').click()
            expect(page.locator('#role-result')).to_contain_text('pédagogiques')
            expect(page.locator('#role-result')).not_to_contain_text('développement logiciel')
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#theme-toggle').click()
            page.locator('#role-result').screenshot(path=str(output/'role-fallback-mobile-dark.png'))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.locator('#theme-toggle').click()
            page.set_viewport_size({'width':1440,'height':1050})
            injected='<img src=x onerror="window.__roleXss=1">'
            page.locator('#profile-role').fill(injected)
            page.locator('#profile-consent').check();page.locator('#project-role').click()
            expect(page.locator('#role-result h3')).to_have_text(injected)
            expect(page.locator('#role-result img')).to_have_count(0)
            assert page.evaluate('window.__roleXss === undefined')
            page.locator('#profile-role').fill('Ingénieur logiciel')
            page.locator('#profile-tasks').fill('Concevoir et tester des applications.')
            page.locator('#role-year').fill('2040')
            page.locator('#profile-consent').check();page.locator('#project-role').click()
            expect(page.locator('#role-result .role-actions section')).not_to_have_count(0)
            expect(page.locator('#role-exports')).to_be_visible()
            expect(page.locator('#role-result')).not_to_contain_text('MODE SECOURS')
        page.locator('#profile-role').fill('Autre métier')
        expect(page.locator('#profile-consent')).not_to_be_checked()
        expect(page.locator('#role-exports')).to_be_hidden()
        page.set_viewport_size({'width':390,'height':844})
        page.evaluate('window.scrollTo(0,0)')
        expect(page.locator('#chat-input')).to_be_in_viewport()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('#roles').screenshot(path=str(output/'role-cv-mobile.png'))
        assert not errors,errors
        browser.close()
    print('Roles browser passed: temporal styles, CV import, consent, extraction, projection, exports and mobile.'+(' Live Groq used.' if live else ' Role-only fallback, escaping and recovery verified with test responses.'))
finally:
    process.terminate();process.wait(timeout=10)
