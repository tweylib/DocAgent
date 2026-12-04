"""Default Markdown corpus, period overlap, cylinder, pairing, accessible mobile UI."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
process=subprocess.Popen([sys.executable,'-m','uvicorn','tests.browser_national_app:app',
    '--host','127.0.0.1','--port',str(port)],cwd=ROOT,env={**os.environ,'LLM_PROVIDER':'demo'},
    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
try:
    for _ in range(100):
        try:
            if urlopen(url+'/api/health',timeout=1).status==200:break
        except OSError:
            if process.poll() is not None:raise RuntimeError('National fixture did not start.')
            time.sleep(.1)
    else:raise RuntimeError('Startup timed out.')
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1100})
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(url)
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2026')
        expect(page.locator('#archive-year-count')).to_contain_text('75 dans votre période')
        expect(page.locator('.year-face')).to_have_count(41)
        assert not page.get_by_text('Entrer dans le musée',exact=True).count()
        assert not page.locator('.hero,#era-year').count()
        expect(page.locator('#chat-input')).to_be_in_viewport()
        page.locator('#archive-next').click()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2027')
        expect(page.locator('#archive-year-empty')).to_be_visible()
        assert page.locator('#period-end').input_value()=='2046'
        page.locator('#archive-previous').click()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2026')
        viewport=page.locator('.archive-viewport')
        viewport.focus();viewport.press('Home')
        expect(page.locator('#archive-previous')).to_be_disabled()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2006')
        viewport.scroll_into_view_if_needed()
        box=viewport.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+120,y,steps=8);page.mouse.up()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2006')
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x-110,y,steps=8);page.mouse.up()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2007')
        expect(page.locator('#visit')).to_be_hidden()
        page.wait_for_timeout(300)
        page.locator('[data-archive-year="2008"]').click()
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2008')
        expect(page.locator('[data-id=national-tech-h01]')).to_be_visible()
        viewport.focus();viewport.press('End')
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2046')
        expect(page.locator('#archive-next')).to_be_disabled()
        viewport.press('ArrowLeft')
        expect(page.locator('#archive-selected-year')).to_have_text('Autour de 2045')
        expect(page.locator('.exhibit')).to_have_count(5)
        expect(page.locator('[data-archive-year="2045"]')).to_contain_text('5 pistes')
        expect(page.locator('#archive-context-notice')).to_be_visible()
        page.locator('[data-id=national-sante-f05]').click()
        expect(page.locator('#exhibit-kind')).to_have_text('AMORÇAGE POSSIBLE')
        expect(page.locator('#exhibit-summary')).to_contain_text('En 2045')
        expect(page.locator('#exhibit-summary')).to_contain_text('incertain')
        expect(page.locator('#exhibit-provenance')).to_contain_text('Vers 2046')
        assert 'En 2045' not in page.locator('#archive-text').inner_text()
        page.locator('#damaged-memory').click()
        assert '2045' in page.locator('#memory').input_value() and 'incertain' in page.locator('#memory').input_value()
        page.locator('#period-start').fill('2045');page.locator('#period-end').fill('2045');page.locator('#apply-period').click()
        expect(page.locator('.year-face')).to_have_count(1)
        expect(page.locator('.exhibit')).to_have_count(5)
        expect(page.locator('#empty-era')).to_be_hidden()
        expect(page.locator('#chat-context')).to_contain_text('2045 / horizon Vers 2046')
        page.locator('#period-start').fill('2030');page.locator('#period-end').fill('2046');page.locator('#apply-period').click()
        page.locator('#archive-year').fill('2031');page.locator('#archive-year').dispatch_event('input')
        expect(page.locator('[data-archive-year="2031"]')).to_contain_text('PROLONGEMENT POSSIBLE')
        page.locator('#archive-year').fill('2034');page.locator('#archive-year').dispatch_event('input')
        expect(page.locator('.exhibit')).to_have_count(10)
        expect(page.locator('[data-archive-year="2034"]')).to_contain_text('TRANSITION POSSIBLE')

        page.emulate_media(reduced_motion='reduce')
        assert page.locator('.year-face').first.evaluate('(e)=>getComputedStyle(e).transitionDuration')=='0s'
        page.locator('#period-start').fill('2033');page.locator('#period-end').fill('2033');page.locator('#apply-period').click()
        expect(page.locator('.year-face')).to_have_count(1)
        expect(page.locator('#archive-previous')).to_be_disabled();expect(page.locator('#archive-next')).to_be_disabled()
        expect(page.locator('.exhibit')).to_have_count(5)
        page.locator('#period-start').fill('2006');page.locator('#period-end').fill('2046');page.locator('#apply-period').click()
        page.locator('#period-end').fill('2026');page.locator('#apply-period').click()
        expect(page.locator('#archive-year-count')).to_contain_text('50 dans votre période')
        assert page.locator('.exhibit[data-kind=fiction]').count()==0
        page.locator('#period-start').fill('2030');page.locator('#period-end').fill('2046');page.locator('#apply-period').click()
        expect(page.locator('#archive-year-count')).to_contain_text('25 dans votre période')
        expect(page.locator('.year-face')).to_have_count(17)
        page.locator('#archive-year').fill('2046');page.locator('#archive-year').dispatch_event('input')
        expect(page.locator('#archive-selected-year')).to_have_text('Les archives de 2046')
        expect(page.locator('.exhibit')).to_have_count(5)
        expect(page.locator('#archive-next')).to_be_disabled()
        page.locator('[data-id=national-energie-f05]').click()
        expect(page.locator('#exhibit-quiz')).to_be_hidden()
        expect(page.locator('#archive-text')).to_be_visible()
        expect(page.locator('#archive-text')).to_contain_text("n'est pas garantie")
        expect(page.locator('#exhibit-provenance')).to_contain_text('exploits_humanite_2006_2046.md')
        page.locator('#period-start').fill('2006');page.locator('#apply-period').click()
        page.locator('#chat-input').fill('Fusion commerciale en 2046 et gain à la cible en 2022 : quelles différences ?')
        page.locator('#chat-send').click()
        expect(page.locator('.future-content')).to_contain_text('hypo-mode')
        expect(page.locator('.future-glossary')).to_contain_text('hypo-mode')
        expect(page.locator('.language-references a')).to_have_count(2)
        expect(page.locator('#chat-error')).to_be_hidden()
        page.locator('.guide-provenance summary').click()
        expect(page.locator('#agent-trace')).to_be_visible()
        expect(page.locator('#route-help')).to_be_visible()
        page.locator('.guide-provenance summary').click()
        page.locator('#theme-toggle').click();expect(page.locator('html')).to_have_attribute('data-theme','dark')
        page.set_viewport_size({'width':390,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.goto(url)
        expect(page.locator('#chat-input')).to_be_in_viewport()
        assert not errors,errors
        touch_context=browser.new_context(viewport={'width':390,'height':844},has_touch=True,is_mobile=True)
        touch=touch_context.new_page();touch.goto(url)
        expect(touch.locator('#archive-selected-year')).to_have_text('Les archives de 2026')
        touch.locator('.archive-viewport').scroll_into_view_if_needed()
        bounds=touch.locator('.archive-viewport').bounding_box()
        tx=bounds['x']+bounds['width']*.7;ty=bounds['y']+bounds['height']*.5
        cdp=touch_context.new_cdp_session(touch)
        cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':tx,'y':ty}]})
        for delta in [25,50,75,100,125,150]:
            cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':tx-delta,'y':ty}]})
        cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
        expect(touch.locator('#archive-selected-year')).to_have_text('Les archives de 2028')
        assert touch.evaluate('document.documentElement.scrollWidth<=innerWidth')
        before=touch.locator('#archive-year').input_value()
        cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':tx,'y':ty}]})
        for delta in [30,60,90]:
            cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':tx,'y':ty+delta}]})
        cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
        assert touch.locator('#archive-year').input_value()==before
        assert not touch.locator('#period-options').evaluate('(e)=>e.open')
        touch.locator('#period-options summary').tap()
        touch.locator('#period-start').fill('2030');touch.locator('#period-end').fill('2046')
        touch.locator('#apply-period').tap()
        expect(touch.locator('#period-caption')).to_have_text('2030–2046')
        expect(touch.locator('#archive-year-count')).to_contain_text('25 dans votre période')
        touch.locator('#period-options summary').tap()
        expect(touch.locator('#period-start')).to_be_hidden()
        touch_context.close()
        browser.close()
    print('National browser passed: 75-entry corpus, real/future periods, year cylinder, neighbouring horizon contexts, mouse drag, native touch swipe/scroll, keyboard, boundaries, interval records, reduced motion, no hero or invented quizzes, radical pairing/glossary/references, mobile and dark mode.')
finally:
    process.terminate();process.wait(timeout=10)
