"""Real installed Edge lifecycle; synthetic intercepted RPC, no production accounts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import threading,os
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
KEY='360-year-end-token-v1'
SNAP={'source':{'years':{'2026':{'columns':[{'key':'F','label':'Distribution Sheet'}],'companies':[{'id':'4','name':'Synthetic','cells':{'F':'open'}}]}}},'state':{'user':'SYNTHETIC','overrides':{},'versions':{},'notes':{},'events':[]}}
def run():
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=os.environ.get('YEC_TEST_BASE') or f'http://127.0.0.1:{server.server_port}/'
    mode={'offline':False,'expired':False,'logout_fail':False};calls=[]
    def rpc(route):
        b=route.request.post_data_json;calls.append(b['p_action'])
        if b['p_action'] in ('login','register'):return route.fulfill(json={'token':'synthetic-persistent-token','expires_at':'2099-01-01'})
        if b['p_action']=='logout':return route.fulfill(status=500 if mode['logout_fail'] else 200,json={'message':'Synthetic unavailable'} if mode['logout_fail'] else {'ok':True})
        if mode['offline']:return route.abort()
        if mode['expired']:return route.fulfill(status=401,json={'message':'Session expired'})
        assert b['p_token'] in ('synthetic-persistent-token','synthetic-legacy-token')
        return route.fulfill(json=SNAP)
    errors=[]
    def prepare(ctx):
        ctx.route('**/rest/v1/rpc/yec_api',rpc)
        ctx.on('page',lambda page:page.on('pageerror',lambda e:errors.append(str(e))))
    with TemporaryDirectory(prefix='yec-synthetic-profile-',dir=os.environ.get('TMPDIR'),ignore_cleanup_errors=True) as profile, sync_playwright() as p:
        ctx=p.chromium.launch_persistent_context(profile,channel='msedge',headless=True);prepare(ctx)
        page=ctx.new_page();page.goto(url);expect(page.locator('#login')).to_be_visible();assert calls==[]
        page.evaluate("localStorage.setItem('unrelated-app','preserve')")
        page.fill('#username','SYNTHETIC');page.fill('#password','synthetic-only');page.click('#signIn');expect(page.locator('#tbody tr')).to_have_count(1)
        assert page.evaluate('(k)=>localStorage.getItem(k)',KEY)=='synthetic-persistent-token','Session must persist beyond the browser lifetime'
        assert page.evaluate('Object.keys(localStorage).sort()')==[KEY,'unrelated-app'];assert page.evaluate('sessionStorage.length')==0
        ctx.close()
        before=calls.count('login');ctx=p.chromium.launch_persistent_context(profile,channel='msedge',headless=True);prepare(ctx)
        page=ctx.new_page();page.goto(url);expect(page.locator('#tbody tr')).to_have_count(1);assert calls.count('login')==before
        other=ctx.new_page();other.goto(url);expect(other.locator('#tbody tr')).to_have_count(1)
        mode['logout_fail']=True;page.click('#account');page.click('#logout');expect(page.locator('#message')).to_contain_text('Log out failed');assert page.evaluate('(k)=>localStorage.getItem(k)',KEY)
        mode['logout_fail']=False;page.click('#logout');expect(page.locator('#login')).to_be_visible();expect(other.locator('#login')).to_be_visible();expect(other.locator('#tbody')).to_be_empty()
        assert page.evaluate('(k)=>localStorage.getItem(k)',KEY) is None;assert page.evaluate("localStorage.getItem('unrelated-app')")=='preserve'
        # Upgrade of this tab's former sessionStorage token requires no new login.
        page.evaluate('(k)=>sessionStorage.setItem(k,"synthetic-legacy-token")',KEY);page.reload();expect(page.locator('#tbody tr')).to_have_count(1)
        assert page.evaluate('(k)=>localStorage.getItem(k)',KEY)=='synthetic-legacy-token';assert page.evaluate('(k)=>sessionStorage.getItem(k)',KEY) is None
        # Network failure must not discard a valid remembered session.
        mode['offline']=True;page.reload();expect(page.locator('#authError')).to_be_visible();expect(page.locator('#tbody')).to_be_empty();assert page.evaluate('(k)=>localStorage.getItem(k)',KEY)=='synthetic-legacy-token'
        mode['offline']=False;page.reload();expect(page.locator('#tbody tr')).to_have_count(1)
        mode['expired']=True;page.reload();expect(page.locator('#login')).to_be_visible();expect(page.locator('#tbody')).to_be_empty();assert page.evaluate('(k)=>localStorage.getItem(k)',KEY) is None
        ctx.close()
        # If durable storage is disabled, keep the original tab-only fallback.
        ctx=p.chromium.launch_persistent_context(profile,channel='msedge',headless=True);prepare(ctx);mode['expired']=False
        ctx.add_init_script('Object.defineProperty(window,"localStorage",{get(){throw new DOMException("Blocked","SecurityError")}})')
        page=ctx.new_page();page.goto(url);page.fill('#username','SYNTHETIC');page.fill('#password','synthetic-only');page.click('#signIn');expect(page.locator('#tbody tr')).to_have_count(1)
        assert page.evaluate('(k)=>sessionStorage.getItem(k)',KEY)=='synthetic-persistent-token';page.reload();expect(page.locator('#tbody tr')).to_have_count(1)
        page.click('#account');page.click('#logout');expect(page.locator('#login')).to_be_visible();assert page.evaluate('sessionStorage.length')==0
        assert not errors,errors;ctx.close()
    server.shutdown()
    print('PASS: anonymous gate; token-only persistent storage; actual Edge close/relaunch restores without login; failed logout retained/retry; cross-tab logout purge; unrelated storage preserved; legacy migration; offline retention/recovery; server expiry purge; blocked storage tab fallback. Synthetic RPC only.')
if __name__=='__main__':run()
