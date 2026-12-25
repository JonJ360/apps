"""Synthetic intercepted-RPC three-state contract; never writes production."""
from pathlib import Path
import json,threading,copy
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
def run():
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)));threading.Thread(target=server.serve_forever,daemon=True).start()
 source={'years':{'2026':{'columns':[{'key':'F','label':'Distribution'},{'key':'I','label':'Depreciation'}],'companies':[{'id':'4','name':'Synthetic Alpha','cells':{'F':'open','I':'na'}},{'id':'6','name':'Synthetic Beta','cells':{'F':'done','I':'done'}}]}}}
 state={'user':'TESTER','overrides':{},'versions':{},'notes':{},'events':[]};calls=[];mode={'fail':False}
 def rpc(route):
  b=route.request.post_data_json;a=b['p_action'];d=b['p_data']
  if a=='login':return route.fulfill(json={'token':'synthetic-test'})
  if a=='logout':return route.fulfill(json={'signed_out':True})
  if a=='set':
   calls.append(copy.deepcopy(d))
   if mode['fail']:return route.fulfill(status=409,json={'message':'Conflict'})
   k=d['row']+':'+d['col'];assert d['expected_version']==state['versions'].get(k,0);assert d['value'] in ['open','in_progress','done'];state['overrides'][k]=d['value'];state['versions'][k]=state['versions'].get(k,0)+1
  return route.fulfill(json={'source':source,'state':state})
 try:
  with sync_playwright() as p:
   browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/rest/v1/rpc/yec_api',rpc)
   page.goto(f'http://127.0.0.1:{server.server_port}/');expect(page.locator('#login')).to_be_visible();page.fill('#username','TESTER');page.fill('#password','synthetic');page.click('#signIn');expect(page.locator('#tbody tr')).to_have_count(2)
   box=page.locator('input[data-row="4"][data-col="F"]');box.click();expect(box).to_have_attribute('data-state','in_progress');expect(box).to_have_attribute('aria-checked','mixed');assert calls[-1]['value']=='in_progress';expect(box).to_be_checked()
   assert box.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(217, 119, 6)';assert '%23fff' in box.evaluate('(e)=>getComputedStyle(e).backgroundImage')
   page.check('#incomplete');expect(page.locator('#tbody tr')).to_have_count(1);page.uncheck('#incomplete');box.focus();box.press('Space');expect(box).to_have_attribute('data-state','done');assert calls[-1]['value']=='done';assert box.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(22, 112, 80)'
   mode['fail']=True;box.click();expect(page.locator('#message')).to_contain_text('conflict',ignore_case=True);expect(box).to_have_attribute('data-state','done');mode['fail']=False
   box.click();expect(box).to_have_attribute('data-state','open');expect(box).not_to_be_checked();assert calls[-1]['value']=='open'
   assert page.locator('input[data-row="4"][data-col="I"]').count()==0;expect(page.locator('.na')).to_have_count(1)
   box.click();expect(box).to_have_attribute('data-state','in_progress');page.reload();expect(box).to_have_attribute('data-state','in_progress');expect(page.locator('#summary')).to_contain_text('1 in process')
   out=Path('C:/Users/jonj/OneDrive/Hermes/Documents/Year End Close Design/Three State Release');out.mkdir(exist_ok=True)
   page.screenshot(path=str(out/'Synthetic desktop.png'));page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(out/'Synthetic mobile.png'))
   page.click('#account');page.click('#logout');expect(page.locator('#login')).to_be_visible();expect(page.locator('#tbody')).to_be_empty();assert not errors,errors;browser.close()
 finally:server.shutdown()
 print('PASS: blank/orange-white-check/green-white-check; cycle; keyboard; CAS version transport; conflict; unfinished includes in-process; reload; N/A immutable; mobile bounds; logout; no JS errors. Synthetic RPC only.')
if __name__=='__main__':run()
