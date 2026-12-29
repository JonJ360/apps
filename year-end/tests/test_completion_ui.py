"""Completion UI contract: intercepted synthetic RPC; never writes app data."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import threading, os, json
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
OUT=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End Close Design/Progress Indicators Release')
def run():
    OUT.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    columns=[{'key':str(i),'label':'Depreciation entries' if i==11 else f'Task {i}'} for i in range(12)]
    companies=[{'id':str(r),'name':f'Synthetic Company {r:02}', 'cells':{str(c):('na' if c==11 else ['open','in_progress','done','na'][(r+c)%4]) for c in range(12)}} for r in range(24)]
    snapshot={'source':{'years':{'2026':{'columns':columns,'companies':companies}}},'state':{'user':'SYNTHETIC','overrides':{},'versions':{},'notes':{},'events':[]}}
    mode={'hold':False,'conflict':False}; held=[];calls=[]
    def rpc(route):
        b=route.request.post_data_json; calls.append(b['p_action'])
        assert b['p_action'] in ('snapshot','set')
        if b['p_action']=='set':
            if mode['conflict']:return route.fulfill(status=409,json={'message':'Synthetic conflict'})
            d=b['p_data'];key=d['row']+':'+d['col'];snapshot['state']['overrides'][key]=d['value'];snapshot['state']['versions'][key]=snapshot['state']['versions'].get(key,0)+1
            if mode['hold']:held.append(route);return
        route.fulfill(json=snapshot)
    def stats():
        values=[snapshot['state']['overrides'].get(r['id']+':'+c['key'],r['cells'][c['key']]) for r in companies for c in columns]
        a=sum(v!='na' for v in values);d=values.count('done');return d,a,(d*100//a if a else None)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='msedge',headless=True)
            for width in (1440,390,320):
                page=browser.new_page(viewport={'width':width,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.route('**/rest/v1/rpc/yec_api',rpc)
                page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic')")
                page.goto(os.environ.get('YEC_TEST_URL',f'http://127.0.0.1:{server.server_port}/'))
                expect(page.locator('#tbody tr')).to_have_count(24)
                expect(page.locator('#overallCompletion')).to_be_visible()
                assert page.locator('#thead .completion-meter').count()==12
                expect(page.locator('#overallCompletion')).to_contain_text('All companies · 2026')
                def check():
                    d,a,pct=stats();expect(page.locator('#overallCompletion .completion-percent')).to_have_text('N/A' if pct is None else f'{pct}%')
                    if a:
                        expect(page.locator('#overallCompletion progress')).to_have_attribute('value',str(d));expect(page.locator('#overallCompletion progress')).to_have_attribute('max',str(a))
                check()
                expect(page.locator('#thead th').nth(12)).to_contain_text('N/A');assert page.locator('#thead th').nth(12).locator('progress').count()==0
                for i in range(11):
                    vals=[snapshot['state']['overrides'].get(r['id']+':'+str(i),r['cells'][str(i)]) for r in companies];a=sum(v!='na' for v in vals);d=vals.count('done')
                    meter=page.locator('#thead th').nth(i+1);expect(meter.locator('.completion-percent')).to_have_text(f'{d*100//a}%');expect(meter.locator('progress')).to_have_attribute('aria-valuetext',f'All companies · 2026 · {columns[i]["label"]} · {d} of {a} applicable tasks done; N/A excluded. Orange is unfinished.')
                page.fill('#search','Company 00');expect(page.locator('#tbody tr')).to_have_count(1);check()
                page.fill('#search','nothing matches');expect(page.locator('#tbody tr')).to_have_count(0);check();page.fill('#search','')
                page.check('#incomplete');check();page.uncheck('#incomplete')
                if width==1440:
                    box=page.locator('input[data-row="0"][data-col="0"]');before=page.locator('#overallCompletion .completion-percent').inner_text();mode['hold']=True
                    box.click();expect(box).to_be_disabled();expect(page.locator('#overallCompletion .completion-percent')).to_have_text(before)
                    held.pop().fulfill(json=snapshot);mode['hold']=False;expect(box).to_have_attribute('data-state','in_progress');check()
                    box.click();expect(box).to_have_attribute('data-state','done');check()
                    mode['conflict']=True;box.click();expect(page.locator('#message')).to_contain_text('conflict',ignore_case=True);expect(box).to_have_attribute('data-state','done');check();mode['conflict']=False
                    snapshot['state']['overrides']['0:0']='open';page.click('#refresh');expect(box).to_have_attribute('data-state','open');check()
                    snapshot['state']['overrides']['0:0']='done';page.evaluate('window.dispatchEvent(new Event("focus"))');expect(box).to_have_attribute('data-state','done');check()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                bounds=page.locator('#overallCompletion').bounding_box();assert abs(bounds['x']+bounds['width']/2-width/2)<3
                expect(page.locator('aside')).not_to_be_visible()
                page.screenshot(path=str(OUT/f'synthetic-progress-{width}.png'),full_page=True)
                page.reload();expect(page.locator('#tbody tr')).to_have_count(24);check();assert not errors,errors
                page.close()
            # All N/A and empty snapshots must not claim 100% or draw an indeterminate bar.
            for rows in ([{'id':'x','name':'All N/A','cells':{str(i):'na' for i in range(12)}}],[]):
                snapshot['source']['years']['2026']['companies']=rows;snapshot['state']['overrides']={}
                page=browser.new_page();page.route('**/rest/v1/rpc/yec_api',rpc);page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic')");page.goto(os.environ.get('YEC_TEST_URL',f'http://127.0.0.1:{server.server_port}/'))
                expect(page.locator('#overallCompletion .completion-percent')).to_have_text('N/A');assert page.locator('#overallCompletion progress,#thead progress').count()==0;page.close()
            browser.close()
    finally:server.shutdown()
    receipt={'result':'PASS','transport':'Intercepted synthetic RPC only; no production data writes','viewports':[1440,390,320],'companies':24,'columns':12,'checks':['weighted percentages','per-column counts and accessible labels','N/A and empty','search/unfinished retain all-company scope','confirmed-only pending','orange zero credit','success update','conflict reconciliation','refresh and focus remote update','reload','top-center geometry','no page overflow or JS errors','details remain collapsed'],'year_switch':'Not applicable: existing app supports 2026 only; unchanged'}
    (OUT/'browser-results.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt))
if __name__=='__main__':run()
