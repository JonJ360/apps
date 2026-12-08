import {insuranceExcluded} from './model.mjs?v=1.3.2';
// Presentation only: explicit calendar dates; no coverage, ownership or binding inference.
export const live=(db,key)=>(db[key]||[]).filter(r=>!r.archived);
export const validDate=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&!Number.isNaN(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
export function renewalApplicable(p){const d=p.data;return validDate(d.starts_on)&&validDate(d.ends_on)&&d.starts_on<d.ends_on&&!/\b(title|bond|perpetual)\b/i.test(d.policy_type||'')&&d.perpetual!==true;}
export function reminderCompany(db,id){return !insuranceExcluded(db,id)&&live(db,'entities').some(c=>c.id===id)&&!live(db,'company_reviews').some(r=>(r.entity_id||r.data.entity_id)===id&&/^Former-business scope held(?:;|$)/.test(r.data.status||''));}
export function successorsFor(db,p,entityId){
 const links=live(db,'policy_entities'),prior=p.data;
 if(!renewalApplicable(p))return [];
 return live(db,'policies').filter(n=>n.id!==p.id&&n.data.renews_policy_id===p.id&&renewalApplicable(n)&&!['quote','certificate only','card only','identity held','unknown'].includes(n.data.issuance)&&n.data.starts_on>prior.starts_on&&n.data.starts_on<=prior.ends_on&&n.data.ends_on>prior.ends_on&&links.some(l=>l.policy_id===n.id&&l.entity_id===entityId&&l.data?.role!=='identity held')).map(policy=>({policy,documentOnFile:links.filter(l=>l.policy_id===policy.id&&l.entity_id===entityId&&l.data?.role!=='identity held').some(l=>live(db,'document_links').some(dl=>dl.policy_entity_id===l.id&&live(db,'documents').some(d=>d.id===dl.document_id&&(d.entity_id||d.data.entity_id)===entityId&&d.data.status==='ready')))}));
}
export function deriveRenewals(db,today,horizon=90){
 if(!validDate(today))throw new Error('A valid calendar date is required');
 if(!['all',30,90,'30','90'].includes(horizon))throw new Error('Invalid renewal horizon');
 const end=new Date(today+'T00:00:00Z');end.setUTCDate(end.getUTCDate()+Number(horizon==='all'?0:horizon));const cutoff=end.toISOString().slice(0,10),links=live(db,'policy_entities');
 return live(db,'policies').filter(renewalApplicable).filter(p=>p.data.issuance!=='identity held').filter(p=>horizon==='all'||p.data.ends_on<=cutoff).map(policy=>({policy,policyId:policy.id,phase:policy.data.ends_on<=today?'past':'upcoming',companyIds:[...new Set(links.filter(l=>l.policy_id===policy.id&&l.data?.role!=='identity held'&&reminderCompany(db,l.entity_id)).map(l=>l.entity_id))].sort()})).filter(r=>r.companyIds.length).map(r=>({...r,successors:r.companyIds.map(entityId=>({entityId,terms:successorsFor(db,r.policy,entityId).filter(s=>s.policy.data.ends_on>today),documentOnFile:successorsFor(db,r.policy,entityId).some(s=>s.policy.data.ends_on>today&&s.documentOnFile)}))})).filter(r=>horizon==='all'||r.phase==='upcoming'||r.successors.some(s=>!s.terms.length)).sort((a,b)=>a.policy.data.ends_on.localeCompare(b.policy.data.ends_on)||a.policyId.localeCompare(b.policyId));
}
