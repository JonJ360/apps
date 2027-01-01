"""Synthetic intercepted browser test; never claim owner authenticated proof."""
import json,os,threading,functools,http.server
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=os.environ.get('YEC_TEST_URL',f'http://127.0.0.1:{server.server_port}/year-end/')
source={'years':{'2026':{'columns':[{'key':'G','label':'Paid In Capital'},{'key':'financials_complete','label':'Financials Complete'}],'companies':[{'id':'4','name':'SYNTHETIC COMPANY','cells':{'G':'done','financials_complete':'open'}}]}}}
snapshot={'source':source,'state':{'user':'JONJ','overrides':{},'versions':{},'notes':{},'events':[]}}
A='a'*64;B='b'*64
financial={'task_g_version':7,'document_id':'11111111-1111-4111-8111-111111111111','revision':1,'current':True,'versions':[{'id':'11111111-1111-4111-8111-111111111111','export_version':'SYNTHETIC v1','source_as_of':'2027-01-01','current':True}],'document':{'company_id':'4','year':2026,'company':'SYNTHETIC COMPANY','scope':'SYNTH|branch02','scope_note':'Synthetic segment 02; shared residual excluded','source_as_of':'2027-01-01','cutoff':'2026-12-31','preliminary':True,'export_version':'SYNTHETIC v1','accounts':[{'key':A,'required_task':'','balance':'10','number':'001'},{'key':B,'required_task':'G','balance':'20','number':'286'}],'balance':[{'id':'cash','type':'account','label':'SYNTHETIC CASH','number':'001','values':{'current_balance':'10','prior_balance':'9'},'accounts':[A],'reviewable':True},{'id':'capital','type':'account','label':'SYNTHETIC CAPITAL','number':'286','values':{'current_balance':'20'},'accounts':[B],'reviewable':True},{'id':'all','type':'section','label':'SYNTHETIC TOTAL','values':{'current_balance':'30'},'accounts':[A,B],'reviewable':True}],'income':[{'id':'rev','row_type':'account','label':'SYNTHETIC REVENUE','values':{'current_ytd':'100'}}]},'reviews':[{'account_key':A,'effective_reviewed':False},{'account_key':B,'effective_reviewed':False}],'events':[]}
requests=[];hold=False;deny=False;denySave=False;expireSave=False
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
        body=r.request.post_data_json;action=body['p_action'];requests.append((r.request.url,body))
        if r.request.url.endswith('yec_financial_api'):
            if action=='review' and denySave==2:r.fulfill(status=403,content_type='text/html',body='<html>Forbidden</html>');return
            if deny or (action=='review' and (denySave or expireSave)):r.fulfill(status=403,json={'code':'28000' if expireSave else '42501','message':'Year-End session expired' if expireSave else 'Private financial review requires JONJ'});return
            if action=='review':
                data=body['p_data'];row=next(x for x in financial['document']['balance'] if x['id']==data['row_id'])
                assert data['expected_revision']==financial['revision'];financial['revision']+=1
                for rev in financial['reviews']:
                    if rev['account_key'] in row['accounts']:rev.update(effective_reviewed=data['reviewed'],actor='JONJ',reviewed_at='2027-01-01T15:00:00Z',task_key=data.get('task_key',''),evidence=data.get('evidence',''))
            r.fulfill(json=financial);return
        if action=='login':r.fulfill(json={'token':'synthetic-browser-only','user':'JONJ'});return
        if action=='logout':r.fulfill(json={'signed_out':True});return
        r.fulfill(json=snapshot)
    page.route('**/rest/v1/rpc/*',route);page.goto(url);page.locator('#username').fill('JONJ');page.locator('#password').fill('synthetic-only');page.locator('#signIn').click();page.locator('#tbody tr').wait_for()
    assert page.locator('#financialReviewOpen').count()==1,'Financial review entry point missing'
    page.locator('#financialReviewOpen').click()
    try:page.locator('#financialRows tr').first.wait_for(timeout=5000)
    except Exception:
        print({'errors':errors,'financialError':page.locator('#financialError').inner_text(),'disclosure':page.locator('#financialDisclosure').inner_text(),'requests':[u for u,b in requests]});raise
    assert 'PRELIMINARY' in page.locator('#financialDisclosure').inner_text()
    assert 'segment 02' in page.locator('#financialDisclosure').inner_text()
    assert page.locator('#financialRows tr.reviewed').count()==0
    page.on('dialog',lambda d:d.accept('Synthetic owner allocation reconciliation source evidence') if d.type=='prompt' else d.accept())
    page.locator('[data-review-row="cash"]').click();page.wait_for_function("document.querySelectorAll('#financialRows tr.reviewed').length===1")
    assert page.locator('#financialRows tr[data-row-id="cash"] td').count()>=4
    assert page.locator('#financialRows tr[data-row-id="all"]').get_attribute('class')!='reviewed'
    page.locator('[data-review-row="capital"]').click();page.wait_for_function("document.querySelectorAll('#financialRows tr.reviewed').length===3")
    capital=[b for u,b in requests if b['p_action']=='review' and b['p_data']['row_id']=='capital'][-1]
    assert capital['p_data']['task_key']=='G' and capital['p_data']['evidence'].startswith('Synthetic') and capital['p_data']['expected_task_version']==7
    assert page.locator('input[data-col="financials_complete"]').get_attribute('data-state')=='open'
    assert not any(b['p_action']=='set' for u,b in requests)
    page.locator('[data-review-row="cash"]').click();page.wait_for_function("document.querySelectorAll('#financialRows tr.reviewed').length===1")
    page.locator('#financialStatement').select_option('income');assert 'SYNTHETIC REVENUE' in page.locator('#financialRows').inner_text();assert page.locator('[data-review-row]').count()==0
    page.locator('#financialStatement').select_option('balance')
    evidence=Path(os.environ.get('YEC_EVIDENCE',str(Path(os.environ['TMPDIR'])/'yec-financial-ui')));evidence.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(evidence/'synthetic-desktop.png'))
    for width in [390,320]:
        page.set_viewport_size({'width':width,'height':850});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.locator('#financialReview').evaluate('(e)=>e.getBoundingClientRect().right<=innerWidth')
        page.screenshot(path=str(evidence/f'synthetic-{width}.png'))
    assert page.locator('#financialRows tr[data-row-id="capital"] td').evaluate_all("els=>els.every(e=>getComputedStyle(e).backgroundColor==='rgb(215, 239, 220)')"),'Entire reviewed row must be green'
    assert page.evaluate("Object.keys(localStorage).every(k=>k==='360-year-end-token-v1')"),'No financial data persisted in storage'
    denySave=True;page.locator('[data-review-row="cash"]').click();page.wait_for_function("document.querySelector('#financialRows').children.length===0",timeout=5000)
    assert page.evaluate('financialState===null'),'Denied SAVE purges in-memory financial snapshot'
    assert page.locator('#financialHistory').inner_text()=='' and page.locator('#financialVersion option').count()==0
    assert page.locator('#tbody tr').count()==1 and page.evaluate("!!localStorage.getItem('360-year-end-token-v1')"),'Owner-feature denial preserves ordinary checklist/session'
    denySave=False;page.locator('#financialReviewClose').click();page.locator('#financialReviewOpen').click();page.locator('#financialRows tr').first.wait_for()
    denySave=2;page.locator('[data-review-row="cash"]').click();page.wait_for_function("document.querySelector('#financialRows').children.length===0",timeout=5000)
    assert page.evaluate('financialState===null') and page.locator('#tbody tr').count()==1,'Non-JSON403 also purges financials, preserving ordinary checklist'
    denySave=False;page.locator('#financialReviewClose').click();page.locator('#financialReviewOpen').click();page.locator('#financialRows tr').first.wait_for()
    page.locator('#financialReviewClose').click();deny=True;page.locator('#financialReviewOpen').click();page.wait_for_function("document.querySelector('#financialError').textContent.includes('JONJ')");assert page.locator('#financialRows').inner_text()==''
    deny=False;page.locator('#financialRefresh').click();page.locator('#financialRows tr').first.wait_for()
    financial['current']=False;financial['versions'][0]['current']=False;page.locator('#financialRefresh').click();page.wait_for_function("document.querySelector('#financialDisclosure').textContent.includes('Historical')");assert all(b.is_disabled() for b in page.locator('[data-review-row]').all()),'Historical source is read-only'
    financial['current']=True;financial['versions'][0]['current']=True
    page.locator('#financialReviewClose').click();page.locator('#account').click();page.locator('#logout').click();page.locator('#login').wait_for(state='visible');assert page.locator('#financialRows').inner_text()==''
    page.locator('#username').fill('JONJ');page.locator('#password').fill('synthetic-only');page.locator('#signIn').click();page.locator('#tbody tr').wait_for();page.locator('#financialReviewOpen').click();page.locator('#financialRows tr').first.wait_for()
    expireSave=True;page.locator('[data-review-row="cash"]').click();page.wait_for_function("document.querySelector('#login').open",timeout=5000)
    assert page.locator('#financialRows').inner_text()=='' and page.locator('#tbody').inner_text()==''
    assert page.evaluate("!localStorage.getItem('360-year-end-token-v1')"),'Expired financial SAVE purges expired shared session'
    assert not errors,errors
    print(json.dumps({'passed':True,'viewports':[1440,390,320],'proof':'synthetic intercepted transport only','requests':len(requests),'errors':errors}))
    browser.close()
server.shutdown()
