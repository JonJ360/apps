import test from 'node:test';
import assert from 'node:assert/strict';
import * as m from '../../../insurance/attention.mjs';
test('former-business context is documentary review, never an imminent renewal alarm',()=>{const db=base();db.company_reviews=[r('rv',{status:'Former-business scope held; historical documentary evidence retained'}, {entity_id:'c'})];const rows=m.deriveAttention(db,'2026-11-20');assert.equal(rows.filter(x=>x.category==='expiring').length,0);assert.ok(rows.some(x=>x.description.includes('Former-business')&&x.nextAction.includes('documentary')));});
test('malformed dates and narrative uninsured guesses never create findings',()=>{const db=base();db.policies[0].data.ends_on='2026-02-30';db.policies[0].data.coverage_status='confirmed uninsured';db.policies[0].data.confirmation_source='hypothetical';assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>['past','expiring','uninsured'].includes(x.category)).length,0);assert.throws(()=>m.deriveAttention(db,'invalid'));});
test('identity holds remain issues even with an exact continuation; quotes cannot suppress old terms',()=>{const db=base();db.policy_entities[0].data={role:'identity held',notes:'Legal insured mismatch'};db.policies.push(r('n',{renews_policy_id:'p',starts_on:'2026-12-05',ends_on:'2027-12-05',issuance:'quote'}));db.policy_entities.push(r('nl',{}, {policy_id:'n',entity_id:'c'}));const rows=m.deriveAttention(db,'2026-12-05');assert.ok(rows.some(x=>x.policyId==='p'&&x.category==='issues'&&x.description.includes('Legal insured mismatch')));assert.ok(rows.some(x=>x.policyId==='p'&&x.category==='past'));});
test('policy source qualifications stay visible even when the printed term is superseded',()=>{const db=base();db.policies[0].data.notes='Unresolved privacy and company wording conflict';db.policies.push(r('n',{renews_policy_id:'p',starts_on:'2026-12-05',ends_on:'2027-12-05'}));db.policy_entities.push(r('nl',{}, {policy_id:'n',entity_id:'c'}));assert.ok(m.deriveAttention(db,'2026-12-05').some(x=>x.category==='issues'&&x.policyId==='p'&&x.description.includes('privacy')));});
const r=(id,data={},extra={})=>({id,data,...extra});
const base=()=>({entities:[r('c',{legal_name:'Synthetic Company'})],policies:[r('p',{policy_type:'Auto',starts_on:'2026-01-01',ends_on:'2026-12-05'})],policy_entities:[r('l',{}, {policy_id:'p',entity_id:'c'})],documents:[],document_links:[],company_reviews:[],requests:[]});
test('calendar end is past on selected day, not a lapse; exact continuation only',()=>{
 const db=base();let rows=m.deriveAttention(db,'2026-12-05');assert.equal(rows.filter(x=>x.category==='past').length,1);assert.match(rows.find(x=>x.category==='past').description,/Printed term/);
 db.policies.push(r('next',{renews_policy_id:'p',starts_on:'2026-12-05',ends_on:'2027-12-05'}));db.policy_entities.push(r('n',{}, {policy_id:'next',entity_id:'other'}));assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>x.category==='past').length,1);
 db.policy_entities[1].entity_id='c';assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>x.category==='past').length,0);
 db.policies[1].data.starts_on='2026-12-06';assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>x.category==='past').length,1);
 assert.equal(m.deriveAttention(base(),'2026-11-05').filter(x=>x.category==='expiring').length,1);
 assert.equal(m.deriveAttention(base(),'2026-11-04').filter(x=>x.category==='expiring').length,0);
});
test('open issues dedupe without losing conflicts; missing company evidence is not uninsured',()=>{
 const db=base();db.requests=['open','resolved','closed','complete','archived'].map((status,i)=>r('r'+i,{title:'Legal identity conflict',status,policy_id:'p',next_action:'Resolve exact insured'}, {entity_id:'c',archived:status==='archived'}));db.requests.push({...db.requests[0],id:'duplicate'});
 db.company_reviews=[r('review',{gaps:'Privacy conflict; no evidence; not uninsured; if uninsured',status:'held'}, {entity_id:'c'})];
 const rows=m.deriveAttention(db,'2026-12-05');assert.equal(rows.filter(x=>x.category==='issues').length,2);assert.equal(rows.filter(x=>x.category==='missing').length,1);assert.equal(rows.filter(x=>x.category==='uninsured').length,0);
 db.documents=[r('doc',{status:'ready'}, {entity_id:'other'})];assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>x.category==='missing').length,1);
 db.documents.push(r('doc2',{status:'ready'}, {entity_id:'c'}));assert.equal(m.deriveAttention(db,'2026-12-05').filter(x=>x.category==='missing').length,0);
 assert.ok(m.deriveAttention(db,'2026-12-05').some(x=>x.category==='issues'&&x.description.includes('Privacy conflict')));
});
