"""Synthetic RPC browser contract tests; never contacts production."""
from pathlib import Path
import json, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
OUT=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End D-Day'); OUT.mkdir(parents=True,exist_ok=True)
def run():
    assert (ROOT/'index.html').exists(), 'Production entry and auth gate not implemented'
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    calls=[]
    source={'source':'Synthetic workbook','source_sha256':'fixture','years':{'2026':{'columns':[{'key':'D','label':'Officer Comp'},{'key':'E','label':'Other'}],'companies':[{'id':'4','name':'Synthetic Alpha','cells':{'D':'open','E':'na'}},{'id':'6','name':'Synthetic Beta','cells':{'D':'done','E':'done'}}]}}}
    state={'user':'TESTER','overrides':{},'versions':{},'notes':{},'events':[]}
    mode={'conflict':False,'invalid':False,'delay':0,'fail':False,'expired':False}
    def rpc(route):
        import time
        b=route.request.post_data_json; calls.append(b); action=b['p_action']; data=b['p_data']; assert route.request.url.endswith('/yec_api' if action in ('login','register','logout') else '/dday_api')
        if mode['delay'] and action=='set': time.sleep(mode['delay'])
        if action in ('login','register'):
            if mode['invalid']: return route.fulfill(status=401,json={'message':'Invalid username or password'})
            return route.fulfill(json={'token':'synthetic-session','user':'TESTER','expires_at':'2099-01-01'})
        if action=='logout': return route.fulfill(json={'ok':True})
        if action=='snapshot' and mode['expired']: return route.fulfill(status=401,json={'message':'Session expired'})
        if action in ('set','set_note'):
            if mode['conflict']: return route.fulfill(status=409,json={'message':'Version conflict'})
            if mode['fail']: return route.abort()
            key=data['row']+':'+(data.get('col') or 'note')
            assert data['expected_version']==state['versions'].get(key,0)
            assert len(data['request_id'])==36
            state['versions'][key]=state['versions'].get(key,0)+1
            if action=='set': state['overrides'][key]=data['value']
            else: state['notes'][data['row']]=data['value']
            state['events'].insert(0,{'id':'1','user':'TESTER','row':data['row'],'col':data.get('col','note'),'company':'Synthetic Alpha','field':'Officer Comp','action':'Updated','before':'open','after':data['value'],'time':'2026-12-23T18:00:00Z'})
        route.fulfill(json={'source':source,'state':state})
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000}); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
        page.route('**/rest/v1/rpc/yec_api',rpc); page.route('**/rest/v1/rpc/dday_api',rpc)
        page.goto(f'http://127.0.0.1:{server.server_port}/')
        expect(page.locator('#login')).to_be_visible(); assert not calls; expect(page.locator('#tbody')).to_be_empty()
        mode['invalid']=True
        page.fill('#username','TESTER'); page.fill('#password','not-a-real-password'); page.locator('#signIn').click()
        expect(page.locator('#authError')).to_contain_text('Invalid'); mode['invalid']=False
        page.locator('#signIn').click(); expect(page.locator('#tbody tr')).to_have_count(2)
        box=page.locator('input[data-row="4"][data-col="D"]'); mode['delay']=.4
        page.evaluate('''() => { document.querySelector('#tbody').addEventListener('change',()=>{const b=document.querySelector('input[data-row="4"][data-col="D"]');window.pendingProof={checked:b.checked,disabled:b.disabled}}, {once:true}) }''')
        box.click(); expect(box).to_be_checked(); expect(box).to_have_attribute('data-state','in_progress'); assert page.evaluate('pendingProof')=={'checked':False,'disabled':True}; mode['delay']=0
        box.click(); expect(box).to_have_attribute('data-state','done')
        page.fill('#search','beta'); expect(page.locator('#tbody tr')).to_have_count(1)
        page.fill('#search',''); page.check('#incomplete'); expect(page.locator('#tbody tr')).to_have_count(0); page.uncheck('#incomplete')
        page.check('#density'); expect(page.locator('body')).to_have_class('compact')
        page.locator('[data-select="4"]').click(); page.fill('#note','Preserve my draft'); mode['conflict']=True; page.click('#saveNote')
        expect(page.locator('#message')).to_contain_text('conflict',ignore_case=True); expect(page.locator('#note')).to_have_value('Preserve my draft')
        mode['conflict']=False; page.click('#saveNote'); expect(page.locator('#message')).to_contain_text('saved'); assert state['notes']['4']=='Preserve my draft'
        mode['conflict']=True; box.click(); expect(page.locator('#message')).to_contain_text('conflict',ignore_case=True); expect(box).to_be_checked(); mode['conflict']=False
        mode['fail']=True; box.click(); expect(page.locator('#message')).to_contain_text('not confirmed'); expect(box).to_be_checked(); mode['fail']=False
        before=len(calls); page.locator('#search').focus(); page.evaluate('window.dispatchEvent(new Event("focus"))'); page.wait_for_timeout(150); assert len(calls)>before
        page.locator('#note').focus(); before=len(calls); page.evaluate('window.dispatchEvent(new Event("focus"))'); page.wait_for_timeout(150); assert len(calls)==before
        assert page.evaluate('Object.keys(localStorage)')==['360-year-end-token-v1']
        assert page.evaluate('sessionStorage.length')==0
        page.click('#account'); page.click('#logout'); expect(page.locator('#login')).to_be_visible(); expect(page.locator('#tbody')).to_be_empty()
        assert page.evaluate('sessionStorage.length')==0
        assert page.evaluate('localStorage.length')==0
        page.fill('#username','NEWTEST'); page.fill('#password','not-a-real-password'); page.click('#register'); expect(page.locator('#tbody tr')).to_have_count(2)
        assert any(c['p_action']=='register' for c in calls)
        page.set_viewport_size({'width':390,'height':844}); assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=str(OUT/'synthetic-mobile.png'))
        page.click('#closeHistory'); expect(page.locator('aside')).not_to_be_visible(); expect(page.locator('#historyToggle')).to_be_focused()
        page.screenshot(path=str(OUT/'synthetic-mobile-grid.png'))
        page.set_viewport_size({'width':1440,'height':1000}); page.click('#historyToggle'); page.screenshot(path=str(OUT/'synthetic-desktop.png'))
        # Hold recovery without blocking the logout RPC, then release stale data.
        recovery=[]
        def delayed_recovery(route):
            action=route.request.post_data_json['p_action']
            if action=='set': return route.abort()
            if action=='snapshot':
                recovery.append(route)
                return
            return rpc(route)
        page.route('**/rest/v1/rpc/dday_api',delayed_recovery)
        page.locator('input[data-row="4"][data-col="D"]').click()
        expect(page.locator('#message')).to_contain_text('not confirmed')
        page.wait_for_timeout(50); assert len(recovery)==1
        page.click('#account'); page.click('#logout')
        expect(page.locator('#login')).to_be_visible()
        assert page.evaluate('sessionStorage.getItem("360-year-end-token-v1")') is None
        assert page.evaluate('localStorage.getItem("360-year-end-token-v1")') is None
        recovery[0].fulfill(json={'source':source,'state':state})
        page.wait_for_timeout(100)
        expect(page.locator('main')).to_be_hidden()
        expect(page.locator('#login')).to_be_visible()
        assert page.locator('#login').evaluate('(el)=>el.open')
        assert page.evaluate('sessionStorage.getItem("360-year-end-token-v1")') is None
        expect(page.locator('#tbody')).to_be_empty()
        page.unroute('**/rest/v1/rpc/dday_api',delayed_recovery)
        page.fill('#username','TESTER'); page.fill('#password','not-a-real-password'); page.click('#signIn')
        expect(page.locator('#tbody tr')).to_have_count(2)
        mode['expired']=True; page.reload(); expect(page.locator('#login')).to_be_visible(); expect(page.locator('#authError')).to_contain_text('expired'); expect(page.locator('#tbody')).to_be_empty()
        assert not errors,errors
        browser.close()
    server.shutdown()
    print('PASS: auth gate, invalid login, login, register, confirmed checkbox, pending disable, search, unfinished, compact, note conflict draft, note save, checkbox conflict reconciliation, token-only persistent storage, logout purge, mobile bounds; no JS errors. Synthetic intercepted RPC only.')
if __name__=='__main__': run()
