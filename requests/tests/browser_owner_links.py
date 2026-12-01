"""Synthetic owner DOM acceptance; isolated Chromium, no network or live identity."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'app.js').read_text(encoding='utf-8')
CSS = (ROOT / 'style.css').read_text(encoding='utf-8')
FIXTURE = """() => {
window.calls=[];window.copied=[];window.identity='b605d98f-498e-4a94-94cf-e055ed2b5fcc';
const base={recipient:'Synthetic recipient',updated_at:'2026-12-01T12:00:00Z',version:1,columns:[{key:'s',label:'Source',editable:false},{key:'a',label:'Answer',editable:true}],rows:[{id:'r',cells:{s:'Original source'}}],answers:{r:{a:'Preserved response'}},attachments:[{id:'synthetic-file',row_id:'r',name:'evidence.pdf',status:'ready',path:'synthetic/evidence.pdf'}]};
window.fixtures=[{...base,id:'11111111-1111-1111-1111-111111111111',title:'Open fixture',status:'open',recipient_token:'a'.repeat(64)},{...base,id:'22222222-2222-2222-2222-222222222222',title:'Submitted fixture',status:'submitted',recipient_token:'b'.repeat(64)},{...base,id:'33333333-3333-3333-3333-333333333333',title:'Closed fixture',status:'closed',recipient_token:'c'.repeat(64)}];
window.original=JSON.stringify(fixtures.map(({status,...r})=>r));
Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>copied.push(value)}});
window.Shared360Session={current:async()=>({user:{id:identity}}),client:{rpc:async(name,p)=>{calls.push({name,...p});if(name!=='req_owner')throw Error('Unexpected RPC');const r=fixtures.find(r=>r.id===p.p_id);let data;if(p.p_action==='list_links')data=fixtures;else if(p.p_action==='list')data=fixtures.map(({recipient_token,...r})=>r);else if(p.p_action==='get')data=r;else if(p.p_action==='link')data={id:r.id,token:r.recipient_token};else if(p.p_action==='close'){r.status='closed';data=r;}else if(p.p_action==='reopen'){r.status='open';data=r;}else throw Error('Unexpected mutation');return {data:structuredClone(data)};}}};
} """

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width':1280,'height':900})
    errors=[]
    page.on('pageerror', lambda e: errors.append(str(e)))
    def route(request):
        if request.request.url.startswith('https://fixture.invalid/requests/'):
            request.fulfill(status=200, content_type='text/html', body='<html><head></head><body><main id="app"></main><p id="notice"></p></body></html>')
        else:
            request.abort()
    page.route('**/*', route)
    page.goto('https://fixture.invalid/requests/?request=not-an-id')
    page.evaluate(FIXTURE)
    page.add_style_tag(content=CSS)
    page.add_script_tag(content=APP)
    page.evaluate('Requests360.boot()')
    cards=page.locator('.request-card')
    assert cards.count()==2, 'Active must exclude Closed but include Submitted'
    assert page.get_by_role('button',name='Email request',exact=True).count()==2
    assert cards.filter(has=page.get_by_role('heading',name='Open fixture',exact=True)).get_by_role('button',name='Email request',exact=True).is_enabled()
    assert cards.filter(has=page.get_by_role('heading',name='Submitted fixture',exact=True)).get_by_role('button',name='Email request',exact=True).is_disabled()
    assert page.get_by_role('button',name='Active (2)',exact=True).count()==1
    assert page.get_by_role('button',name='Closed (1)',exact=True).count()==1
    card=cards.filter(has=page.get_by_role('heading',name='Open fixture',exact=True))
    link=card.get_by_role('textbox',name='Recipient link',exact=True)
    canonical='https://jonj360.github.io/apps/requests/#task='+'a'*64
    assert link.input_value()==canonical
    assert link.get_attribute('readonly') is not None
    before=page.evaluate('calls.length')
    card.get_by_role('button',name='Copy recipient link',exact=True).click()
    page.wait_for_function('copied.length===1')
    assert page.evaluate('calls.length')==before, 'Row Copy must not call a mutation or rotate'
    assert page.evaluate('copied[0]')==canonical
    card.get_by_role('button',name='Open request',exact=True).click()
    page.get_by_role('button',name='Copy recipient link',exact=True).click()
    page.wait_for_function('copied.length===2')
    assert page.evaluate('copied[1]')==canonical
    assert page.evaluate('calls.at(-1).p_action')=='link'
    assert page.get_by_role('button',name='Move to Closed',exact=True).count()==1
    page.on('dialog',lambda dialog: dialog.dismiss())
    rotate_before=page.evaluate('calls.length')
    page.get_by_role('button',name='Rotate private link',exact=True).click()
    assert page.evaluate('calls.length')==rotate_before, 'Cancelled explicit rotate must not call RPC'
    page.get_by_role('button',name='All requests',exact=True).click()
    page.get_by_role('combobox',name='Filter requests by status').select_option('submitted')
    assert cards.count()==1 and cards.inner_text().find('Submitted fixture')>=0
    assert page.get_by_role('combobox').locator('option[value="closed"]').count()==0
    cards.filter(has=page.get_by_role('heading',name='Submitted fixture',exact=True)).get_by_role('button',name='Open request',exact=True).click()
    assert page.get_by_role('button',name='Move to Closed',exact=True).count()==1, 'Submitted detail must support close without reopening first'
    assert page.get_by_role('button',name='Reopen task',exact=True).count()==1
    page.get_by_role('button',name='All requests',exact=True).click()
    page.get_by_role('combobox').select_option('all')
    card=cards.filter(has=page.get_by_role('heading',name='Open fixture',exact=True))
    card.get_by_role('button',name='Move to Closed',exact=True).click()
    page.get_by_role('button',name='Active (1)',exact=True).wait_for()
    assert cards.count()==1
    page.get_by_role('button',name='Closed (2)',exact=True).click()
    assert cards.count()==2
    card=cards.filter(has=page.get_by_role('heading',name='Open fixture',exact=True))
    card.get_by_role('button',name='Copy recipient link',exact=True).click()
    page.wait_for_function('copied.length===3')
    assert page.evaluate('copied[2]')==canonical
    card.get_by_role('button',name='Move to Active',exact=True).click()
    page.get_by_role('button',name='Closed (1)',exact=True).wait_for()
    assert cards.count()==1, 'Refresh must preserve Closed batch'
    page.get_by_role('button',name='Active (2)',exact=True).click()
    assert cards.count()==2
    assert page.evaluate('JSON.stringify(fixtures.map(({status,...r})=>r))===original')
    assert page.evaluate('calls.every(c=>["list_links","get","link","close","reopen"].includes(c.p_action))')
    assert page.evaluate('localStorage.length===0 && sessionStorage.length===0')
    import os
    if os.environ.get('REQUESTS_SCREENSHOT_DIR'):
        folder=Path(os.environ['REQUESTS_SCREENSHOT_DIR']);folder.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(folder/'requests-owner-desktop.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    if os.environ.get('REQUESTS_SCREENSHOT_DIR'):
        page.screenshot(path=str(folder/'requests-owner-mobile.png'),full_page=True)
    assert page.locator('a[href*="apps/"]').count()==0
    page.evaluate("identity='wrong-owner'; calls=[]")
    page.evaluate('Requests360.boot()')
    assert page.get_by_role('heading',name='Access restricted').count()==1
    assert page.evaluate('calls.length')==0
    # Recipient bootstrap remains task-only, even when a shared owner session exists.
    page.evaluate("""() => {
      calls=[]; window.supabase={createClient:(url,key,options)=>{
        if(options.auth.persistSession!==false)throw Error('Recipient session persistence');
        return {rpc:async(name,p)=>{calls.push({name});if(name!=='req_public_read')throw Error('Owner RPC in recipient flow');return {data:fixtures[0]};}};
      }};
      history.replaceState(null,'','#task='+'a'.repeat(64));
    }""")
    page.evaluate('Requests360.boot()')
    assert page.get_by_role('heading',name='Open fixture',exact=True).count()==1
    assert page.get_by_role('button',name='All requests',exact=True).count()==0
    assert page.get_by_role('button',name='Copy recipient link',exact=True).count()==0
    assert page.locator('a').count()==0
    assert page.evaluate("calls.length===1 && calls[0].name==='req_public_read'")
    assert page.evaluate('localStorage.length===0 && sessionStorage.length===0')
    assert not errors, errors
    browser.close()
print(json.dumps({'result':'PASS','scope':'synthetic owner DOM only; intercepted fixture RPC; no production requests','checks':['canonical readonly row links','copy no RPC/rotation','detail link RPC','Active/Closed counts and filtering','close/reopen preserves content and selected batch','stable links after close','no token storage','mobile no page overflow','wrong-owner denies RPC','no page errors']}))
