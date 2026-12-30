"""Responsible-person contract; synthetic intercepted RPCs only."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import threading,json
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
OUT=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End D-Day')
def run():
    rows=[{'id':'a','name':'Alpha','owner':' Zoe ','section':'Not a name','cells':{'status':'open'}},{'id':'b','name':'Beta','owner':'  ','section':' Amy ','cells':{'status':'done'}},{'id':'c','name':'Gamma','cells':{'status':'na'}}]
    state={'user':'TEST','overrides':{},'versions':{},'notes':{'a':'Keep note'},'events':[]}
    snap={'source':{'years':{'2026':{'companies':rows,'columns':[{'key':'status','label':'Status'}]}}},'state':state}
    held=[];mode={'kind':'hold'};calls=[]
    def rpc(route):
        b=route.request.post_data_json;calls.append(b);a=b['p_action'];d=b['p_data']
        if a=='logout':return route.fulfill(json={'ok':True})
        if a=='set_owner':
            assert d['col']=='owner';assert d['expected_version']==state['versions'].get(d['row']+':owner',0);assert len(d['request_id'])==36
            if mode['kind']=='hold':held.append(route);return
            if mode['kind']=='conflict':
                state['overrides'][d['row']+':owner']='Zoe';state['versions'][d['row']+':owner']+=1
                return route.fulfill(status=409,json={'message':'Version conflict'})
            if mode['kind']=='fail':return route.abort()
            accept(d)
        else:assert a=='snapshot'
        route.fulfill(json=snap)
    def accept(d):
        key=d['row']+':owner';before=state['overrides'].get(key,'Zoe');state['overrides'][key]=d['value'];state['versions'][key]=state['versions'].get(key,0)+1
        state['events']=[{'row':d['row'],'company':'Alpha','field':'Responsible person','user':'TEST','action':'Reassigned','before':before,'after':d['value'],'time':'2026-12-30T14:00:00Z'}]
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)));threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='msedge',headless=True)
            for width in [1440,390,320]:
                state['overrides']={};state['versions']={};state['events']=[];mode['kind']='hold'
                page=browser.new_page(viewport={'width':width,'height':900});page.route('**/rest/v1/rpc/*',rpc);page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic')")
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                owner=page.get_by_role('combobox',name='Responsible person for Alpha',exact=True)
                expect(owner).to_have_value('Zoe',timeout=2000)
                assert owner.locator('option').all_text_contents()==['Amy','Kelsey','Unassigned','Zoe']
                expect(owner.locator('option:checked')).to_have_text('Zoe')
                assert owner.evaluate('(e)=>getComputedStyle(e).textAlign')=='center'
                assert owner.evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)') >= (13 if width<600 else 15)
                owner.select_option('Amy');expect(owner).to_be_disabled();expect(owner).to_have_value('Zoe')
                assert len(held)==1;accept(calls[-1]['p_data']);held.pop().fulfill(json=snap)
                expect(owner).to_be_enabled();expect(owner).to_have_value('Amy');assert state['notes']['a']=='Keep note';assert state['overrides']=={'a:owner':'Amy'}
                assert page.locator('#tbody tr').first.get_attribute('data-company')=='a'
                page.fill('#search','Zoe');expect(page.locator('#tbody tr')).to_have_count(0)
                page.fill('#search','Amy');expect(page.locator('#tbody tr')).to_have_count(2);page.fill('#search','')
                page.click('[data-select="a"]');expect(page.locator('#events')).to_contain_text('Zoe → Amy')
                page.reload();expect(owner).to_have_value('Amy')
                mode['kind']='conflict';owner.select_option('Unassigned');expect(owner).to_have_value('Zoe');expect(page.locator('#message')).to_contain_text('conflict')
                mode['kind']='fail';owner.select_option('Amy');expect(page.locator('#message')).to_contain_text('not confirmed');expect(owner).to_have_value('Zoe')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert page.locator('.tablewrap').evaluate('(e)=>e.scrollWidth<=e.clientWidth')
                OUT.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(OUT/f'synthetic-owner-{width}.png'),full_page=True)
                mode['kind']='hold';owner.select_option('Amy');expect(owner).to_be_disabled();page.click('#account');page.click('#logout');expect(page.locator('#login')).to_be_visible();held.pop().fulfill(json=snap);page.wait_for_timeout(80);expect(page.locator('#tbody')).to_be_empty();page.close()
            # A replacement identity must not receive the prior identity's held owner result.
            state['overrides']={};state['versions']={};mode['kind']='hold'
            page=browser.new_page();page.route('**/rest/v1/rpc/*',rpc);page.add_init_script("localStorage.setItem('360-year-end-token-v1','old')")
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            owner=page.get_by_role('combobox',name='Responsible person for Alpha',exact=True);expect(owner).to_have_value('Zoe');owner.select_option('Amy');expect(owner).to_be_disabled()
            stale=json.loads(json.dumps(snap));state['overrides']={'a:owner':'Unassigned'}
            page.evaluate("() => {localStorage.setItem('360-year-end-token-v1','replacement');window.dispatchEvent(new StorageEvent('storage',{key:'360-year-end-token-v1',newValue:'replacement',storageArea:localStorage}))}")
            expect(owner).to_have_value('Unassigned');held.pop().fulfill(json=stale);page.wait_for_timeout(80);expect(owner).to_have_value('Unassigned');expect(owner).to_be_enabled();page.close()
            browser.close()
    finally:server.shutdown()
    print('PASS: owner roster, selected owner, held confirmed-only CAS payload, shared reload, sorting/search, audit from/to, conflict, uncertain recovery, logout stale response, all 3 viewports; no backend mutations')
if __name__=='__main__':run()
