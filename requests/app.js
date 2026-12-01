'use strict';
(function(root){
 function recipientLink(token){if(typeof token!=='string'||!/^[a-fA-F0-9]{64}$/.test(token))throw Error('Recipient link unavailable.');return 'https://jonj360.github.io/apps/requests/#task='+token;}
 function requestsInBatch(list,batch='active',status='all'){return list.filter(r=>batch==='closed'?r.status==='closed':r.status!=='closed'&&(status==='all'||r.status===status));}
 const tokenFromHash=hash=>/^#task=[a-fA-F0-9]{64}$/.test(hash)?hash.slice(6):null;
 function parseTable(text){
  const delimiter=text.split(/\r?\n/)[0].includes('\t')?'\t':',';
  const out=[];let row=[],cell='',quoted=false;
  for(let i=0;i<text.length;i++){
   const c=text[i];
   if(c==='"'){if(quoted&&text[i+1]==='"'){cell+='"';i++;}else quoted=!quoted;}
   else if(!quoted&&(c===delimiter||c==='\n')){row.push(cell.replace(/\r$/,''));cell='';if(c==='\n'){out.push(row);row=[];}}
   else cell+=c;
  }
  if(quoted)throw Error('Close all quoted values in the source table.');
  row.push(cell.replace(/\r$/,''));if(row.some(v=>v!==''))out.push(row);
  return out;
 }
 function createPayload(input){
  const title=(input.title||'').trim(),recipient=(input.recipient||'').trim(),instructions=(input.instructions||'').trim();
  const fields=(input.fields||'').split(/[,\n]/).map(s=>s.trim()).filter(Boolean);
  const table=parseTable(input.source||'');const headers=table.shift()||[];
  if(!title||title.length>200)throw Error('Enter a title (up to 200 characters).');
  if(!fields.length||fields.length>20||new Set(fields).size!==fields.length)throw Error('Enter 1–20 distinct response field names.');
  if(!headers.length||headers.length+fields.length>20||headers.some(h=>!h.trim()||h.length>100)||!table.length||table.length>500||table.some(r=>r.length!==headers.length))throw Error('Paste a table with headers and 1–500 complete rows (20 source and response columns combined).');
  if(recipient.length>200||instructions.length>10000||fields.some(f=>f.length>100))throw Error('Shorten the recipient, instructions or field names.');
  const columns=headers.map((label,i)=>({key:'source_'+(i+1),label:label.trim(),editable:false,type:'text'})).concat(fields.map((label,i)=>({key:'response_'+(i+1),label,editable:true,type:'textarea'})));
  const rows=table.map((r,i)=>({id:'row_'+(i+1),cells:Object.fromEntries(r.map((v,j)=>['source_'+(j+1),v]))}));
  const payload={title,recipient,instructions,columns,rows};
  if(input.expires){const date=new Date(input.expires);if(!Number.isFinite(date.getTime())||date<=new Date())throw Error('Choose a future expiration date.');payload.expires_at=date.toISOString();}
  return payload;
 }
 function createSaver(request,send,notify=()=>{},delay=1000){
  let answers=structuredClone(request.answers||{}),version=request.version,revision=0,saved=0,timer,inflight=null,blocked=false,submitting=false,submitted=false;
  const failure=()=>Error('Save stopped. Keep a copy of unsaved responses, then reload to get the latest task.');
  async function flush(){
   clearTimeout(timer);
   if(blocked)throw failure();
   if(inflight){await inflight;return flush();}
   if(revision===saved&&!submitting)return;
   const at=revision,isSubmit=submitting,payload={p_answers:structuredClone(answers),p_version:version,p_submit:isSubmit};
   notify('Saving…');
   inflight=(async()=>{try{
    const next=await send(payload);version=next.version;saved=at;if(isSubmit){submitted=true;submitting=false;}notify(submitted?'Submitted':revision===saved?'All changes saved':'Unsaved changes');
   }catch{blocked=true;notify(failure().message);throw failure();}finally{inflight=null;}})();
   await inflight;if(revision!==saved||submitting)return flush();
  }
  return {edit(row,key,value){if(blocked||submitting||submitted)throw failure();if(!Object.hasOwn(answers,row))Object.defineProperty(answers,row,{value:{},enumerable:true,writable:true});Object.defineProperty(answers[row],key,{value,enumerable:true,writable:true,configurable:true});revision++;notify('Unsaved changes');clearTimeout(timer);timer=setTimeout(()=>flush().catch(()=>{}),delay);},flush,submit(){if(blocked)return Promise.reject(failure());if(submitted)return Promise.resolve();submitting=true;return flush();},get answers(){return structuredClone(answers);},get dirty(){return revision!==saved;},get blocked(){return blocked;}};
 }
 async function refreshAfterSave(saver,action,read,render){await saver?.flush();const result=await action();const updated=await read();render(updated);return result;}
 const FILE_TYPES={pdf:'application/pdf',jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',webp:'image/webp',txt:'text/plain',csv:'text/csv',xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'};
 const isOwner=current=>current?.user?.id==='b605d98f-498e-4a94-94cf-e055ed2b5fcc';
 function validateFile(file){
  const ext=file.name.split('.').pop().toLowerCase(),mime=FILE_TYPES[ext];
  if(!mime||file.size<1||file.size>10*1024*1024||(file.type&&file.type!==mime&&!(ext==='csv'&&['text/plain','application/vnd.ms-excel'].includes(file.type))))throw Error('Use PDF, JPEG, PNG, WEBP, text, CSV, XLSX or DOCX, up to 10 MB.');
  return true;
 }
 async function rpc(client,name,args){const result=await client.rpc(name,args);if(result.error)throw Error('The request could not be completed. Reload to check access and the latest version.');return result.data;}
 async function uploadFile(client,token,row,file){
  validateFile(file);const mime=FILE_TYPES[file.name.split('.').pop().toLowerCase()];
  let reserved;
  try{
   reserved=await rpc(client,'req_public_reserve_file',{p_token:token,p_row_id:row,p_name:file.name,p_size:file.size,p_mime:mime});
   const result=await client.storage.from('request-files').upload(reserved.path,await file.arrayBuffer(),{upsert:false,contentType:mime});
   if(result.error)throw Error('upload');
   return await rpc(client,'req_public_finish_file',{p_token:token,p_attachment_id:reserved.id});
  }catch{if(reserved){try{await rpc(client,'req_public_cancel_file',{p_token:token,p_attachment_id:reserved.id});}catch{}}throw Error('Attachment not confirmed. Reload to recover a pending upload before trying again.');}
 }
 function composeURI(id){if(typeof id!=='string'||!(/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/).test(id))throw new Error('Invalid request identifier.');return 'requests360://compose/'+id;}
 async function boot(){
  const doc=root.document,app=doc.getElementById('app'),notice=doc.getElementById('notice');
  let client,task,saver,owner=false,busy=false,uploading=false,batch='active',activeStatus='all';
  const token=tokenFromHash(root.location.hash);
  const el=(tag,text,cls)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const message=text=>{notice.textContent=text;};
  const button=(label,fn,cls)=>{const b=el('button',label,cls);b.type='button';b.onclick=fn;return b;};
  const safeAction=async(fn)=>{if(busy)return;busy=true;const controls=[...app.querySelectorAll('button,input,textarea,select')];const previous=controls.map(n=>n.disabled);controls.forEach(n=>n.disabled=true);try{await fn();}catch{message(saver?.blocked?'Save stopped. Keep a copy of unsaved responses, then reload to get the latest task.':'Unable to complete this action. Reload to check the latest task and access.');}finally{busy=false;controls.forEach((n,i)=>{if(n.isConnected)n.disabled=previous[i];});}};
  const ownerRPC=(action,id=null,payload={})=>rpc(client,'req_owner',{p_action:action,p_id:id,p_payload:payload});
  const read=()=>rpc(client,'req_public_read',{p_token:token});
  const heading=(title,subtitle)=>{app.replaceChildren();const section=el('section',undefined,'page-heading');section.append(el('p',owner?'OWNER WORKSPACE':'YOUR TASK','eyebrow'),el('h1',title),el('p',subtitle));app.append(section);};
  const reload=()=>{if(saver?.dirty&&!root.confirm('Unsaved responses will be lost. Copy them before reloading. Continue?'))return;root.location.reload();};
  const download=async file=>safeAction(async()=>{const result=await client.storage.from('request-files').download(file.path);if(result.error)throw Error('Download unavailable. The task may have expired or access may have changed.');const url=URL.createObjectURL(result.data),a=el('a');a.href=url;a.download=file.name;a.rel='noreferrer';a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);message('Download prepared.');});
  function emailButton(data){const b=button('Email request',()=>{root.location.assign(composeURI(data.id));message('Opening Outlook. Review the email before sending. This PC needs the 360 Requests Outlook connector.');},'primary');b.disabled=['closed','submitted'].includes(data.status)||(data.expires_at&&new Date(data.expires_at)<=new Date());if(b.disabled)b.title='Move this request to Active or reopen it before emailing.';return b;}
  function recipientLinkRow(value,data){
   const row=el('div',undefined,'recipient-link-row'),input=el('input');input.readOnly=true;input.value=recipientLink(value);input.setAttribute('aria-label','Recipient link');
   row.append(input);if(data)row.append(emailButton(data));row.append(button('Copy recipient link',()=>safeAction(async()=>{await root.navigator.clipboard.writeText(input.value);message('Recipient link copied.');})));return row;
  }
  function showLink(result){
   task=result.request;
   const panel=el('section',undefined,'panel share-panel');panel.append(el('h2','Private recipient link'),el('p','Anyone with this link can access this task until it expires or is rotated. You can copy it again from the request list.'),recipientLinkRow(result.token,result.request),button('Dismiss link',()=>panel.remove()));app.prepend(panel);
   result.token=null;
  }
  function worksheet(data){
   task=data;heading(data.title,data.recipient?'Requested from '+data.recipient:'Review the information and add your responses.');
   const locked=owner||['submitted','closed'].includes(data.status)||(data.expires_at&&new Date(data.expires_at)<=new Date());
   const overview=el('section',undefined,'panel');const meta=el('div',undefined,'toolbar');meta.append(el('span',data.status,'badge'),el('span','Updated '+new Date(data.updated_at).toLocaleString()));if(data.expires_at)meta.append(el('span','Expires '+new Date(data.expires_at).toLocaleString()));overview.append(meta,el('p',data.instructions||'No additional instructions.','instructions'));app.append(overview);
   const controls=el('div',undefined,'toolbar');controls.append(button('Reload latest',reload));
   if(owner){controls.append(emailButton(data),button('Copy recipient link',()=>safeAction(async()=>{const result=await ownerRPC('link',data.id);await root.navigator.clipboard.writeText(recipientLink(result.token));message('Recipient link copied.');})));controls.append(button('Submission history',()=>safeAction(async()=>{const events=await ownerRPC('history',data.id);heading('Request history',data.title);app.append(button('Back to worksheet',()=>worksheet(data)));for(const event of events){const detail=el('details',undefined,'panel');detail.append(el('summary',`${new Date(event.created_at).toLocaleString()} · ${event.kind} · version ${event.version}`));if(event.kind==='submitted')detail.append(el('pre',JSON.stringify(event.snapshot,null,2)));app.append(detail);}})),button('All requests',()=>safeAction(dashboard)),button(data.status==='closed'?'Move to Active':'Move to Closed',()=>safeAction(async()=>{worksheet(await ownerRPC(data.status==='closed'?'reopen':'close',data.id));message('Task status updated.');})),button('Rotate private link',()=>{if(root.confirm('Invalidate the old link immediately? Only the new link will work.'))safeAction(async()=>{const result=await ownerRPC('rotate',data.id);worksheet(result.request);showLink(result);});},'secondary'));}
   if(owner&&data.status==='submitted')controls.append(button('Reopen task',()=>safeAction(async()=>{worksheet(await ownerRPC('reopen',data.id));message('Task reopened for clarification.');})));
   const saveStatus=el('span',locked?'Read-only worksheet':'All changes saved','save-status');saveStatus.setAttribute('role','status');saveStatus.setAttribute('aria-live','polite');controls.append(saveStatus);app.append(controls);
   if(!owner&&!locked){saver=createSaver(data,async payload=>{const result=await rpc(client,'req_public_save',{p_token:token,...payload});task=result;return result;},text=>{saveStatus.textContent=text;if(saver?.blocked)message(text);});controls.prepend(button('Save now',()=>safeAction(()=>saver.flush())),button('Submit responses',()=>{if(root.confirm('Submit your responses? The worksheet becomes read-only.'))safeAction(async()=>{await saver.submit();worksheet(task);message('Responses submitted.');});},'primary'));}
   else saver=null;
   const wrap=el('div',undefined,'table-wrap');wrap.tabIndex=0;wrap.setAttribute('aria-label','Task worksheet; scroll horizontally for all columns');const table=el('table'),thead=el('thead'),hr=el('tr');
   for(const c of data.columns){const th=el('th',c.label);th.scope='col';if(c.editable)th.append(el('small',owner?'Response':'Your response'));hr.append(th);}const fileHead=el('th','Attachments');fileHead.scope='col';hr.append(fileHead);thead.append(hr);table.append(thead);const tbody=el('tbody');
   for(const row of data.rows){const tr=el('tr');for(const c of data.columns){const td=el('td');const value=c.editable?(data.answers?.[row.id]?.[c.key]??''):(row.cells?.[c.key]??'');
    if(c.editable&&!locked){let input=el(c.type==='select'?'select':c.type==='text'?'input':'textarea');if(c.type==='select'){const blank=el('option','Choose…');blank.value='';input.append(blank);for(const choice of c.options||[]){const opt=el('option',choice);opt.value=choice;input.append(opt);}}input.value=value;input.setAttribute('aria-label',c.label+' — row '+row.id);input.maxLength=10000;input.addEventListener(c.type==='select'?'change':'input',()=>{try{saver.edit(row.id,c.key,input.value);}catch(e){message(e.message);}});td.append(input);}else td.append(el('span',value||'—'));tr.append(td);}
    const files=el('td',undefined,'files');for(const f of (data.attachments||[]).filter(f=>f.row_id===row.id)){if(['ready','complete','uploaded'].includes(f.status))files.append(button(f.name,()=>download(f),'file-link'));else files.append(el('span',f.name+' — '+f.status,'muted'));}
   for(const f of (data.pending_attachments||[]).filter(f=>f.row_id===row.id)){files.append(el('span',f.name+' — pending confirmation','muted'));if(!locked)files.append(button('Confirm uploaded file',()=>safeAction(async()=>{await refreshAfterSave(saver,()=>rpc(client,'req_public_finish_file',{p_token:token,p_attachment_id:f.id}),read,worksheet);message('Upload confirmed.');})),button('Cancel empty upload',()=>safeAction(async()=>{const cancelled=await refreshAfterSave(saver,()=>rpc(client,'req_public_cancel_file',{p_token:token,p_attachment_id:f.id}),read,worksheet);message(cancelled?'Empty upload cancelled.':'Stored file preserved. Confirm it before submitting.');})));}
    if(!locked){const label=el('label','Attach file','upload-label'),input=el('input');input.type='file';input.accept='.pdf,.jpg,.jpeg,.png,.webp,.txt,.csv,.xlsx,.docx';input.setAttribute('aria-label','Attach file — row '+row.id);label.append(input);files.append(label);input.onchange=()=>{const f=input.files[0];if(!f)return;try{validateFile(f);}catch(e){message(e.message);input.value='';return;}safeAction(async()=>{uploading=true;try{await saver.flush();message('Uploading '+f.name+'…');await uploadFile(client,token,row.id,f);worksheet(await read());message('Attachment uploaded and confirmed.');}catch{message('Attachment not confirmed. Reload to check pending uploads before trying again.');}finally{uploading=false;input.value='';}});};}tr.append(files);tbody.append(tr);}
   table.append(tbody);wrap.append(table);app.append(wrap);app.append(el('p',locked?'This worksheet is read-only. Attachments remain available while access is valid.':'Responses save automatically after a short pause. Attachments are uploaded separately (10 MB each).','muted'));
  }
  async function dashboard(){
   saver=null;const list=await ownerRPC('list_links');heading('Requests','One place to ask, track and review.');
   const toolbar=el('div',undefined,'toolbar'),tabs=el('div',undefined,'batch-tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Request batches');
   const filter=el('select');filter.setAttribute('aria-label','Filter requests by status');for(const status of ['all','open','in_progress','needs_clarification','submitted']){const opt=el('option',status==='all'?'All active statuses':status.replaceAll('_',' '));opt.value=status;filter.append(opt);}filter.value=activeStatus;
   const batchButtons={};for(const value of ['active','closed']){const count=requestsInBatch(list,value).length,b=button((value==='active'?'Active':'Closed')+' ('+count+')',()=>{batch=value;render();});batchButtons[value]=b;tabs.append(b);}
   toolbar.append(tabs,filter,button('Create request',createForm,'primary'),button('Refresh',()=>safeAction(dashboard)));app.append(toolbar);const cards=el('section',undefined,'request-list');app.append(cards);
   const render=()=>{
    cards.replaceChildren();filter.hidden=batch==='closed';for(const [value,b] of Object.entries(batchButtons)){b.setAttribute('aria-pressed',String(value===batch));b.classList.toggle('primary',value===batch);}
    const visible=requestsInBatch(list,batch,activeStatus);if(!visible.length)cards.append(el('div','No requests in this batch or status.','panel muted'));
    for(const r of visible){const card=el('article',undefined,'panel request-card'),info=el('div');info.append(el('h2',r.title),el('p',r.recipient||'No recipient specified'),el('small','Updated '+new Date(r.updated_at).toLocaleString()));if(r.submitted_at)info.append(el('small','Submitted '+new Date(r.submitted_at).toLocaleString()));
     const actions=el('div',undefined,'request-actions');actions.append(button('Open request',()=>safeAction(async()=>worksheet(await ownerRPC('get',r.id)))),button(r.status==='closed'?'Move to Active':'Move to Closed',()=>safeAction(async()=>{await ownerRPC(r.status==='closed'?'reopen':'close',r.id);await dashboard();message(r.status==='closed'?'Request moved to Active.':'Request moved to Closed. Responses and files are preserved.');})));
     card.append(info,el('span',r.status,'badge'),actions,recipientLinkRow(r.recipient_token,r));cards.append(card);
    }
   };filter.onchange=()=>{activeStatus=filter.value;render();};render();
  }
  function createForm(){
   heading('Create a request','Paste a source table. Add the response fields you need.');const form=el('form',undefined,'panel create-form');const fields={};
   const add=(name,label,type,help)=>{const group=el('label',label);const input=el(type==='textarea'?'textarea':'input');input.name=name;if(type!=='textarea')input.type=type;input.required=['title','source','fields'].includes(name);if(name==='title')input.maxLength=200;if(['source','instructions','fields'].includes(name))input.rows=name==='source'?8:3;if(help)group.append(el('small',help));group.append(input);fields[name]=input;form.append(group);};
   add('title','Task title','text');add('recipient','Recipient','text');add('instructions','Instructions','textarea');add('source','Source table (CSV or tab-separated)','textarea','Include column headers. Source values stay read-only; paste directly from Excel.');add('fields','Response field names','textarea','One name per line or separated by commas. Each becomes an editable response column.');add('expires','Expiration (optional)','datetime-local');const actions=el('div',undefined,'toolbar'),submit=el('button','Create private request','primary');submit.type='submit';actions.append(submit,button('Cancel',()=>safeAction(dashboard)));form.append(actions);app.append(form);
   form.onsubmit=e=>{e.preventDefault();let payload;try{payload=createPayload(Object.fromEntries(Object.entries(fields).map(([k,n])=>[k,n.value])));}catch(error){message(error.message);return;}safeAction(async()=>{const result=await ownerRPC('create',null,payload);worksheet(result.request);showLink(result);message('Request created. Copy the private link above.');});};
  }
  root.addEventListener('beforeunload',event=>{if(saver?.dirty||uploading){event.preventDefault();event.returnValue='';}});
  root.addEventListener('hashchange',()=>root.location.reload());
  try{
   if(root.location.hash){if(!token)throw Error('This task link is invalid. Ask the sender for a new link.');client=root.supabase.createClient('https://inhwadbibwkakacdvoxu.supabase.co','sb_publishable_mvtNl3RxZB_V8xSserWVZA_8givexBq',{auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false},global:{headers:{'x-request-token':token}}});worksheet(await read());}
   else{
    if(!root.Shared360Session)await new Promise((resolve,reject)=>{const script=doc.createElement('script');script.src='../shared-session.js';script.onload=resolve;script.onerror=()=>reject(Error('Sign-in service unavailable.'));doc.head.append(script);});
    const current=await root.Shared360Session.current();if(!isOwner(current)){heading(current?'Access restricted':'Sign in to Requests',current?'Only the authorized owner can open this dashboard.':'Use your existing 360 account, then return to Requests.');const a=el('a','Sign in through Asset Register','button primary');a.href='https://jonj360.github.io/assets/';a.rel='noreferrer';app.append(a);return;}owner=true;client=root.Shared360Session.client;const requestId=new URL(root.location.href).searchParams.get('request');if(requestId&&/^[a-f0-9-]{36}$/.test(requestId))worksheet(await ownerRPC('get',requestId));else await dashboard();
   }
  }catch{heading('Unable to open Requests','This link may be invalid, expired or revoked, or the service may be unavailable. Ask the sender for a new link or try again.');app.append(button('Try again',reload));}
 }
 const api={composeURI,requestsInBatch,recipientLink,tokenFromHash,parseTable,createPayload,createSaver,refreshAfterSave,validateFile,uploadFile,isOwner,boot};
 if(root.document)root.addEventListener('DOMContentLoaded',boot);
 if(typeof module!=='undefined'&&module.exports) module.exports=api;
 root.Requests360=api;
})(typeof window==='undefined'?globalThis:window);
