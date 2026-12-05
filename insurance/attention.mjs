import {esc} from './model.mjs';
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
export const ATTENTION_CATEGORIES=[['issues','Issues'],['expiring','Expiring soon'],['past','Past term / no renewal found'],['missing','Missing evidence'],['uninsured','Confirmed uninsured (none recorded)']];
export function deriveAttention(db,today){
 if(!date(today))throw new Error('A valid calendar date is required');
 const rows=[],policies=live(db,'policies'),links=live(db,'policy_entities'),companies=live(db,'entities');
 const cutoff=new Date(today+'T00:00:00Z');cutoff.setUTCDate(cutoff.getUTCDate()+30);const horizon=cutoff.toISOString().slice(0,10);
 for(const p of policies){const d=p.data;if(!date(d.starts_on)||!date(d.ends_on)||d.starts_on>=d.ends_on)continue;
 for(const entityId of new Set(links.filter(l=>l.policy_id===p.id).map(l=>l.entity_id))){if(!companies.some(c=>c.id===entityId))continue;
 const continued=policies.some(n=>n.data.renews_policy_id===p.id&&!['quote','certificate only','card only','identity held'].includes(n.data.issuance)&&links.some(l=>l.policy_id===n.id&&l.entity_id===entityId)&&date(n.data.starts_on)&&date(n.data.ends_on)&&n.data.starts_on<n.data.ends_on&&n.data.starts_on<=d.ends_on&&n.data.starts_on>d.starts_on&&n.data.starts_on<=today&&n.data.ends_on>today);
 const category=d.ends_on<=today?'past':d.starts_on<=today&&d.ends_on<=horizon?'expiring':null;
 const former=live(db,'company_reviews').some(r=>(r.entity_id||r.data.entity_id)===entityId&&/^Former-business scope held(?:;|$)/.test(r.data.status||''));
 if(category&&!continued)rows.push({category:former?'issues':category,entityId,policyId:p.id,description:`${former?'Former-business documentary review. ':''}Printed term ${category==='past'?'ended':'ends'} ${d.ends_on}; continuation not established. Not a lapse determination.`,nextAction:former?'Retain historical company context; documentary review only, not personal renewal work.':'Review company context and obtain source-backed continuation evidence; no personal renewal obligation is inferred.'});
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
