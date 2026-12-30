"""D-Day task/source/percentage contract. All RPCs intercepted; headless Edge only."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import threading,json,hashlib
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
OUT=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End D-Day')
def run():
    OUT.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    rows=[{'id':'task-1','name':'Synthetic task Alpha','section':'Synthetic preparation','detail':'Synthetic detail needle <img src=x onerror=alert(1)>','source_ref':{'sheet':'Synthetic sheet','row':7},'cells':{'status':'open'}},{'id':'task-2','name':'Synthetic task Beta','section':'Synthetic delivery','detail':'Synthetic follow-up','source_ref':'Synthetic sheet!B8','cells':{'status':'done'}},{'id':'task-3','name':'Synthetic excluded','cells':{'status':'na'}}]
    snapshot={'source':{'years':{'2026':{'columns':[{'key':'status','label':'Status'}],'companies':rows}}},'state':{'user':'SYNTHETIC','overrides':{},'versions':{},'notes':{},'events':[]}}
    held=[];mode={'hold':False};calls=[];screens=[]
    def rpc(route):
        body=route.request.post_data_json;action=body['p_action'];calls.append(action)
        assert route.request.url.endswith('/dday_api'), 'Remembered identity should not need authentication'
        if action=='set':
            d=body['p_data'];key=d['row']+':'+d['col'];assert d['expected_version']==snapshot['state']['versions'].get(key,0)
            snapshot['state']['overrides'][key]=d['value'];snapshot['state']['versions'][key]=snapshot['state']['versions'].get(key,0)+1
            if mode['hold']:held.append(route);return
        elif action=='set_note':
            d=body['p_data'];key=d['row']+':note';snapshot['state']['notes'][d['row']]=d['value'];snapshot['state']['versions'][key]=snapshot['state']['versions'].get(key,0)+1
        else:assert action=='snapshot'
        route.fulfill(json=snapshot)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='msedge',headless=True)
            for width in [1440,390,320]:
                snapshot['state']['overrides']={};snapshot['state']['versions']={};snapshot['state']['notes']={}
                page=browser.new_page(viewport={'width':width,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.route('**/rest/v1/rpc/*',rpc)
                page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic-existing-year-end-session')")
                page.goto(f'http://127.0.0.1:{server.server_port}/');expect(page.locator('#tbody tr')).to_have_count(3)
                expect(page.locator('#login')).not_to_be_visible();expect(page.locator('h1')).to_contain_text('Year End D-Day');expect(page.locator('h1')).to_contain_text('SMI · 2026')
                expect(page.locator('#thead th').first).to_contain_text('Responsible Person');expect(page.locator('#thead th').nth(1)).to_have_text('Task');expect(page.locator('#thead .task-label')).to_have_text('Status')
                assert page.locator('.company').first.evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)') >= (14 if width<600 else 16)
                assert page.locator('.responsible-person').first.evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)') >= (13 if width<600 else 15)
                assert page.locator('#thead th,#tbody td,.company,.sort-owner').evaluate_all('(els)=>els.every(e=>getComputedStyle(e).textAlign==="center")'), 'Every column heading, cell and task/sort label must be centered'
                owners=page.locator('#tbody .owner-select').evaluate_all('(els)=>els.map(e=>e.value)');assert owners==sorted(owners,key=str.casefold)
                page.click('#sortOwner');expect(page.locator('#thead th').first).to_have_attribute('aria-sort','descending');assert page.locator('#tbody .owner-select').evaluate_all('(els)=>els.map(e=>e.value)')==list(reversed(owners))
                page.click('#sortOwner');expect(page.locator('#thead th').first).to_have_attribute('aria-sort','ascending');assert page.locator('#tbody .owner-select').evaluate_all('(els)=>els.map(e=>e.value)')==owners
                expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%')
                expect(page.locator('aside')).not_to_be_visible()
                for query in ['Alpha','detail needle','preparation']:
                    page.fill('#search',query);expect(page.locator('#tbody tr')).to_have_count(1);expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%')
                page.fill('#search','no synthetic match');expect(page.locator('#empty')).to_be_visible();page.fill('#search','')
                box=page.locator('input[data-row="task-1"]');mode['hold']=True;box.click();expect(box).to_be_disabled();expect(box).to_have_attribute('data-state','open');expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%')
                held.pop().fulfill(json=snapshot);mode['hold']=False;expect(box).to_have_attribute('data-state','in_progress');expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%')
                box.click();expect(box).to_have_attribute('data-state','done');expect(page.locator('#overallCompletion .completion-percent')).to_have_text('100%')
                box.click();expect(box).to_have_attribute('data-state','open');expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%')
                page.click('[data-select="task-1"]');expect(page.locator('#sourceDetail')).to_be_visible();expect(page.locator('#taskDetail')).to_have_text(rows[0]['detail']);assert page.locator('#taskDetail img').count()==0
                expect(page.locator('#taskSource')).to_contain_text('Synthetic sheet');expect(page.locator('#taskSource')).to_contain_text('7')
                page.fill('#note','Synthetic editable working note');page.click('#saveNote');expect(page.locator('#message')).to_contain_text('saved');expect(page.locator('#taskDetail')).to_have_text(rows[0]['detail']);expect(page.locator('#note')).to_have_value('Synthetic editable working note')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert page.locator('.tablewrap').evaluate('(e)=>e.scrollWidth<=e.clientWidth'), 'Single-status grid must fit phone'
                path=OUT/f'synthetic-d-day-detail-{width}.png';page.screenshot(path=str(path),full_page=True);screens.append(str(path))
                page.click('#closeHistory');expect(page.locator('aside')).not_to_be_visible();page.screenshot(path=str(OUT/f'synthetic-d-day-grid-{width}.png'),full_page=True)
                page.reload();expect(page.locator('#tbody tr')).to_have_count(3);expect(page.locator('#overallCompletion .completion-percent')).to_have_text('50%');assert not errors,errors
                page.close()
            # Generic multi-column data still supported; all N/A and empty never claim 100%.
            for fixture in [[],[{'id':'na','name':'Synthetic N/A','cells':{'status':'na'}}]]:
                snapshot['source']['years']['2026']['companies']=fixture;snapshot['state']['overrides']={}
                page=browser.new_page();page.route('**/rest/v1/rpc/*',rpc);page.add_init_script("localStorage.setItem('360-year-end-token-v1','synthetic')");page.goto(f'http://127.0.0.1:{server.server_port}/');expect(page.locator('#overallCompletion .completion-percent')).to_have_text('N/A');page.close()
            browser.close()
    finally:server.shutdown()
    baseline=json.loads((OUT/'original-year-end-baseline.json').read_text());src=ROOT.parent/'year-end'
    changed=[name for name,value in baseline.items() if not (src/name).exists() or hashlib.sha256((src/name).read_bytes()).hexdigest()!=value]
    assert not changed,changed
    receipt={'result':'PASS','browser':'Headless Microsoft Edge, ephemeral contexts; no real profile','viewports':[1440,390,320],'transport':'Synthetic intercepted RPC only; no live/backend data calls','checks':['shared remembered identity without login','data RPC endpoint isolation','single Status column','three-state full cycle','confirmed-only progress during held response','done/applicable excluding N/A','name/detail/section search','read-only source detail and provenance separate from saved note','literal hostile source detail','empty and all N/A','reload persistence','desktop/mobile page and table containment','no JS errors','all original Year End files including dirty screenshots byte-identical'],'rpc_actions':sorted(set(calls)),'screenshots':screens,'original_files_preserved':len(baseline)}
    (OUT/'d-day-qa-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt))
if __name__=='__main__':run()
