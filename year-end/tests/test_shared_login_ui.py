"""Real Edge, local assets and synthetic auth/RPC only; no production requests."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import threading
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[2]
KEY='360-year-end-token-v1'
SNAP={'source':{'years':{'2026':{'columns':[{'key':'F','label':'Test'}],'companies':[{'id':'4','name':'Synthetic','cells':{'F':'open'}}]}}},'state':{'user':'JONJ','overrides':{},'versions':{},'notes':{},'events':[]}}
STUB="""window.Shared360Session={current:async()=>{window.currentCalls=(window.currentCalls||0)+1;if(window.expired)throw Error("Shared session expired");if(window.wrongOwner)return {user:{id:"11111111-1111-1111-1111-111111111111",email:"other@example.com"}};if(window.hold)return new Promise(r=>window.releaseCurrent=r);return window.noSession?null:{user:{id:'b605d98f-498e-4a94-94cf-e055ed2b5fcc',email:'jonj@360-llc.com'}}},client:{rpc:async(name)=>{window.rpcCalls=(window.rpcCalls||0)+1;if(window.rejectBridge)return {error:{message:'Denied'}};return {data:{token:'synthetic-shared',user:'JONJ',expires_at:'2099-01-01'}}}}};"""
def run():
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        def page(init=''):
            ctx=browser.new_context();ctx.add_init_script(init or 'window.testInit=true');errors=[]
            ctx.route('**/vendor/supabase.min.js',lambda r:r.fulfill(body='// synthetic SDK replaced by helper'))
            ctx.route('**/shared-session.js',lambda r:r.fulfill(body=STUB))
            def api(r):
                b=r.request.post_data_json
                if b['p_action']=='login':
                    pg.evaluate('window.legacyLoginCalls=(window.legacyLoginCalls||0)+1')
                if b['p_action']=='snapshot' and b.get('p_token')=='synthetic-expired':
                    r.fulfill(status=401,json={'message':'Session expired'});return
                if b['p_action']=='snapshot' and pg.evaluate('!!window.failSnapshotOnce'):
                    pg.evaluate('window.failSnapshotOnce=false')
                    r.fulfill(status=503,json={'message':'Temporary snapshot outage'})
                    return
                r.fulfill(json={'token':'synthetic-legacy'} if b['p_action']=='login' else {'ok':True} if b['p_action']=='logout' else SNAP)
            ctx.route('**/rest/v1/rpc/yec_api',api)
            pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)))
            pg.goto(f'http://127.0.0.1:{server.server_port}/year-end/')
            return ctx,pg,errors
        ctx,pg,errors=page();pg.wait_for_timeout(300);assert not errors,errors;assert pg.locator('#authError').is_hidden(),pg.locator('#authError').inner_text();expect(pg.locator('#tbody tr')).to_have_count(1)
        assert pg.evaluate('window.rpcCalls')==1
        pg.evaluate("localStorage.setItem('unrelated','preserve')")
        pg.click('#account');pg.click('#logout');expect(pg.locator('#login')).to_be_visible()
        pg.evaluate('window.dispatchEvent(new Event("focus"))');pg.wait_for_timeout(100)
        assert pg.evaluate('window.rpcCalls')==1
        assert pg.evaluate("localStorage.getItem('unrelated')")=='preserve'
        pg.click('#sharedSignIn');expect(pg.locator('#tbody tr')).to_have_count(1);assert not errors;ctx.close()
        ctx,pg,errors=page('window.noSession=true');expect(pg.locator('#sharedStatus')).to_contain_text('AR CRM')
        pg.fill('#username','JONJ');pg.fill('#password','synthetic');pg.click('#signIn');pg.wait_for_timeout(100)
        assert pg.evaluate('window.legacyLoginCalls||0')==0,'Owner must never submit legacy password attempts'
        expect(pg.locator('#login')).to_be_visible()
        pg.evaluate('window.noSession=false');pg.click('#signIn');expect(pg.locator('#tbody tr')).to_have_count(1)
        assert pg.evaluate('window.legacyLoginCalls||0')==0;assert not errors;ctx.close()
        ctx,pg,errors=page('window.noSession=true');expect(pg.locator('#sharedStatus')).to_contain_text('AR CRM')
        pg.fill('#username','STAFF');pg.fill('#password','synthetic');pg.click('#signIn');expect(pg.locator('#tbody tr')).to_have_count(1);assert not errors;ctx.close()
        ctx,pg,errors=page('window.hold=true');expect(pg.locator('#sharedSignIn')).to_be_disabled()
        pg.evaluate("localStorage.setItem('360-year-end-token-v1','synthetic-other');window.dispatchEvent(new StorageEvent('storage',{key:'360-year-end-token-v1',newValue:'synthetic-other',storageArea:localStorage}))")
        expect(pg.locator('#tbody tr')).to_have_count(1)
        pg.evaluate("window.releaseCurrent({user:{id:'b605d98f-498e-4a94-94cf-e055ed2b5fcc',email:'jonj@360-llc.com'}})");pg.wait_for_timeout(100)
        assert pg.evaluate('window.rpcCalls||0')==0
        assert pg.evaluate('(k)=>localStorage.getItem(k)',KEY)=='synthetic-other';assert not errors;ctx.close()
        ctx,pg,errors=page("localStorage.setItem('360-year-end-token-v1','synthetic-expired')");expect(pg.locator('#tbody tr')).to_have_count(1);assert pg.evaluate('window.rpcCalls')==1;assert pg.evaluate('window.legacyLoginCalls||0')==0;assert not errors;ctx.close()
        ctx,pg,errors=page("localStorage.setItem('360-year-end-token-v1','synthetic-existing')");expect(pg.locator('#tbody tr')).to_have_count(1);assert pg.evaluate('window.currentCalls||0')==0;assert not errors;ctx.close()
        ctx,pg,errors=page('window.rejectBridge=true');expect(pg.locator('#authError')).to_be_visible();expect(pg.locator('#login')).to_be_visible();assert pg.evaluate('(k)=>localStorage.getItem(k)',KEY) is None;assert not errors;ctx.close()
        ctx,pg,errors=page('window.failSnapshotOnce=true');expect(pg.locator('#authError')).to_be_visible();expect(pg.locator('#login')).to_be_visible()
        assert pg.evaluate('(k)=>localStorage.getItem(k)',KEY)=='synthetic-shared'
        pg.click('#sharedSignIn');expect(pg.locator('#tbody tr')).to_have_count(1);assert pg.evaluate('window.rpcCalls')==1;assert not errors;ctx.close()
        for flag in ['expired','wrongOwner']:
            ctx,pg,errors=page('window.'+flag+'=true');expect(pg.locator('#authError')).to_be_visible();assert pg.evaluate('window.rpcCalls||0')==0;assert not errors;ctx.close()
        browser.close()
    server.shutdown()
    print('PASS shared startup/retry, legacy fallback, logout/focus isolation, storage fencing, existing-token precedence, denied bridge, no unhandled errors')
if __name__=='__main__':run()
