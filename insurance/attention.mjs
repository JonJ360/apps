import {esc,insuranceExcluded} from './model.mjs?v=1.3.2';
import {renewalApplicable,reminderCompany,successorsFor} from './renewals.mjs?v=1.3.2';
export function brokerGroups(db){const groups=new Map();for(const p of live(db,'policies'))for(const [field,role] of [['broker','Agency'],['agent','Individual agent']]){const name=p.data[field];if(typeof name!=='string'||!name.trim())continue;const key=JSON.stringify([role,name]);if(!groups.has(key))groups.set(key,{role,name,policies:[]});groups.get(key).policies.push(p);}return [...groups.values()].sort((a,b)=>a.name.localeCompare(b.name)||a.role.localeCompare(b.role));}
export function contactHtml(value){const s=String(value||'');if(!s)return 'Contact not recorded';let href='';if(/^[a-zA-Z0-9.!#$%&'*+\/=^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$/.test(s))href='mailto:'+s;else if(/^\+?[0-9() .-]+$/.test(s)&&s.replace(/\D/g,'').length>=7&&s.replace(/\D/g,'').length<=15)href='tel:'+s.replace(/[^+0-9]/g,'');return href?`<a href="${esc(href)}">${esc(s)}</a>`:esc(s);}
// Documentary reminders only; this module never establishes coverage or lapse.
const live=(db,k)=>(db[k]||[]).filter(x=>!x.archived);
const date=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&!Number.isNaN(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
// Explicit owner review classifies only the note; it never confirms coverage.
const reviewedContext=r=>{
 if(!r||Array.isArray(r)||r.note_disposition!=='context_only'||typeof r.rationale!=='string'||!r.rationale.trim()||!Array.isArray(r.evidence)||!r.evidence.length||!r.evidence.every(x=>typeof x==='string'&&x.trim()))return false;
 const s=r.reviewed_on;
 return date(s)||(typeof s==='string'&&date(s.slice(0,10))&&/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(s)&&!Number.isNaN(Date.parse(s)));
};
export const ATTENTION_CATEGORIES=[['issues','Administrative / unreviewed warnings'],['evidence','Evidence questions'],['holds','Owner holds'],['records','Record completion'],['past','Past term / renewal document not linked'],['missing','Missing evidence'],['uninsured','Confirmed uninsured (reserved; not assessed)']];
const canonical=value=>JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort(([a],[b])=>a.localeCompare(b))):v);
const entityOf=r=>r.entity_id||r.data?.entity_id;
const stableRows=rows=>rows.map(({created_at,updated_at,created_by,updated_by,...r})=>JSON.parse(canonical(r))).sort((a,b)=>canonical(a).localeCompare(canonical(b)));
// Conservative evidence snapshot: any relevant source/version change reopens raw warnings.
// Review versions and attention_assessment are excluded to permit optimistic review saves.
export function attentionBasis(db,entityId){
 const links=(db.policy_entities||[]).filter(r=>entityOf(r)===entityId),ids=new Set(links.map(r=>r.policy_id||r.data?.policy_id)),linkIds=new Set(links.map(r=>r.id));
 const docLinks=(db.document_links||[]).filter(r=>linkIds.has(r.policy_entity_id||r.data?.policy_entity_id)),docIds=new Set(docLinks.map(r=>r.document_id||r.data?.document_id));
 const docs=(db.documents||[]).filter(r=>entityOf(r)===entityId||docIds.has(r.id));
 const ccIds=new Set(docs.map(r=>r.data?.cc_document_id)),assetIds=new Set(docs.map(r=>r.data?.asset_document_id));
 const reviews=(db.company_reviews||[]).filter(r=>entityOf(r)===entityId).map(r=>{const {attention_assessment,...data}=r.data||{};return {id:r.id,entity_id:entityOf(r),archived:!!r.archived,data};});
 return JSON.parse(canonical({entity:stableRows((db.entities||[]).filter(r=>r.id===entityId))[0]||null,company_reviews:stableRows(reviews),policies:stableRows((db.policies||[]).filter(r=>ids.has(r.id))),policy_entities:stableRows(links),terms:stableRows((db.terms||[]).filter(r=>ids.has(r.policy_id||r.data?.policy_id))),associations:stableRows((db.associations||[]).filter(r=>linkIds.has(r.policy_entity_id||r.data?.policy_entity_id))),requests:stableRows((db.requests||[]).filter(r=>entityOf(r)===entityId||ids.has(r.policy_id||r.data?.policy_id))),documents:stableRows(docs),document_links:stableRows(docLinks),cc_documents:stableRows((db.cc_documents||[]).filter(r=>ccIds.has(r.id))),asset_documents:stableRows((db.asset_documents||[]).filter(r=>assetIds.has(r.id)))}));
}
const nonblank=x=>typeof x==='string'&&!!x.trim();
const refs=x=>Array.isArray(x)&&x.length>0&&x.every(nonblank);
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const dispositions={real_admin_gap:['issues',5],needs_targeted_evidence:['evidence',4],owner_hold:['holds',3],already_evidenced_registry_gap:['records',2],context_only:['reviewed',1]};
const rawKey=r=>JSON.stringify([r.category,r.policyId,r.description,r.nextAction]);
const entryKey=r=>JSON.stringify([r.category,r.policy_id,r.raw_reason,r.raw_notes]);
function validatedAssessment(db,entityId,raw,today){
 const candidates=live(db,'company_reviews').filter(r=>entityOf(r)===entityId&&r.data?.attention_assessment!==undefined);
 if(candidates.length!==1)return null;
 const a=candidates[0].data.attention_assessment;
 if(!object(a)||a.schema_version!==1||!date(a.reviewed_on)||a.reviewed_on>today||!refs(a.evidence)||!object(a.basis)||canonical(a.basis)!==canonical(attentionBasis(db,entityId))||!Array.isArray(a.entries)||a.entries.length!==raw.length)return null;
 const keys=new Set(raw.map(rawKey)),seen=new Set();
 for(const x of a.entries){if(!object(x)||!nonblank(x.category)||typeof x.policy_id!=='string'||(x.policy_id!==''&&!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x.policy_id))||typeof x.raw_reason!=='string'||typeof x.raw_notes!=='string'||!Object.hasOwn(dispositions,x.disposition)||!nonblank(x.case_key)||!nonblank(x.title)||!nonblank(x.reason)||!nonblank(x.remaining_action)||!refs(x.evidence)||!keys.has(entryKey(x))||seen.has(entryKey(x)))return null;seen.add(entryKey(x));}
 if(a.supplemental_records!==undefined){
  if(!Array.isArray(a.supplemental_records))return null;
  const linkedIds=new Set(live(db,'policy_entities').filter(r=>entityOf(r)===entityId).map(r=>r.policy_id||r.data?.policy_id)),policyIds=new Set(live(db,'policies').map(r=>r.id)),caseKeys=new Set();
  for(const x of a.supplemental_records){if(!object(x)||!nonblank(x.case_key)||caseKeys.has(x.case_key)||!nonblank(x.title)||!nonblank(x.reason)||!nonblank(x.remaining_action)||!refs(x.evidence)||!Array.isArray(x.policy_ids)||!x.policy_ids.length||!x.policy_ids.every(id=>typeof id==='string'&&linkedIds.has(id)&&policyIds.has(id)))return null;caseKeys.add(x.case_key);}
 }
 return a;
}
export function activeNeedsAttention(rows){return rows.filter(r=>!['holds','records','reviewed'].includes(r.category));}
export function deriveAttention(db,today){
 const raw=deriveRawAttention(db,today),reviews=new Map(),groups=new Map(),result=[];
 for(const entityId of new Set(live(db,'entities').filter(r=>!insuranceExcluded(db,r.id)).map(r=>r.id)))reviews.set(entityId,validatedAssessment(db,entityId,raw.filter(r=>r.entityId===entityId),today));
 for(const row of raw){const assessment=reviews.get(row.entityId),entry=assessment?.entries.find(x=>entryKey(x)===rawKey(row));
  if(!entry){result.push({...row,entityIds:[row.entityId],policyIds:row.policyId?[row.policyId]:[],underlyingRows:[{...row}],evidence:[],reviewed:false});continue;}
  const [category,rank]=dispositions[entry.disposition];let g=groups.get(entry.case_key);
  if(!g){g={...row,category,caseKey:entry.case_key,title:entry.title,description:entry.reason,nextAction:entry.remaining_action,disposition:entry.disposition,rank,entityIds:[],policyIds:[],underlyingRows:[],evidence:[],reviewed:true,reviewedOn:assessment.reviewed_on,rationales:[],actions:[]};groups.set(entry.case_key,g);}
  if(rank>g.rank)Object.assign(g,{category,rank,title:entry.title,disposition:entry.disposition});
  g.entityIds.push(row.entityId);if(row.policyId)g.policyIds.push(row.policyId);g.underlyingRows.push({...row});g.evidence.push(...assessment.evidence,...entry.evidence);g.rationales.push(entry.reason);g.actions.push(entry.remaining_action);
 }
 for(const [entityId,a] of reviews)for(const entry of a?.supplemental_records||[]){
  let g=groups.get(entry.case_key);
  if(!g){g={category:'records',entityId,policyId:'',caseKey:entry.case_key,title:entry.title,disposition:'already_evidenced_registry_gap',rank:2,entityIds:[],policyIds:[],underlyingRows:[],evidence:[],reviewed:true,reviewedOn:a.reviewed_on,rationales:[],actions:[]};groups.set(entry.case_key,g);}
  if(g.rank<2)Object.assign(g,{category:'records',rank:2,title:entry.title,disposition:'already_evidenced_registry_gap'});
  g.entityIds.push(entityId);g.policyIds.push(...entry.policy_ids);g.evidence.push(...a.evidence,...entry.evidence);g.rationales.push(entry.reason);g.actions.push(entry.remaining_action);
 }
 for(const g of groups.values()){for(const k of ['entityIds','policyIds','evidence','rationales','actions'])g[k]=[...new Set(g[k])].sort();g.description=g.rationales.join(' • ');g.nextAction=g.actions.join(' • ');delete g.rank;result.push(g);}
 return result.sort((a,b)=>JSON.stringify([a.category,a.caseKey||'',a.entityId,a.policyId]).localeCompare(JSON.stringify([b.category,b.caseKey||'',b.entityId,b.policyId])));
}
export function deriveRawAttention(db,today){
 if(!date(today))throw new Error('A valid calendar date is required');
 const rows=[],policies=live(db,'policies'),links=live(db,'policy_entities'),companies=live(db,'entities').filter(r=>!insuranceExcluded(db,r.id));

 for(const p of policies){const d=p.data;if(!renewalApplicable(p))continue;
 for(const entityId of new Set(links.filter(l=>l.policy_id===p.id).map(l=>l.entity_id))){if(!companies.some(c=>c.id===entityId))continue;
 const continued=successorsFor(db,p,entityId).some(s=>s.policy.data.ends_on>today);
 const category=d.ends_on<=today?'past':null;
 const former=live(db,'company_reviews').some(r=>(r.entity_id||r.data.entity_id)===entityId&&/^Former-business scope held(?:;|$)/.test(r.data.status||''));
 if(category&&!continued&&!former&&reminderCompany(db,entityId))rows.push({category:former?'issues':category,entityId,policyId:p.id,description:`${former?'Former-business documentary review. ':''}Printed term ${category==='past'?'ended':'ends'} ${d.ends_on}; renewal document not linked. Not a lapse determination.`,nextAction:former?'Retain historical company context; documentary review only, not personal renewal work.':'Review company context and obtain source-backed continuation evidence; no personal renewal obligation is inferred.'});
 }}
 for(const p of policies)if(p.data.notes&&(p.data.issuance==='identity held'||p.data.issuer_issue||!reviewedContext(p.data.attention_review)))for(const entityId of new Set(links.filter(l=>l.policy_id===p.id).map(l=>l.entity_id)))if(companies.some(c=>c.id===entityId))rows.push({category:'issues',entityId,policyId:p.id,description:'Source qualifications for review — '+p.data.notes,nextAction:'Read the exact policy source qualifications and company context; this review flag is not a coverage finding.'});
 for(const l of links)if(l.data?.role==='identity held'&&companies.some(c=>c.id===l.entity_id))rows.push({category:'issues',entityId:l.entity_id,policyId:l.policy_id,description:'Legal identity held — '+(l.data.notes||l.data.named_insured||'Exact insured relationship needs review.'),nextAction:'Resolve the exact legal insured relationship from reviewed source evidence; do not infer coverage.'});
 for(const c of companies){
 const reviews=live(db,'company_reviews').filter(r=>(r.entity_id||r.data.entity_id)===c.id);
 for(const r of reviews)if(r.data.gaps)rows.push({category:'issues',entityId:c.id,policyId:'',description:r.data.gaps,nextAction:'Review the company-specific evidence gaps and source scope; documentary review only.'});
 if(!live(db,'documents').some(d=>(d.entity_id||d.data.entity_id)===c.id&&d.data.status==='ready'))rows.push({category:'missing',entityId:c.id,policyId:'',description:'No company-specific ready evidence file registered. This is not a finding of no insurance.',nextAction:'Review company scope and register minimized, reviewed company-specific evidence.'});
 }
 for(const r of live(db,'requests')){const d=r.data,entityId=r.entity_id||d.entity_id;if(!companies.some(c=>c.id===entityId)||['closed','complete','completed','resolved','archived','cancelled','canceled'].includes(String(d.status||'open').trim().toLowerCase()))continue;rows.push({category:'issues',entityId,policyId:d.policy_id||'',description:[d.title,d.requirements,d.evidence_status].filter(Boolean).join(' — '),nextAction:d.next_action||'Review request requirements and resolve the documented question.'});}
 // Reserved category: no source-proven affirmative uninsured field exists in this backend.
 // Never classify narrative, negated or hypothetical text as confirmed uninsured.
 const grouped=new Map();for(const row of rows){const key=JSON.stringify([row.category,row.entityId,row.policyId]);if(!grouped.has(key))grouped.set(key,{...row});else{const old=grouped.get(key);if(!old.description.includes(row.description))old.description+=' • '+row.description;if(!old.nextAction.includes(row.nextAction))old.nextAction+=' • '+row.nextAction;}}
 return [...grouped.values()].sort((a,b)=>JSON.stringify([a.category,a.entityId,a.policyId]).localeCompare(JSON.stringify([b.category,b.entityId,b.policyId])));
}
