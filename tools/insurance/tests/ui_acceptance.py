"""Synthetic Edge acceptance only; no live credentials or network."""
import argparse,json,threading,http.server,functools,hashlib,zipfile,io
from pathlib import Path
from playwright.sync_api import sync_playwright
import pymupdf
parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
root=Path(__file__).resolve().parents[3]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start();origin='http://127.0.0.1:'+str(server.server_port)
pdf=pymupdf.open();p=pdf.new_page();p.insert_text((60,60),'SYNTHETIC insurance evidence - not a real policy');pdfbytes=pdf.tobytes();h=hashlib.sha256(pdfbytes).hexdigest()
owner='b605d98f-498e-4a94-94cf-e055ed2b5fcc';cid='11111111-1111-4111-8111-111111111111';pid='22222222-2222-4222-8222-222222222222';lid='33333333-3333-4333-8333-333333333333';did='44444444-4444-4444-8444-444444444444';eid='55555555-5555-4555-8555-555555555555'
def r(id,data,**more):return dict(id=id,data=data,version=1,archived=False,**more)
fixtures={'cc_entities':[r(cid,{'legal_name':'Synthetic Company LLC','source':'Synthetic fixture'})],'cc_documents':[],'asset_documents':[]}
for k in ['policies','policy_entities','documents','document_links','terms','requests','associations','company_reviews','entity_maps','activity']:fixtures['ins_'+k]=[]
fixtures['ins_policies']=[r(pid,{'policy_type':'Synthetic Commercial Auto','policy_number':'SYNTHETIC-ONLY','carrier':'Synthetic Carrier','broker':'Synthetic Agency','agent':'Synthetic Agent','contact':'agent@example.test','starts_on':'2026-01-01','ends_on':'2027-01-01','issuance':'issued documentary evidence','source':'Synthetic p1','reviewed_on':'2026-12-04'})]
fixtures['ins_policy_entities']=[r(lid,{'policy_id':pid,'entity_id':cid,'named_insured':'Synthetic Company LLC','role':'named insured','source':'Synthetic p1'},policy_id=pid,entity_id=cid)]
fixtures['ins_documents']=[r(did,{'entity_id':cid,'object_path':owner+'/'+did+'/'+h+'.pdf','title':'Synthetic declarations','classification':'declarations','sha256':h,'bytes':len(pdfbytes),'mime':'application/pdf','status':'ready','privacy_reviewed':True,'source':'Synthetic original p1','page':'1','reviewed_on':'2026-12-04','starts_on':'2026-01-01','ends_on':'2027-01-01'},entity_id=cid)]
fixtures['ins_document_links']=[r(eid,{'document_id':did,'policy_entity_id':lid,'source':'Synthetic p1'},document_id=did,policy_entity_id=lid)]
fixtures['ins_company_reviews']=[r('66666666-6666-4666-8666-666666666666',{'entity_id':cid,'status':'Synthetic evidence only','gaps':'Synthetic fixture; not live insurance','scope':'Isolated network-blocked Edge test','reviewed_on':'2026-12-04','source':'Synthetic'},entity_id=cid)]
stub='''(()=>{const data=FIXTURES;window.testUser={id:'OWNER'};window.testRows=data;window.testWrites=[];const client={auth:{onAuthStateChange(fn){window.testAuth=fn;}},from(table){return{select(){return this},order(){return this},eq(k,v){this.id=v;return this},async range(a,b){return{data:(data[table]||[]).slice(a,b+1),error:null}},async maybeSingle(){return{data:(data[table]||[]).find(x=>x.id===this.id)||null,error:null}}}},async rpc(name,p){const rows=data['ins_'+p.p_kind],old=rows.find(x=>x.id===p.p_id);let actual={id:p.p_id,data:p.p_data,version:(old?.version||0)+1,archived:p.p_archived,...Object.fromEntries(Object.entries(p.p_data).filter(([k])=>k.endsWith('_id')))};if(old)rows[rows.indexOf(old)]=actual;else rows.push(actual);window.testWrites.push(p);return{data:actual,error:null}},storage:{from(bucket){return{async download(path){return{data:new Blob([new Uint8Array(PDF)],{type:'application/pdf'}),error:null}}}}}};window.Shared360Session={client,current:async()=>window.testUser?{user:window.testUser}:null};})();'''.replace('FIXTURES',json.dumps(fixtures)).replace('OWNER',owner).replace('PDF',json.dumps(list(pdfbytes)))
checks=[]
def passed(name):checks.append({'name':name,'passed':True});print('PASS',name,flush=True)
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True)
 context=browser.new_context(accept_downloads=True,viewport={'width':1440,'height':1000});page=context.new_page();errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
 def route(route):
  u=route.request.url
  if u.endswith('/shared-session.js'):route.fulfill(body=stub,content_type='application/javascript')
  elif u.startswith(origin):route.continue_()
  else:route.abort()
 context.route('**/*',route)
 page.goto(origin+'/insurance/');page.get_by_role('heading',name='Field notes: company dossiers.').wait_for();passed('Owner company-first portfolio via injected verified synthetic session')
 # Explicit synthetic clock keeps horizon assertions independent of the host date.
 page.clock.install(time=__import__('datetime').datetime(2026,12,5,18,0,0,tzinfo=__import__('datetime').timezone.utc))
 page.reload();page.get_by_role('heading',name='Field notes: company dossiers.').wait_for()
 card=page.locator('.renewals-card a');assert card.is_visible();count=int(card.get_attribute('data-count'));assert count==1
 card.focus();card.press('Enter');page.get_by_role('heading',name='Renewal desk.',exact=True).wait_for();assert page.url.endswith('#renewals');assert page.locator('.renewal-row').count()==count
 text=page.locator('#renewal-rows').inner_text()
 for value in ['Synthetic Company LLC','Synthetic Commercial Auto','Synthetic Carrier','SYNTHETIC-ONLY','2027-01-01','Synthetic Agency','Synthetic Agent','Renewal document not linked']:assert value in text,value
 assert page.locator('.renewal-row a[href="mailto:agent@example.test"]').count()==1
 for width in [320,390,768,1440]:
  page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('renewals',width)
  assert page.locator('.renewal-row').evaluate_all('(rows)=>rows.every(x=>x.scrollWidth<=x.clientWidth)'),width
  if width in [390,1440]:page.screenshot(path=str(out/('synthetic-renewals-'+str(width)+'.png')),full_page=True)
 page.get_by_role('link',name='Needs Attention',exact=True).click();page.get_by_label('Attention category',exact=True).select_option('all');assert page.locator('[data-attention-category="expiring"]').count()==0
 assert page.locator('.attention-row').count()==1 # Independent company-review gap survives; no upcoming policy flag.
 assert 'Synthetic fixture; not live insurance' in page.locator('.attention-row').inner_text()
 page.get_by_role('link',name='Portfolio',exact=True).click();passed('Renewals portfolio keyboard route, exact unique-term count, contacts, no upcoming attention and responsive desk')

 page.get_by_role('link',name='Needs Attention',exact=True).click();page.get_by_role('heading',name='Needs Attention.',exact=True).wait_for();assert page.locator('[data-attention-category]').count()==7
 for card in page.locator('[data-attention-category]').all():
  card.focus();card.press('Enter');assert int(card.get_attribute('data-count'))==page.locator('.attention-row').count()
 page.get_by_label('Attention category',exact=True).select_option('all');page.get_by_label('Search attention',exact=True).fill('Synthetic Company');assert page.locator('.attention-row').count()>0;passed('Attention keyboard category cards, scoped counts, company search')
 page.get_by_role('link',name='Brokers',exact=True).click();page.get_by_label('Search brokers',exact=True).fill('Synthetic Agency');assert page.locator('.broker-group').count()==2;page.get_by_role('link',name='Synthetic Commercial Auto',exact=True).first.click();page.get_by_role('heading',name='Synthetic Commercial Auto',exact=True).wait_for();page.locator('.detail-head .broker-panel').wait_for();assert 'Synthetic Agency' in page.locator('.detail-head').inner_text();assert 'Synthetic Agent' in page.locator('.detail-head').inner_text();assert page.locator('.broker-panel a[href="mailto:agent@example.test"]').count()==1;passed('Searchable broker index, actual contact link and prominent distinct policy agency/agent')
 for width in [320,390,768,1440]:
  page.set_viewport_size({'width':width,'height':900})
  for route_name in ['Needs Attention','Brokers']:
   page.get_by_role('link',name=route_name,exact=True).click();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,route_name)
   if route_name=='Needs Attention' and width in [390,1440]:page.screenshot(path=str(out/('synthetic-attention-'+str(width)+'.png')),full_page=True)
   assert page.locator('main').evaluate('(el)=>[...el.querySelectorAll("article,button,.broker-panel")].every(x=>x.scrollWidth<=x.clientWidth)'),(width,route_name,'component')
  if width in [390,1440]:page.screenshot(path=str(out/('synthetic-brokers-'+str(width)+'.png')),full_page=True)
 passed('Attention and broker component containment at 320/390/768/1440')
 page.get_by_role('link',name='Portfolio',exact=True).click()
 page.screenshot(path=str(out/'synthetic-desktop-portfolio.png'),full_page=True)
 page.get_by_role('searchbox').fill('no match');assert page.locator('.company-card').count()==0;page.get_by_role('searchbox').fill('SYNTHETIC-ONLY');assert page.locator('.company-card').count()==1;passed('Search policy number resolves exact company')
 page.locator('.company-card a').click();page.get_by_role('heading',name='Synthetic Company LLC',exact=True).wait_for();page.get_by_role('link',name='Synthetic Commercial Auto',exact=True).click();page.get_by_role('heading',name='Synthetic Commercial Auto',exact=True).wait_for();passed('Company to policy evidence drilldown')
 page.screenshot(path=str(out/'synthetic-desktop-policy.png'),full_page=True)
 original_route=page.url;page.get_by_role('link',name='Limits & conditions',exact=True).click();assert page.url==original_route,'Section navigation must retain durable policy route';page.reload();page.get_by_role('heading',name='Synthetic Commercial Auto',exact=True).wait_for();passed('Policy section navigation retains refreshable deep link')
 page.get_by_role('button',name='Edit policy',exact=True).click();page.get_by_label('Broker / agency',exact=True).fill('Synthetic Broker');page.get_by_role('button',name='Save & verify').click();page.locator('#editor').wait_for(state='hidden');assert page.get_by_text('Synthetic Broker',exact=True).count()==1;passed('Owner policy optimistic edit and exact readback')
 page.get_by_role('button',name='Prepare evidence packet',exact=True).click();page.locator('[name=selected]').check();page.locator('[name=privacy_confirm]').check()
 with page.expect_download() as download:page.get_by_role('button',name='Save & verify').click()
 packet=out/'synthetic-packet.zip';download.value.save_as(str(packet));z=zipfile.ZipFile(packet);manifest=json.loads(z.read('manifest.json'));assert len(manifest['files'])==1;f=manifest['files'][0];assert hashlib.sha256(z.read(f['filename'])).hexdigest()==f['sha256']==h;passed('Selected downloaded ZIP exactly matches manifest and original hash')
 page.get_by_role('button',name='Track renewal',exact=True).click();page.get_by_label('Actual source identity + page/section',exact=True).fill('Synthetic renewal review p1');page.get_by_label('Next action / unresolved questions',exact=True).fill('Synthetic continuation question');page.get_by_role('button',name='Save & verify').click();page.locator('#editor').wait_for(state='hidden');page.get_by_role('link',name='Requests',exact=True).click();page.get_by_role('heading',name='Review continuation evidence',exact=True).wait_for();passed('Owner renewal request create/read and contextual request form')
 page.get_by_role('button',name='Edit',exact=True).click();page.get_by_label('Workflow state',exact=True).select_option('in progress');page.get_by_role('button',name='Save & verify').click();page.locator('#editor').wait_for(state='hidden');page.locator('#main').get_by_text('in progress',exact=True).wait_for();passed('Owner request edit/read')
 page.on('dialog',lambda dialog:dialog.accept());page.get_by_role('button',name='Archive',exact=True).click();page.wait_for_function("testWrites.some(x=>x.p_kind==='requests'&&x.p_archived)");page.get_by_label('Include archived').check();page.get_by_role('button',name='Restore',exact=True).click();passed('Archive and restore retain request history')
 for width in [320,390,768,1440]:
  page.set_viewport_size({'width':width,'height':900});page.get_by_role('link',name='Portfolio',exact=True).click();page.get_by_role('heading',name='Field notes: company dossiers.').wait_for();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
  if width==390:page.screenshot(path=str(out/'synthetic-phone-portfolio.png'),full_page=True)
  page.locator('.company-card a').click();page.get_by_role('link',name='Synthetic Commercial Auto',exact=True).click();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
  if width==390:page.screenshot(path=str(out/'synthetic-phone-policy.png'),full_page=True)
 passed('Responsive portfolio/company/policy layouts at 320/390/768/1440 without horizontal overflow')
 # Explicit reviewed synthetic cases exercise classification without changing production authentication.
 page.evaluate("""async()=>{
  const m=await import('./attention.mjs');const data=testRows;const cid=data.cc_entities[0].id;
  for(let i=0;i<5;i++){const id='77777777-7777-4777-8777-'+String(i).padStart(12,'0');data.ins_policies.push({id,version:1,archived:false,data:{policy_type:'Synthetic reviewed policy '+i,notes:'Synthetic reviewed qualification '+i}});data.ins_policy_entities.push({id:'synthetic-link-'+i,version:1,archived:false,entity_id:cid,policy_id:id,data:{entity_id:cid,policy_id:id,role:'named insured'}});}
  const db=Object.fromEntries(Object.entries(data).map(([k,v])=>[k==='cc_entities'?'entities':k.replace(/^ins_/,''),v]));
  const raw=m.deriveRawAttention(db,'2026-12-05'),types=['real_admin_gap','needs_targeted_evidence','owner_hold','already_evidenced_registry_gap','context_only'];
  const a={schema_version:1,reviewed_on:'2026-12-05',evidence:['Synthetic reviewed source'],basis:m.attentionBasis(db,cid),entries:raw.map((r,i)=>({category:r.category,policy_id:r.policyId,raw_reason:r.description,raw_notes:r.nextAction,disposition:types[i%5],case_key:'synthetic-case-'+i%5,title:'Synthetic reviewed case '+i%5,reason:'Synthetic rationale '+i%5,remaining_action:'Synthetic action '+i%5,evidence:['Synthetic source p1']})),supplemental_records:[{case_key:'synthetic-supplement',title:'Synthetic limit record task',reason:'Record source-backed limits',remaining_action:'Read synthetic source',evidence:['Synthetic source p2'],policy_ids:[data.ins_policies[0].id]}]};
  data.ins_company_reviews[0].data.attention_assessment=a;
 }""")
 page.get_by_role('button',name='Refresh',exact=True).click();page.get_by_role('link',name='Needs Attention',exact=True).click();page.get_by_label('Attention category',exact=True).select_option('all')
 assert page.locator('.attention-row').count()==2
 page.get_by_role('link',name='Portfolio',exact=True).click();portfolio_attention=page.locator('.portfolio-attention-card a');assert portfolio_attention.get_attribute('data-count')=='2';assert page.locator('.company-attention').get_attribute('data-attention-count')=='2';portfolio_attention.focus();portfolio_attention.press('Enter');assert page.get_by_label('Attention category',exact=True).input_value()=='all';assert page.locator('.attention-row').count()==2
 for category,count in [('issues',1),('evidence',1),('holds',1),('records',2)]:
  card=page.locator('[data-attention-category="'+category+'"]');assert int(card.get_attribute('data-count'))==count;card.focus();card.press('Enter');assert page.locator('.attention-row').count()==count
 page.get_by_label('Attention category',exact=True).select_option('all');history=page.locator('.reviewed-history');assert not history.get_attribute('open');assert page.locator('.reviewed-row').count()==1;history.locator('> summary').press('Enter');assert page.locator('.reviewed-row').is_visible()
 page.get_by_label('Search attention',exact=True).fill('Synthetic reviewed case 0');assert page.locator('.attention-row').count()==1;page.get_by_label('Search attention',exact=True).fill('')
 for width in [320,390,768,1440]:
  page.set_viewport_size({'width':width,'height':900});page.get_by_label('Attention category',exact=True).select_option('records');assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width;assert page.locator('.attention-row').evaluate_all('(rows)=>rows.every(x=>x.scrollWidth<=x.clientWidth)'),width
  if width in [390,1440]:page.screenshot(path=str(out/('synthetic-reviewed-records-'+str(width)+'.png')),full_page=True)
 passed('Reviewed synthetic cases consolidate, All excludes holds/records/history; distinct counts, keyboard, evidence search and responsive record tasks')
 page.evaluate("testRows.ins_policies[0].data.issuer_issue='New synthetic issuer evidence';testRows.ins_policies[0].version++")
 page.get_by_role('button',name='Refresh',exact=True).click();page.get_by_label('Attention category',exact=True).select_option('all');assert page.locator('.attention-row').count()==7;assert page.locator('[data-attention-category="holds"]').get_attribute('data-count')=='0';assert page.locator('.reviewed-row').count()==0
 passed('Changed source basis restores all seven synthetic legacy warnings without suppression')
 page.get_by_role('link',name='Learn',exact=True).click();page.get_by_text('Certificate / COI',exact=True).press('Enter');assert page.get_by_text('A certificate summarizes evidence;',exact=False).is_visible();passed('Keyboard glossary disclosure')
 page.evaluate("window.testUser={id:'unrelated'};window.dispatchEvent(new Event('focus'))");page.get_by_role('heading',name='Your insurance library.').wait_for();assert 'Synthetic Company' not in page.locator('main').inner_text();passed('Failed fresh identity verification clears private DOM')
 page.goto(origin+'/insurance/');page.get_by_role('heading',name='Field notes: company dossiers.').wait_for();page.evaluate("testAuth('SIGNED_OUT')");assert 'Synthetic Company' not in page.locator('main').inner_text();passed('Sign-out immediately removes private records')
 page.goto(origin+'/insurance/');page.get_by_role('heading',name='Field notes: company dossiers.').wait_for();page.evaluate("dispatchEvent(new Event('pagehide'))");assert 'Synthetic Company' not in page.locator('main').inner_text();passed('Pagehide clears private DOM and blob previews')
 assert not errors,errors;passed('No JavaScript page errors')
 browser.close()
server.shutdown();(out/'ui-results.json').write_text(json.dumps({'synthetic_only':True,'browser':'Installed Edge headless; network blocked except local allowlist','checks':checks,'errors':errors},indent=2));print(len(checks),'synthetic checks passed')
