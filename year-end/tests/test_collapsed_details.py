"""Headless responsive details checks. Synthetic RPC only; no production writes."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import threading, os
from playwright.sync_api import sync_playwright, expect
ROOT = Path(__file__).resolve().parents[1]
OUT = Path('C:/Users/jonj/AppData/Local/hermes/cache/scratch/year-end-collapsed-details')

def run():
    OUT.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    columns = [{'key': str(i), 'label': 'Depreciation entries' if i == 11 else f'Task {i}'} for i in range(12)]
    snapshot = {'source': {'years': {'2026': {'columns': columns, 'companies': [{'id': '4', 'name': 'Synthetic company', 'cells': {str(i): 'open' for i in range(12)}}]}}}, 'state': {'user': 'TESTER', 'notes': {'4': 'Existing saved note'}, 'events': [{'user': 'TESTER', 'row': '4', 'company': 'Synthetic company', 'field': 'Task 1', 'action': 'Updated', 'before': 'open', 'after': 'done', 'time': '2026-12-23T18:00:00Z'}]}}
    calls = []
    def rpc(route):
        action = route.request.post_data_json['p_action']; calls.append(action)
        assert action in ('snapshot',), 'Details must not mutate records'
        route.fulfill(json=snapshot)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='msedge', headless=True)
            for width in (1440, 390, 320):
                page = browser.new_page(viewport={'width': width, 'height': 900})
                errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/rest/v1/rpc/yec_api', rpc)
                page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic');localStorage.setItem('unrelated','keep')")
                page.goto(os.environ.get('YEC_TEST_URL', f'http://127.0.0.1:{server.server_port}/'))
                expect(page.locator('#tbody tr')).to_have_count(1)
                toggle = page.locator('#historyToggle')
                expect(page.locator('aside')).not_to_be_visible()
                expect(toggle).to_have_attribute('aria-expanded', 'false')
                expect(toggle).to_have_text('Show activity & notes')
                assert page.locator('#thead th').count() == 14
                before = len(calls)
                toggle.focus(); toggle.press('Enter')
                expect(page.locator('aside')).to_be_visible()
                expect(toggle).to_have_attribute('aria-expanded', 'true')
                assert toggle.get_attribute('aria-controls') == page.locator('aside').get_attribute('id')
                page.click('#closeHistory')
                page.click('[data-select="4"]')
                expect(page.locator('#note')).to_have_value('Existing saved note')
                page.fill('#note', 'Unsaved draft retained')
                page.click('#closeHistory'); expect(toggle).to_be_focused()
                toggle.press('Space'); expect(page.locator('#note')).to_have_value('Unsaved draft retained')
                page.locator('#note').press('Escape')
                expect(page.locator('aside')).not_to_be_visible(); expect(toggle).to_be_focused()
                assert len(calls) == before
                toggle.click(); page.click('#allTab'); expect(page.locator('#events')).to_contain_text('TESTER')
                page.screenshot(path=str(OUT / f'synthetic-{width}-open.png'))
                page.click('#closeHistory'); page.screenshot(path=str(OUT / f'synthetic-{width}-closed.png'))
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert page.evaluate("Object.keys(localStorage).sort()") == ['360-year-end-token-v1', 'unrelated']
                page.reload(); expect(page.locator('aside')).not_to_be_visible()
                assert not errors, errors
                page.close()
            browser.close()
    finally:
        server.shutdown()
    print(f'PASS: desktop/390/320 default collapsed, keyboard Enter/Space/Escape, ARIA, focus return, saved notes/activity and unsaved drafts retained, 12 dynamic columns, no detail mutations/storage changes, reload closed. Synthetic RPC only. Screenshots: {OUT}')
if __name__ == '__main__':
    run()
