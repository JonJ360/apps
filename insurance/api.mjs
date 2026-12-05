import {OWNER,KINDS,sha256,safeName} from './model.mjs';
const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort(([a],[b])=>a.localeCompare(b))):v);
export function createApi(session){
 const client=session.client;
 async function owner(){const s=await session.current();if(s?.user?.id!==OWNER)throw new Error('Sign in as the Insurance Center owner through 360 Apps Hub.');return s.user}
 async function one(table,id){await owner();const {data,error}=await client.from(table).select('*').eq('id',id).maybeSingle();if(error)throw error;return data}
 async function all(table){await owner();const rows=[];for(let from=0;from<20000;from+=500){const {data,error}=await client.from(table).select('*').order('id').range(from,from+499);if(error)throw error;rows.push(...data);if(data.length<500)return rows}throw new Error('Read bound exceeded; portfolio is incomplete.')}
 async function save(kind,data,record=null,id=record?.id||crypto.randomUUID(),archived=record?.archived||false){
  if(!KINDS.includes(kind))throw new Error('Unknown insurance kind');await owner();
  let error;try{const r=await client.rpc('ins_save',{p_kind:kind,p_id:id,p_expected_version:record?.version||0,p_data:data,p_archived:archived});error=r.error}catch(e){error=e}
  const actual=await one('ins_'+kind,id);if(actual&&canonical(actual.data)===canonical(data)&&actual.archived===archived)return actual;
  throw new Error(error?.message||'Save readback did not verify. Reload and reconcile before retrying.');
 }
 async function load(){await owner();const pairs=await Promise.all([...KINDS.map(k=>all('ins_'+k).then(v=>[k,v])),all('cc_entities').then(v=>['entities',v]),all('cc_documents').then(v=>['cc_documents',v]),all('asset_documents').then(v=>['asset_documents',v])]);return Object.fromEntries(pairs)}
 async function bytes(doc,known={}){
  await owner();let bucket,path;
  if(doc.data.cc_document_id){const x=known.cc_documents?.find(x=>x.id===doc.data.cc_document_id)||await one('cc_documents',doc.data.cc_document_id);if(!x||x.data.sha256!==doc.data.sha256||x.entity_id!==doc.entity_id)throw new Error('Corporate document reference changed.');bucket='cc-private';path=x.data.object_path}
  else if(doc.data.asset_document_id){const x=known.asset_documents?.find(x=>x.id===doc.data.asset_document_id)||await one('asset_documents',doc.data.asset_document_id);if(!x||x.sha256!==doc.data.sha256)throw new Error('Asset original reference changed.');bucket='asset-documents';path=x.storage_path}
  else {bucket='insurance-private';path=doc.data.object_path}
  const {data,error}=await client.storage.from(bucket).download(path);if(error)throw error;const b=new Uint8Array(await data.arrayBuffer());if(await sha256(b)!==doc.data.sha256)throw new Error('Original hash mismatch; file not opened.');await owner();return b;
 }
 async function upload(file,metadata,existing=null){
  await owner();if(file.type!=='application/pdf'||!file.size||file.size>26214400)throw new Error('Choose a PDF up to 25 MB.');
  const b=new Uint8Array(await file.arrayBuffer()),hash=await sha256(b);if(new TextDecoder().decode(b.slice(0,5))!=='%PDF-')throw new Error('File is not a PDF.');
  const id=existing?.id||crypto.randomUUID(),path=OWNER+'/'+id+'/'+hash+'.pdf';
  const data={...metadata,title:metadata.title||safeName(file.name),sha256:hash,bytes:b.length,mime:'application/pdf',object_path:path,status:'pending'};
  let pending=existing||await save('documents',data,null,id);
  if(pending.data.sha256!==hash||pending.data.object_path!==path)throw new Error('Retry original does not match registered document.');
  try{await bytes(pending)}catch(e){const {error}=await client.storage.from('insurance-private').upload(path,b,{contentType:'application/pdf',upsert:false});if(error){try{await bytes(pending)}catch{throw new Error('Upload unresolved: '+error.message+'; keep pending record and retry same original.')}}}
  await bytes(pending);if(pending.data.status==='ready')return pending;return save('documents',{...pending.data,status:'ready'},pending);
 }
 return {client,owner,one,all,save,load,bytes,upload};
}
